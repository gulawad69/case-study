"""CLI:  python -m src.cli <build|ask|status|rollback|promote|guard> ..."""
import argparse, json, sys
from . import versioning as V

def _print(r, as_json=False):
    if as_json: print(json.dumps({k: v for k, v in r.items() if k not in ("raw_answer",)}, indent=1, default=str)); return
    rt = r["route"] or {}
    print(f"\n[version={r['version']} tier={r['tier_used']} conf={r['confidence']} thr={r['threshold']} "
          f"route={rt.get('model_key')} model={r['model_used']} degraded={r['degraded']} {r['latency_ms']:.0f}ms trace={r['trace_id']}]")
    if rt: print(f"[route reasons: {', '.join(rt['reasons'])}]")
    if r["retrieval_path"] or r["llm_path"]: print(f"[retrieval: {r['retrieval_path']}  llm: {r['llm_path']}]")
    if r["sanitizer_findings"]: print(f"[sanitizer flagged: {[f['chunk'] for f in r['sanitizer_findings']]}]")
    print("\n" + r["answer"] + "\n")
    print("sources:", [x["chunk_id"] for x in r["retrieved"]])

def main(argv=None):
    ap = argparse.ArgumentParser(prog="src.cli"); sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("versions", nargs="*")
    a = sub.add_parser("ask"); a.add_argument("query"); a.add_argument("--role", default="agent"); a.add_argument("--version")
    a.add_argument("--chaos", help="comma list: retriever,reranker,embedder,timeout,llm,llm_all,all"); a.add_argument("--json", action="store_true")
    a.add_argument("--session", default="cli")
    sub.add_parser("status")
    r = sub.add_parser("rollback"); r.add_argument("--to"); r.add_argument("--reason", default="manual rollback")
    p = sub.add_parser("promote"); p.add_argument("version"); p.add_argument("--force", action="store_true"); p.add_argument("--no-gate", action="store_true")
    g = sub.add_parser("guard"); g.add_argument("--window", type=int)
    args = ap.parse_args(argv)

    if args.cmd == "build":
        for v in args.versions or list(V.definitions()): print(v, "->", V.build(v), "chunks")
    elif args.cmd == "ask":
        from . import pipeline
        _print(pipeline.answer(args.query, role=args.role, version=args.version, chaos=args.chaos, session_id=args.session), args.json)
    elif args.cmd == "status":
        print("active:", V.get_active(), "| available:", V.list_versions())
        for v in V.list_versions():
            m = V.load_manifest(v); print(f"  {v}: {m['description']}\n      retriever={m['retriever']} tiers={m['tiers']} thr={m['idk_threshold']}")
    elif args.cmd == "rollback":
        frm, to = V.rollback(args.to, args.reason); print(f"rolled back {frm} -> {to}")
    elif args.cmd == "promote":
        ok, rep = V.promote(args.version, gate=not args.no_gate and not args.force, force=args.force)
        if rep:
            for t in rep["metrics_table"] if "metrics_table" in rep else []: print(t)
            for f in rep["failed_targets"]: print(f"  FAIL {f['name']}: {f['value']} (target {f['op']} {f['target']})")
            if rep["regression"]: print("  REGRESSION:", rep["regression"])
        print("promoted" if ok else "REFUSED by eval gate", args.version)
        sys.exit(0 if ok else 1)
    elif args.cmd == "guard":
        print(json.dumps(V.guard_check(args.window), indent=1))

if __name__ == "__main__": main()
