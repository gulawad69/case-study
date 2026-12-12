"""Router value test: always-cheap vs always-strong vs routed on the golden set (v2 pipeline, real LLMs).
Success criterion (config/README): routed quality within ~2 points of always-strong at >=30% lower cost."""
import argparse, json, time, pathlib
from eval.run_eval import evaluate, fmt_table
ROOT = pathlib.Path(__file__).resolve().parent.parent

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--version", default="v2"); ap.add_argument("--split", default="all"); ap.add_argument("--write-md", action="store_true")
    a = ap.parse_args(); arms = {}
    for name, fm in (("always_cheap", "cheap"), ("always_strong", "strong"), ("routed", None)):
        m = evaluate(a.version, a.split, force_model=fm, label=f"router_{name}"); m["version"] = name; arms[name] = m
        print(f"[{name}] done")
    keys = ["override_rate", "hallucination_rate", "groundedness", "answer_coverage", "citation_accuracy", "p95_latency_ms", "cost_per_query_usd", "total_cost_usd"]
    L = ["| metric | always_cheap | always_strong | routed |", "|---|---|---|---|"]
    for k in keys: L.append(f"| {k} | " + " | ".join(f"{arms[n][k]:.4f}" for n in arms) + " |")
    L.append("| route split (cheap/strong) | " + " | ".join(f"{arms[n]['route_split']['cheap']}/{arms[n]['route_split']['strong']}" for n in arms) + " |")
    saved = 1 - arms["routed"]["total_cost_usd"] / arms["always_strong"]["total_cost_usd"]
    dq = arms["always_strong"]["override_rate"] - arms["routed"]["override_rate"]
    L.append(f"\nrouted vs always_strong: cost **{saved*100:.0f}% lower**, override-rate delta {-dq*100:+.1f} pts (negative = routed better), "
             f"p95 {arms['routed']['p95_latency_ms']:.0f} vs {arms['always_strong']['p95_latency_ms']:.0f} ms")
    # misroute analysis: items where routed chose cheap and the answer needed an override
    mis = [r["id"] for r in arms["routed"]["rows"] if r["model"] == "cheap" and r.get("override")]
    L.append(f"routed->cheap but needed human override (misroutes): {mis or 'none'}")
    out = "\n".join(L); print("\n" + out)
    (ROOT / "eval/router_results.json").write_text(json.dumps({n: {k: v for k, v in m.items() if k != "rows"} for n, m in arms.items()}, indent=1, default=str))
    if a.write_md:
        p = ROOT / "eval/results.md"; p.write_text(p.read_text() + f"\n## {time.strftime('%Y-%m-%d %H:%M')} — router arms ({a.version}, {a.split})\n\n{out}\n")
if __name__ == "__main__": main()
