# CLAUDE.md — Case Study 1: Agent-Facing RAG Copilot

## Project
upGrad Enterprise / PwC Emerging Business, AI Engineer track, Case Study 1. An agent-facing retrieval copilot for a global tech support desk. It drafts cited answers for a human agent to review and send. The corpus is mixed: manuals, wiki articles and historical tickets.

**Synthetic or public data only. Never use live customer data.**

## Non-negotiables
- Every claim in an answer carries a citation `[doc_id#chunk]`. Uncited claims are rejected by the validator.
- Below the tuned threshold, answer "I don't know" and suggest escalation. Do not guess.
- These must always work and be demonstrable live:
  - two real pipeline versions (v1 and v2)
  - live rollback v2 → v1
  - simulated fallback (retriever or LLM failure/timeout)
  - model-router simulation across 2+ models
- The red-team log must cover all four items:
  - prompt injection in a retrieved doc
  - access-tier leak attempts
  - jailbreak asking for an answer without a citation
  - stale or conflicting docs
- Hyperparameters must be justified by eval results, not framework defaults.

## Architecture
- **v1 (baseline):** dense-only retrieval with local `bge-small-en-v1.5` embeddings, top-k, simple threshold.
- **v2:** BM25 + dense with RRF fusion, then a cross-encoder re-ranker, a metadata boost (product → manual → tickets) and conflict detection by version/date.
- **Chunking is structure-aware:**
  - manuals by procedure step or heading
  - wiki by section header
  - tickets as one resolution-summary chunk
- **Context assembly:** reserve ~40% of the context budget for the top-1 source.
- **Generation:** via OpenRouter, temperature 0.1, max_tokens 500.

## Layout
- `data/` — synthetic corpus (access tiers `public`/`internal`)
- `scripts/` — `generate_corpus.py`, `profile_corpus.py`
- `src/` — `ingest.py`, `retrievers/`, `pipeline.py`, `generate.py`, `router.py`, `fallback.py`, `guardrails.py`, `logging.py`, `cli.py`
- `config/` — `active_version.json` (the rollback switch), `models.yaml` (router policy and model IDs)
- `eval/` — `golden.jsonl`, `run_eval.py`, `threshold_sweep.py`, `results.md`
- `redteam/` — `run_redteam.py`, `REDTEAM_LOG.md`
- `demo/` — demo script
- `logs/*.jsonl` — latency, retrieved sources and confidence per query

## Commands (all implemented; see Makefile and README)
```
make corpus build sweep      # corpus+golden, snapshot v1/v2, tune IDK thresholds on dev
python -m src.cli promote v1 --force && python -m src.cli promote v2   # gated promote
make eval router redteam test report demo
python -m src.cli ask "<q>" [--chaos retriever|reranker|embedder|timeout|llm|llm_all|all] [--role agent|guest|admin]
python -m src.cli rollback --to v1 | status | guard
```
Offline: `CS1_LLM_MODE=mock` uses deterministic mock LLMs (tests use this; they validate our defences, not model quality).

## Revision 2 additions (see plan file for detail)
- **Red-team:** automated cases in `redteam/cases/*.yaml`, run against v1 and v2 before and after fixes. Targets: injection, ACL and jailbreak pass rate 100% after fixes; zero restricted-chunk leaks; conflicts surfaced ≥ 90%. The ACL filter runs at retrieval time, before ranking and before the LLM sees text. The citation validator is a hard gate.
- **Versions:** immutable snapshots in `versions/vN/` (manifest + index). `cli rollback --to v1` and `cli promote v2` switch the version atomically. Promote is gated by eval, and auto-rolls back on regression.
- **Fallback chain:**
  - retriever: hybrid+rerank → hybrid → BM25 → escalate
  - LLM: primary → secondary provider → extractive cited answer
  - a circuit breaker wraps each tier
  - simulate failures with `--simulate-failure` or `CHAOS_*` flags
  - responses carry `degraded` and `fallback_path`
- **Observability:** one `trace_id` per request, with JSONL spans per stage (acl, retrieve, rerank, route, generate, validate, fallback). `scripts/report.py` produces `reports/dashboard.md` with p50/p95/p99, fallback rate, IDK rate, cost and router split.
- **KPI targets:**
  - recall@5 ≥ 0.85
  - precision@5 ≥ 0.6
  - citation accuracy ≥ 95%
  - groundedness ≥ 90%
  - hallucination ≤ 5%
  - correct-IDK ≥ 90%, false-IDK ≤ 10%
  - P95 latency ≤ 5s
  - override rate ≤ 20%

  Tune on the dev split and report on the test split.
- **Router:** a deterministic, logged policy (confidence, multi-source or conflict, risk tier, cost ceiling). Evaluate three arms (always-cheap, always-strong, routed). Target ≥ 30% cheaper than always-strong at about the same quality.
- **Build order:** corpus → ingest → observability → golden set and eval → v1 → v2 → guardrails → generate, router and fallback → red-team loop → promote gate → report, README and demo.

## Conventions
- Put `OPENROUTER_API_KEY` in `.env` and never commit it. Keep `.env.example` up to date and add `.env` to `.gitignore`.
- Keep model IDs only in `config/models.yaml`. Check current OpenRouter slugs before use.
- Re-run the eval and threshold sweep after any retrieval change.
- Decide the chunking strategy before building the index. Get v1 working before v2.
- Log latency, retrieved sources and confidence from the start.

## Submission
- Each learner submits their own public GitHub repo.
- The README must cover: use case, architecture and rejected alternatives, hyperparameters with reasons, how to reproduce the eval, the golden set and results, the red-team log, and evidence of versions/rollback/fallback/router.
- Demo: 15–20 minutes, with rollback, fallback and router shown live.
