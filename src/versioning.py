"""Pipeline versions = immutable snapshots under versions/vN/ (manifest + chunks + embeddings).
config/active_version.json selects the live one; switches are atomic and logged."""
import json, os, pathlib, tempfile, time
import yaml
from .observability import log_event, LOG_DIR
from .retrievers.base import Store, build_snapshot

ROOT = pathlib.Path(__file__).resolve().parent.parent
VDIR, ACTIVE = ROOT / "versions", ROOT / "config/active_version.json"
_stores = {}

def definitions(): return yaml.safe_load((ROOT / "config/versions.yaml").read_text())
def targets_cfg(): return yaml.safe_load((ROOT / "config/targets.yaml").read_text())

def list_versions(): return sorted(p.name for p in VDIR.glob("v*") if (p / "manifest.json").exists())

def load_manifest(v): return json.loads((VDIR / v / "manifest.json").read_text())

def save_manifest(v, m):
    (VDIR / v / "manifest.json").write_text(json.dumps(m, indent=1)); _stores.pop(v, None)

def build(v):
    d = definitions()[v]
    th = ROOT / "config/thresholds.json"        # tuned thresholds (eval/threshold_sweep.py --write) survive rebuilds
    if th.exists(): d["idk_threshold"] = {**d["idk_threshold"], **json.loads(th.read_text()).get(v, {})}
    n = build_snapshot(VDIR / v, d)
    save_manifest(v, dict(d, version=v, built_at=time.strftime("%Y-%m-%dT%H:%M:%S"), n_chunks=n))
    log_event("version_built", version=v, chunks=n)
    return n

def get_store(v):
    if v not in _stores: _stores[v] = Store(VDIR / v, load_manifest(v))
    return _stores[v]

def _read():
    try: return json.loads(ACTIVE.read_text())
    except Exception: return {"active": None, "history": []}

def get_active(): return _read()["active"]

def _write(state):
    fd, tmp = tempfile.mkstemp(dir=ACTIVE.parent); os.close(fd)
    pathlib.Path(tmp).write_text(json.dumps(state, indent=1)); os.replace(tmp, ACTIVE)   # atomic switch

def set_active(v, reason, kind="switch"):
    if v not in list_versions(): raise ValueError(f"unknown version {v}")
    st = _read(); prev = st["active"]
    st["active"] = v; st["history"] = (st["history"] + [v])[-20:]
    _write(st)
    log_event("version_event", kind=kind, frm=prev, to=v, reason=reason)
    return prev

def rollback(to=None, reason="manual rollback"):
    st = _read(); cur = st["active"]
    if to is None:
        prior = [h for h in st["history"] if h != cur]
        if not prior: raise RuntimeError("no earlier version to roll back to")
        to = prior[-1]
    set_active(to, reason, kind="rollback")
    return cur, to

def promote(v, gate=True, force=False):
    """Promote v to active. Gate = KPI targets + no regression vs current active (see eval.run_eval)."""
    report = None
    if gate:
        from eval.run_eval import evaluate, check_targets
        cur = get_active()
        m_new = evaluate(v, split="test", retrieval_only=False)
        fails = [r for r in check_targets(m_new) if not r["pass"]]
        tol = targets_cfg()["regression_tolerance"]; regress = None
        if cur and cur != v:
            m_cur = evaluate(cur, split="test", retrieval_only=True)
            if m_new["recall_at_5"] < m_cur["recall_at_5"] - tol:
                regress = f"recall@5 {m_new['recall_at_5']:.3f} < active {cur} {m_cur['recall_at_5']:.3f} - {tol}"
        report = dict(failed_targets=fails, regression=regress, metrics=m_new)
        if (fails or regress) and not force:
            log_event("promote_refused", version=v, failed=[f["name"] for f in fails], regression=regress)
            return False, report
    set_active(v, "promoted" + (" (forced)" if force else " after eval gate"), kind="promote")
    return True, report

def guard_check(window=None, trace_file="traces.jsonl", rollback_on_breach=True):
    """Live health guard: looks at the last N requests of the ACTIVE version; auto-rolls back on breach."""
    cfg = targets_cfg()["guard"]; window = window or cfg["window"]
    cur = get_active(); p = LOG_DIR / trace_file
    if not cur or not p.exists(): return dict(ok=True, reason="no data")
    rows = [json.loads(l) for l in open(p)]
    rows = [r for r in rows if r.get("version") == cur][-window:]
    if len(rows) < min(5, window): return dict(ok=True, reason=f"only {len(rows)} requests")
    n = len(rows)
    fb = sum(1 for r in rows if r.get("degraded")) / n
    err = sum(1 for r in rows if r.get("outcome") == "error") / n
    lat = sorted(r["total_ms"] for r in rows); p95 = lat[min(n - 1, int(0.95 * n))]
    stats = dict(version=cur, n=n, fallback_rate=round(fb, 3), error_rate=round(err, 3), p95_ms=p95)
    breaches = [m for m, bad in (("fallback_rate", fb > cfg["fallback_rate_max"]), ("error_rate", err > cfg["error_rate_max"]),
                                 ("p95_latency", p95 > cfg["p95_latency_ms_max"])) if bad]
    if not breaches: return dict(ok=True, **stats)
    res = dict(ok=False, breaches=breaches, **stats)
    log_event("guard_breach", **res)
    if rollback_on_breach:
        try: frm, to = rollback(reason=f"auto-rollback: {','.join(breaches)} {stats}"); res.update(rolled_back_to=to)
        except RuntimeError as e: res.update(rollback_error=str(e))
    return res
