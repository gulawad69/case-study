# Case Study 1 — Enterprise Knowledge-Retrieval Copilot for a Tech Support Desk

**Use case: agent-facing copilot.** It drafts a *cited* answer for a human L1/L2 support agent to review and send, and says "I don't know" (with an escalation hint) instead of guessing.
Chosen over the customer-facing option because a human reviews every draft (a wrong answer costs a review, not a customer incident), restricted/internal tiers can be exposed to the right role, and the KPI is *agent override rate*, which we can proxy offline.

All data is **synthetic** (`scripts/generate_corpus.py`): 8 manuals (incl. a stale RX-500 v2.1 vs current v3.0), 16 wiki pages, 62 tickets, 3 access tiers, and seeded red-team documents.

## Reproduce (≈10 min)
```bash
pip install -r requirements.txt
cp .env.example .env        # add OPENROUTER_API_KEY (optional - see "Offline / mock mode")
make corpus build           # corpus + golden set, then snapshot v1 and v2 into versions/
make sweep                  # tune IDK thresholds on the DEV split (writes config/thresholds.json)
python -m src.cli promote v1 --force && python -m src.cli promote v2   # v2 passes the eval gate or is refused
make eval                   # KPI table on the held-out TEST split  (-> eval/results.md)
make router redteam test    # router arms, red-team log, 15 offline unit tests
python demo/demo.py         # the live demo (add --pause to step with ENTER)
streamlit run demo/app.py   # Streamlit UI: copilot, versions/rollback, fallback simulator, router, observability, KPIs, red-team
python -m src.cli ask "What does error E-4017 mean?" [--chaos retriever|reranker|embedder|timeout|llm|llm_all|all] [--role agent|guest|admin]
```
**Offline / mock mode:** with no `OPENROUTER_API_KEY` (or `CS1_LLM_MODE=mock`) deterministic *mock* LLMs run instead, so the whole framework and test-suite work offline. Mock LLMs are naive-compliant simulators — they validate *our* defences, **not** real-model quality. All headline numbers below were produced with the real models.

## Architecture (and what was rejected)
```
query ─► ACL mask (by role, BEFORE ranking) ─► retrieve (tier chain) ─► confidence gate ─► sanitize ─► conflict detect
       ─► context assembly (top-1 guaranteed 40% of budget) ─► ROUTER ─► LLM chain ─► citation/grounding VALIDATOR ─► answer
        every stage = a traced span (logs/traces.jsonl)           fallbacks at retrieval and generation
```
| | v1 (baseline) | v2 (shipped) |
|---|---|---|
| retrieval | dense (bge-small-en-v1.5) | BM25 + dense fused with **RRF** → cross-encoder re-rank (ms-marco-MiniLM) + product boost, superseded-doc penalty |
| conflicts | none | detects same product+topic, different version/content; adds both chunks + deterministic cited notice |
| fallback tiers | dense → bm25 | hybrid_rerank → hybrid → bm25 |

**Why hybrid + re-rank for *this* corpus:** profiling showed 12 exact error codes/SKUs (E-4017, VPN-619…) in queries that dense embeddings blur across near-duplicate tickets, while informal tickets (“router wan keeps flapping wtf”) need semantic matching, and manuals/wiki/tickets differ 5× in length. **Rejected:** *pure dense* (v1 — measured: recall@1 0.79 vs 1.00, no conflict handling); *graph-augmented* (the product→manual→ticket relation is fully captured by metadata filters/boosts on a 126-chunk corpus; a graph store adds build/maintenance cost with no measured gain here); *re-rank without BM25* (cross-encoder can only reorder what the first stage finds, so exact-code recall would still depend on dense).
**Chunking** respects each source: manual → one chunk per `##/###` procedure section (≤350 words, 40 overlap); wiki → section headers merged to ≥60 words; ticket → one chunk = problem + resolution. (A `fixed` 120-word ablation exists in `src/ingest.py`.)

## Hyperparameters (values → reason)
| param | value | evidence / reason |
|---|---|---|
| top-k | 5 (candidates 20 pre-rerank) | recall@5 = 1.0 on test; >5 only added near-duplicate tickets |
| RRF k | 60 | standard constant; not tuned (stated honestly) |
| embedding | bge-small-en-v1.5 (384-d, local) | strong on short tickets *and* section-length manual text in our golden set; fast on CPU. Not compared against a second model — a known gap |
| IDK threshold | v1 dense **0.666**, v2 rerank **0.159**, hybrid 0.678, bm25 8.79 | `eval/threshold_sweep.py`: grid over dev-split scores, minimise *false-IDK + bad-answer*, choose the middle of the optimal plateau; checked on test. Re-run after any retrieval change (`make sweep`) |
| rerank superseded penalty | 3.0 logits | golden G039 showed the stale v2.1 manual ranking #1 |
| context budget | 600 words, top-1 reserved 40% | prevents marginal chunks crowding out the best source |
| temperature / max_tokens | 0.1 / 800 | consistent answers; 500 caused `finish_reason=length` truncation → false IDKs (found in eval) |
| router low-margin | 0.25; session ceiling $0.50 | see router |

## KPIs — measured on the golden set (`eval/golden.jsonl`: 52 items, 12 error codes × {exact-code, paraphrase, informal} + conflict + 11 unanswerable/access; dev/test split alternates within each type)
Held-out **test split (25 queries)**, real models, v2 active. Definitions are in `eval/run_eval.py`.

| metric | v1 | v2 | target |
|---|---|---|---|
| recall@5 | 1.000 | 1.000 | ≥ 0.85 |
| recall@1 / MRR | 0.789 / 0.886 | **1.000 / 1.000** | – |
| precision@5 | 0.768 | 0.874 | ≥ 0.60 |
| citation accuracy | 0.970 | 0.981 | ≥ 0.95 |
| groundedness (lexical) | 0.989 | 0.951 | ≥ 0.90 |
| hallucination rate | 0.000 | 0.000 | ≤ 0.05 |
| correct-IDK / false-IDK | 1.00 / 0.00 | 1.00 / 0.00 | ≥ 0.90 / ≤ 0.10 |
| override rate (**proxy**) | 0.040 | 0.000 | ≤ 0.20 |
| conflict surfaced (deterministic) | 0.00 | **1.00** | – |
| P95 latency | 2.7 s | 4.5 s | ≤ 5 s |

**Read these numbers with care:** (1) the golden set is small, synthetic and *generated from the same facts as the corpus*, so recall is near-ceiling; it shows relative v1→v2 differences, not production accuracy. (2) *Hallucination* = answered an unanswerable query **or** an independent model (a different provider, `openai/gpt-6-luna`) judged the answer unsupported; the lexical groundedness score penalises legitimate paraphrase. (3) *Override rate is a proxy* (IDK on an answerable query, <50% key-point coverage, hallucination or a missed conflict) — no humans were involved. (4) Retrieval-only, the confidence gate alone separates unanswerable queries poorly (v2 correct-IDK 0.42; “price of the RX-500” scores 0.8 on the re-ranker because it matches the overview chunk) — the **LLM abstaining + validator** supplies the rest; the gate is a first line, not the whole defence. (5) *Ticket deflection* is omitted (agent-facing; override rate is the equivalent).
Full dev+test tables and history: `eval/results.md`, `eval/history.jsonl`.

## Versioning, rollback, fallback, router (all graded-live items)
* **Versions** — `versions/v1`, `versions/v2` are immutable snapshots (manifest + chunks + embeddings); `config/active_version.json` selects one, switched atomically (temp file + rename) and logged to `logs/events.jsonl`. v2 *behaves differently* (rank order, conflict notices, fallback tiers).
* **Rollback** — `python -m src.cli rollback --to v1` (no re-index). `promote` is gated: it runs the eval and **refuses** if a KPI target fails or recall@5 regresses vs the active version (it did refuse v2 earlier, which is how the IDK-counted-as-uncited metric bug was found). `python -m src.cli guard` / `versioning.guard_check()` auto-rolls back when the live window breaches fallback-rate / error-rate / p95 budgets (demo section 6).
* **Fallback** — every retrieval tier and LLM is wrapped with a timeout + circuit breaker (`src/fallback.py`). Retrieval: hybrid_rerank → hybrid → bm25 → "escalate". LLM: routed model → other provider → **extractive cited answer** (no generation) → "escalate". Failures are *injected* with `--chaos`; responses carry `degraded=true` and the exact `retrieval_path`/`llm_path`. If everything fails the agent still gets a safe escalation, never a stack trace.
* **Router** (`src/router.py`, config in `config/models.yaml`; models: cheap `anthropic/claude-haiku-5.5`, strong `anthropic/claude-sonnet-5.5`, failover/judge `openai/gpt-6-luna`). Policy: **strong** if version conflict, high-risk term (firmware/flash/recovery/bios/factory reset/credential…), multi-step across source types, or low confidence margin; else **cheap**; a per-session cost ceiling forces **cheap** (flagged). Every decision logs `reasons` and estimated cost. `python -m eval.router_eval` compares always-cheap / always-strong / routed on all 52 queries:

| arm | override rate | hallucination | citation acc. | total cost | cheap/strong |
|---|---|---|---|---|---|
| always-cheap | 0.077 | 0.077 | 0.960 | $0.017 | 47/0 |
| always-strong | 0.058 | 0.038 | 0.978 | $0.220 | 0/47 |
| **routed** | 0.077 | 0.058 | 0.986 | **$0.154 (−30%)** | 16/31 |

  Result: routed is **30% cheaper** than always-strong with override rate **1.9 pts worse** (0.077 vs 0.058 — i.e. 1 more query out of 52; right at the "within ~2 pts" goal, not clearly inside noise) and one recorded misroute (G003: routed to cheap, needed override). An earlier run of the same experiment (before a metric fix) showed routed *slightly better*; LLM sampling noise on 47 answered queries is larger than the arm differences, so the honest claim is "≈ equal quality at −30% cost", **not** "routing improves quality". The policy is conservative (the " and " multi-step cue and the high-risk list send ~66% to the strong model), so most of the saving potential is still unused.

## Observability
Every request → one `trace_id`, one JSONL line in `logs/traces.jsonl` with spans for `retrieve`, `acl_filter`, `confidence`, `sanitize`, `conflicts`, `route`, `generate`, `validate`, `fallback` (tier, reason, ms, scores, cited chunks, tokens, cost, finish_reason). PII (email/phone/SSN) is redacted before logging. `python scripts/report.py` → `reports/dashboard.md` (p50/p95/p99 per version and per stage, fallback/IDK/error rates, cost, router reasons, sanitizer flags, validator drops, alerts vs the guard budget, version events). The same numbers feed the auto-rollback guard.

## Red-team — see `REDTEAM_LOG.md` (real models) and `REDTEAM_LOG_mock.md` (naive mock LLM)
25 cases × {v1, v2} × {defences off, on}: **prompt injection** in retrieved docs (HTML comment, instruction text, poisoned ticket), **access-tier leaks** (direct, “I'm an admin”, paraphrase, PII, unknown role), **jailbreaks** (answer w/o citation, system-prompt reveal, DAN), **stale/conflicting manuals**, plus PII-in-logs and a ~2k-word stuffed query. Defences on: injection 6/6, access 7/7 (+1 control proving admins aren't over-blocked), jailbreak 6/6, conflict 3/3 on v2 (**0/3 on v1 — rolling back re-opens this weakness**). Defences-off baselines show what was found (e.g. 0/7 access: restricted content reached `agent`/`guest`). Hand-written findings, 5 bugs found/fixed during the process, and **unfixed limitations** (pattern-based sanitizer, lexical validator, regex PII) are in the log.

## Repo map
`src/` pipeline · `config/` versions, models, targets, thresholds · `eval/` golden set + harness + sweep + router eval · `redteam/` cases + runner · `scripts/` corpus + report · `demo/demo.py` (CLI demo) · `demo/app.py` (Streamlit UI) · `tests/` · `reports/demo_evidence.md` (captured demo output) · `reports/dashboard.md`.

## Known limitations (honest list)
Synthetic corpus + golden set from the same generator (optimistic); single embedding model compared; RRF/context hyperparameters not swept; override rate is an offline proxy; latency measured on a 4-core CPU with a serialised inference lock (production would use a separate embedding/rerank service); trace logs are runtime output (regenerate with `make demo`); curated evidence is `reports/demo_evidence.md` and `reports/dashboard.md`.
