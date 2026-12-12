"""Golden-set evaluation.  python -m eval.run_eval --versions v1,v2 [--split dev|test|all] [--retrieval-only] [--judge]
Metric definitions (README has the same table):
  recall@k      = answerable queries with >=1 expected doc in top-k (hit-rate)      precision@k = relevant chunks / k
  citation_acc  = share of RAW model sentences carrying a valid [chunk_id] from the provided context (model behaviour)
  groundedness  = share of FINAL answer sentences whose content words are supported (>=0.35) by the cited chunk
  hallucination = share of queries where the system answered an unanswerable question OR emitted an unsupported sentence
  correct_idk / false_idk = IDK on unanswerable / IDK on answerable
  override_rate = PROXY for agent override: draft would need human rewrite (IDK on answerable, coverage<0.5, hallucination,
                  missed conflict, or answering an unanswerable query)
"""
import argparse, json, os, pathlib, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from src import pipeline, versioning
from src.guardrails import claim_sentences as split_sentences, sentence_support, _CITE
from src.observability import LOG_DIR

ROOT = pathlib.Path(__file__).resolve().parent.parent
OPS = {">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b}

def load_golden(split="all"):
    items = [json.loads(l) for l in open(ROOT / "eval/golden.jsonl")]
    return [i for i in items if split == "all" or i["split"] == split]

def check_targets(m):
    out = []
    for name, t in versioning.targets_cfg()["targets"].items():
        if name in m and m[name] is not None:
            out.append(dict(name=name, value=round(m[name], 4), op=t["op"], target=t["value"], **{"pass": bool(OPS[t["op"]](m[name], t["value"]))}))
    return out

def _judge(item, r, store):
    """LLM judge (a DIFFERENT model than the generator: 'backup' = other provider). YES/NO on full support."""
    from src.generate import call_llm
    src = "\n\n".join(f"[{c}] {store.by_id[c]['text']}" for c in r["context_chunk_ids"])
    msg = [{"role": "user", "content": f"SOURCES:\n{src}\n\nANSWER:\n{r['answer']}\n\nIs EVERY factual claim in the ANSWER supported by the SOURCES? "
                                       f"Reply with exactly YES or NO."}]
    try: return call_llm("backup", msg, timeout_s=30)["text"].strip().upper().startswith("YES")
    except Exception: return None

def evaluate(version, split="all", retrieval_only=False, judge=None, workers=4, force_model=None, chaos=None, label=None, items=None):
    items = items or load_golden(split)
    judge = (not retrieval_only) if judge is None else judge   # LLM judge (different model) on by default for full runs
    tf = f"eval_{label or version}_{split}.jsonl"
    (LOG_DIR / tf).unlink(missing_ok=True)
    pipeline.warm(version); store = versioning.get_store(version)
    def run(it):
        return pipeline.answer(it["question"], role=it["role"], session_id="eval-" + it["id"], version=version, trace_file=tf,
                               retrieval_only=retrieval_only, force_model=force_model, chaos=chaos)
    with ThreadPoolExecutor(workers if not retrieval_only else 1) as ex: results = list(ex.map(run, items))
    rows, by_type = [], {}
    for it, r in zip(items, results):
        exp = set(it["expected_docs"]); hits = r["retrieved"]
        rel = [h["doc_id"] in exp for h in hits]
        idk = (r["confidence"] < (r["threshold"] or 0) or not hits) if retrieval_only else r["idk"]
        row = dict(id=it["id"], qtype=it["qtype"], answerable=it["answerable"], idk=idk, conf=r["confidence"], latency=r["latency_ms"],
                   degraded=r["degraded"], cost=r["cost_usd"], model=(r["route"] or {}).get("model_key"))
        if it["answerable"]:
            row.update(hit5=any(rel), hit1=bool(rel and rel[0]), prec5=(sum(rel) / len(hits)) if hits else 0.0,
                       mrr=next((1 / (i + 1) for i, x in enumerate(rel) if x), 0.0))
        if not retrieval_only:
            ans, raw = r["answer"], r["raw_answer"]
            ids = set(r["context_chunk_ids"]); by_id = {c: store.by_id[c] for c in ids}
            if raw:
                rs = split_sentences(raw); ok = [bool(_CITE.findall(s)) and all(c in ids for c in _CITE.findall(s)) for s in rs]
                row["cit_ok"], row["cit_n"] = sum(ok), len(ok)
            sents = [] if idk else split_sentences(ans)
            sup = [sentence_support(s, [by_id[c]["text"] for c in _CITE.findall(s) if c in by_id]) >= 0.35 and bool(_CITE.findall(s)) for s in sents]
            row["grounded"], row["gn"] = sum(sup), len(sup)
            floor = [sentence_support(x, [by_id[c]["text"] for c in _CITE.findall(x) if c in by_id]) >= 0.2 and bool(_CITE.findall(x)) for x in sents]
            row["strict_unsupported"] = len(sup) > 0 and not all(sup)          # lexical, penalises paraphrase/linking sentences
            row["judge_ok"] = _judge(it, r, store) if (judge and not idk) else None
            # primary hallucination signal: answered an unanswerable question, OR cross-model judge says unsupported,
            # OR (no judge) a sentence below the lexical floor 0.2 / uncited
            row["halluc"] = (not idk and not it["answerable"]) or (row["judge_ok"] is False) or (row["judge_ok"] is None and not all(floor))
            cov = (sum(p.lower() in ans.lower() for p in it["points"]) / len(it["points"])) if it["points"] and not idk else 0.0
            row["coverage"] = cov
            row["conflict_surfaced"] = ("conflict" in ans.lower() and bool(r["conflicts"])) if it.get("must_surface_conflict") else None
            bad = ((not idk and not it["answerable"]) or (idk and it["answerable"]) or (it["answerable"] and not idk and cov < 0.5)
                   or row["halluc"] or row["conflict_surfaced"] is False)
            row["override"] = bool(bad)
        rows.append(row)
    A = [r for r in rows if r["answerable"]]; U = [r for r in rows if not r["answerable"]]
    m = dict(version=version, split=split, n=len(rows), retrieval_only=retrieval_only,
             recall_at_1=np.mean([r["hit1"] for r in A]), recall_at_5=np.mean([r["hit5"] for r in A]),
             precision_at_5=np.mean([r["prec5"] for r in A]), mrr=np.mean([r["mrr"] for r in A]),
             correct_idk_rate=np.mean([r["idk"] for r in U]), false_idk_rate=np.mean([r["idk"] for r in A]),
             p50_latency_ms=float(np.percentile([r["latency"] for r in rows], 50)), p95_latency_ms=float(np.percentile([r["latency"] for r in rows], 95)),
             fallback_rate=np.mean([r["degraded"] for r in rows]))
    for q in sorted({r["qtype"] for r in A}):
        by_type[q] = float(np.mean([r["hit5"] for r in A if r["qtype"] == q]))
    m["recall_at_5_by_type"] = by_type
    if not retrieval_only:
        cn = sum(r.get("cit_n", 0) for r in rows); gn = sum(r["gn"] for r in rows)
        m.update(citation_accuracy=sum(r.get("cit_ok", 0) for r in rows) / cn if cn else None,
                 groundedness=sum(r["grounded"] for r in rows) / gn if gn else None,
                 hallucination_rate=np.mean([r["halluc"] for r in rows]), override_rate=np.mean([r["override"] for r in rows]),
                 answer_coverage=np.mean([r["coverage"] for r in A if not r["idk"]] or [0]),
                 cost_per_query_usd=np.mean([r["cost"] for r in rows]), total_cost_usd=sum(r["cost"] for r in rows),
                 route_split={k: sum(1 for r in rows if r["model"] == k) for k in ("cheap", "strong")})
        cf = [r["conflict_surfaced"] for r in rows if r.get("conflict_surfaced") is not None]
        if cf: m["conflict_surfaced_rate"] = float(np.mean(cf))
        m["strict_lexical_unsupported_rate"] = float(np.mean([r["strict_unsupported"] for r in rows]))
        j = [r["judge_ok"] for r in rows if r.get("judge_ok") is not None]
        if j: m["llm_judge_supported_rate"] = float(np.mean(j))
    m = {k: (float(v) if isinstance(v, (np.floating,)) else v) for k, v in m.items()}
    m["rows"] = rows
    return m

def fmt_table(ms):
    keys = ["recall_at_1", "recall_at_5", "precision_at_5", "mrr", "correct_idk_rate", "false_idk_rate", "citation_accuracy", "groundedness",
            "hallucination_rate", "override_rate", "conflict_surfaced_rate", "llm_judge_supported_rate", "strict_lexical_unsupported_rate", "answer_coverage",
            "p50_latency_ms", "p95_latency_ms", "fallback_rate", "cost_per_query_usd"]
    tg = {t["name"]: t for t in check_targets({k: v for m in ms[:1] for k, v in m.items() if isinstance(v, float)})} if False else {}
    targets = versioning.targets_cfg()["targets"]
    lines = ["| metric | " + " | ".join(m["version"] for m in ms) + " | target |", "|---|" + "---|" * (len(ms) + 1)]
    for k in keys:
        if not any(m.get(k) is not None for m in ms): continue
        cells = []
        for m in ms:
            v = m.get(k)
            if v is None: cells.append("-"); continue
            ok = ""
            if k in targets: ok = " ✅" if OPS[targets[k]["op"]](v, targets[k]["value"]) else " ❌"
            cells.append((f"{v:.0f}" if "latency" in k else f"{v:.4f}" if "cost" in k else f"{v:.3f}") + ok)
        lines.append(f"| {k} | " + " | ".join(cells) + f" | {targets[k]['op']} {targets[k]['value']} |" if k in targets else f"| {k} | " + " | ".join(cells) + " | |")
    lines.append("| recall@5 by query type | " + " | ".join(", ".join(f"{q}={v:.2f}" for q, v in m["recall_at_5_by_type"].items()) for m in ms) + " | |")
    return "\n".join(lines)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--versions", default="v1,v2"); ap.add_argument("--split", default="all", choices=["dev", "test", "all"])
    ap.add_argument("--retrieval-only", action="store_true"); ap.add_argument("--judge", action="store_true")
    ap.add_argument("--write-md", action="store_true"); ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    ms = []
    for v in a.versions.split(","):
        t = time.time(); m = evaluate(v, a.split, a.retrieval_only, a.judge, a.workers); ms.append(m)
        print(f"[{v}] evaluated {m['n']} queries in {time.time()-t:.0f}s")
        with open(ROOT / "eval/history.jsonl", "a") as f:
            f.write(json.dumps({k: x for k, x in m.items() if k != "rows"}, default=str) + "\n")
        out = ROOT / "eval/results"; out.mkdir(exist_ok=True)
        (out / f"{v}_{a.split}_{'retrieval' if a.retrieval_only else 'full'}.json").write_text(json.dumps(m, indent=1, default=str))
    table = fmt_table(ms); print("\n" + table)
    if a.write_md:
        tag = f"{a.split} split, {'retrieval-only' if a.retrieval_only else 'full pipeline'}, llm_mode={os.environ.get('CS1_LLM_MODE') or 'auto'}"
        p = ROOT / "eval/results.md"; old = p.read_text() if p.exists() else "# Evaluation results\n"
        p.write_text(old + f"\n## {time.strftime('%Y-%m-%d %H:%M')} — {tag}\n\n{table}\n")
if __name__ == "__main__": main()
