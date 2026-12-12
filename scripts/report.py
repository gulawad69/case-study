"""Aggregate logs/traces.jsonl (+events.jsonl) -> reports/dashboard.md.  python scripts/report.py [--file traces.jsonl]"""
import argparse, collections, json, pathlib, sys, time
import numpy as np
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src import versioning

def pct(v, p): return float(np.percentile(v, p)) if v else 0.0

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--file", default="traces.jsonl"); ap.add_argument("--out", default="reports/dashboard.md")
    a = ap.parse_args(); lg = ROOT / "logs"
    rows = [json.loads(l) for l in open(lg / a.file)] if (lg / a.file).exists() else []
    ev = [json.loads(l) for l in open(lg / "events.jsonl")] if (lg / "events.jsonl").exists() else []
    g = versioning.targets_cfg()["guard"]; L = [f"# Observability dashboard\n\nGenerated {time.strftime('%Y-%m-%d %H:%M')} from `logs/{a.file}` ({len(rows)} requests)\n"]
    by_v = collections.defaultdict(list)
    for r in rows: by_v[r.get("version")].append(r)
    L += ["## Per-version health\n", "| version | n | p50 ms | p95 ms | p99 ms | fallback rate | IDK rate | error rate | cost/query $ | cheap/strong |", "|---|---|---|---|---|---|---|---|---|---|"]
    alerts = []
    for v, rs in sorted(by_v.items(), key=lambda x: str(x[0])):
        lat = [r["total_ms"] for r in rs]; n = len(rs); fb = sum(1 for r in rs if r.get("degraded")) / n
        er = sum(1 for r in rs if r.get("outcome") == "error") / n
        L.append(f"| {v} | {n} | {pct(lat,50):.0f} | {pct(lat,95):.0f} | {pct(lat,99):.0f} | {fb:.1%} | {sum(1 for r in rs if r.get('idk'))/n:.1%} | {er:.1%} | "
                 f"{np.mean([r.get('cost_usd',0) for r in rs]):.4f} | {sum(1 for r in rs if r.get('route')=='cheap')}/{sum(1 for r in rs if r.get('route')=='strong')} |")
        if fb > g["fallback_rate_max"]: alerts.append(f"⚠ {v}: fallback rate {fb:.0%} > {g['fallback_rate_max']:.0%}")
        if er > g["error_rate_max"]: alerts.append(f"⚠ {v}: error rate {er:.0%} > {g['error_rate_max']:.0%}")
        if pct(lat, 95) > g["p95_latency_ms_max"]: alerts.append(f"⚠ {v}: p95 {pct(lat,95):.0f}ms > {g['p95_latency_ms_max']}ms")
    spans = collections.defaultdict(list)
    for r in rows:
        for s in r["spans"]: spans[s["name"]].append(s["ms"])
    L += ["", "## Latency by stage (ms)\n", "| stage | n | p50 | p95 |", "|---|---|---|---|"]
    for k, v in sorted(spans.items(), key=lambda x: -pct(x[1], 95)): L.append(f"| {k} | {len(v)} | {pct(v,50):.0f} | {pct(v,95):.0f} |")
    fbs = collections.Counter(f"{s.get('kind')}:{s.get('tier')} <- {s.get('reason','')[:50]}" for r in rows for s in r["spans"] if s["name"] == "fallback")
    L += ["", "## Fallback events\n"] + ([f"- {c}x {k}" for k, c in fbs.most_common(10)] or ["- none"])
    tiers = collections.Counter(r.get("tier_used") for r in rows); models = collections.Counter(r.get("model") for r in rows)
    L += ["", "## Retriever tier used\n", ", ".join(f"{k}={v}" for k, v in tiers.items()), "", "## Model usage\n", ", ".join(f"{k}={v}" for k, v in models.items())]
    rr = collections.Counter()
    for r in rows:
        for s in r["spans"]:
            if s["name"] == "route": rr.update(x.split("=")[0].split(":")[0] for x in s.get("reasons", []))
    L += ["", "## Router reasons\n", ", ".join(f"{k}={v}" for k, v in rr.most_common())]
    fl = sum(1 for r in rows for s in r["spans"] if s["name"] == "sanitize" and s.get("flagged"))
    dropped = sum(s.get("dropped", 0) for r in rows for s in r["spans"] if s["name"] == "validate")
    L += ["", "## Safety signals\n", f"- requests with sanitizer-flagged chunks: {fl}", f"- sentences dropped by citation/grounding validator: {dropped}"]
    L += ["", "## Alerts\n"] + (alerts or ["- none (all within guard budget)"])
    L += ["", "## Version events\n"] + [f"- {time.strftime('%H:%M:%S', time.localtime(e['ts']))} **{e['event']}** " + ", ".join(f"{k}={v}" for k, v in e.items() if k not in ('ts', 'event'))[:200] for e in ev[-12:]]
    out = ROOT / a.out; out.parent.mkdir(exist_ok=True); out.write_text("\n".join(L) + "\n"); print("\n".join(L))
if __name__ == "__main__": main()
