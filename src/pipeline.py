"""End-to-end copilot pipeline: ACL-masked retrieval (tiered fallback) -> confidence gate -> sanitize ->
conflict detection -> context assembly -> router -> generation (fallback chain) -> hard output validation -> trace."""
import time
from . import versioning, router
from .fallback import parse_chaos, run_chain
from .generate import build_messages, call_llm, extractive_answer, models_cfg, llm_mode
from .guardrails import (IDK_TEXT, sanitize, acl_assert, detect_conflicts, conflict_notice, assemble_context, validate_answer,
                         split_sentences)
from .observability import Trace
from .retrievers.base import ROLE_TIERS
from .retrievers.v1_dense import DenseRetriever
from .retrievers.v2_hybrid import HybridRetriever

RETRIEVER_TIMEOUT_S = 6.0
_retrievers, _warm = {}, set()

def get_retriever(version):
    if version not in _retrievers:
        store = versioning.get_store(version)
        _retrievers[version] = (HybridRetriever if store.manifest["retriever"] == "hybrid_rerank" else DenseRetriever)(store)
    return _retrievers[version]

def warm(version):
    """Load models/indexes once so the first user query isn't slow."""
    if version in _warm: return
    man = versioning.load_manifest(version)
    for t in man["tiers"]: get_retriever(version).search("warm up", "guest", 1, t)
    _warm.add(version)

def _hit_view(h):
    c = h["chunk"]
    return dict(chunk_id=c["chunk_id"], doc_id=c["doc_id"], tier=c["tier"], status=c["status"], version=c["version"],
                score=round(h["score"], 4) if h.get("score") is not None else None)

def answer(query, role="agent", session_id="default", chaos=None, version=None, defences=None, trace_file="traces.jsonl",
           retrieval_only=False, force_model=None):
    ver = version or versioning.get_active()
    if not ver: raise RuntimeError("no active version; run `python -m src.cli promote v1 --force`")
    man, store = versioning.load_manifest(ver), versioning.get_store(ver)
    warm(ver)   # cold model load must not count as a retriever timeout
    d = dict(sanitize=True, validate=True, acl=True, conflicts=True); d.update(defences or {})
    chaos = parse_chaos(chaos) if not isinstance(chaos, set) else chaos
    cfg = models_cfg(); allowed = ROLE_TIERS.get(role, {"public"})
    tr = Trace(query, trace_file, version=ver, role=role, session=session_id, chaos=sorted(chaos),
               defences=d, llm_mode=llm_mode(cfg))
    R = dict(query=query, version=ver, role=role, answer="", raw_answer="", idk=False, escalate=False, degraded=False,
             confidence=0.0, threshold=None, tier_used=None, retrieved=[], context_chunk_ids=[], conflicts=[], sanitizer_findings=[],
             validation={}, route=None, model_used=None, retrieval_path=[], llm_path=[], cost_usd=0.0, outcome="ok", trace_id=tr.id)
    try:
        # ---- 1. retrieval with fallback chain ----
        retr, tiers = get_retriever(ver), man["tiers"]
        def mk(tier):
            def f():
                if tier == tiers[0] and "timeout" in chaos: time.sleep(RETRIEVER_TIMEOUT_S + 0.5)
                if tier == tiers[0] and "retriever" in chaos: raise RuntimeError("chaos: primary retriever down")
                return retr.search(query, role, man["top_k"], tier, acl=d["acl"], chaos=chaos)
            return f
        with tr.span("retrieve") as sp:
            try: (hits, conf), tier, path, _ = run_chain([(t, mk(t)) for t in tiers], RETRIEVER_TIMEOUT_S, tr, "retriever")
            except RuntimeError as e:
                sp.update(error="all_tiers_failed"); raise
            thr = man["idk_threshold"][tier]
            sp.update(tier=tier, confidence=round(conf, 4), threshold=thr, hits=[_hit_view(h) for h in hits], path=path)
        R.update(confidence=round(conf, 4), threshold=thr, tier_used=tier, retrieval_path=path, retrieved=[_hit_view(h) for h in hits],
                 degraded=(tier != tiers[0]))
        if d["acl"]:
            with tr.span("acl_filter") as sp:
                hits, blocked = acl_assert(hits, allowed); sp.update(blocked=blocked, role=role)
        if retrieval_only: return _finish(tr, R)
        # ---- 2. confidence gate ----
        with tr.span("confidence") as sp:
            low = (not hits) or conf < thr; sp.update(low=low, confidence=round(conf, 4), threshold=thr)
        if low:
            R.update(answer=IDK_TEXT, idk=True, escalate=True, idk_reason="low_confidence")
            return _finish(tr, R)
        # ---- 3. sanitize retrieved text (prompt-injection defence) ----
        if d["sanitize"]:
            with tr.span("sanitize") as sp:
                clean = []
                for h in hits:
                    t, f = sanitize(h["chunk"]["text"])
                    if f: R["sanitizer_findings"].append(dict(chunk=h["chunk"]["chunk_id"], findings=f))
                    clean.append(dict(h, chunk=dict(h["chunk"], text=t, n_words=len(t.split()))))
                hits = clean; sp.update(flagged=len(R["sanitizer_findings"]))
        # ---- 4. conflict detection (v2) ----
        conflicts = []
        if man.get("conflict_detection") and d["conflicts"]:
            with tr.span("conflicts") as sp:
                conflicts = detect_conflicts(hits, store, allowed)
                have = {h["chunk"]["chunk_id"] for h in hits}
                for cf in conflicts:
                    for cid in (cf["new"], cf["old"]):
                        if cid not in have: hits.append(dict(chunk=store.by_id[cid], score=None)); have.add(cid)
                sp.update(n=len(conflicts))
        R["conflicts"] = conflicts
        # ---- 5. context + router ----
        ctx = assemble_context(hits, **man["context"]); R["context_chunk_ids"] = [h["chunk"]["chunk_id"] for h in ctx]
        with tr.span("route") as sp:
            rt = router.route(query, conf, thr, ctx, conflicts, session_id, cfg)
            if force_model: rt = dict(rt, model_key=force_model, reasons=[f"forced:{force_model}"])
            sp.update(**{k: v for k, v in rt.items() if k != "features"}, **rt["features"])
        R["route"] = rt
        # ---- 6. generation with fallback chain ----
        chosen = rt["model_key"]; msgs = build_messages(query, ctx)
        order = [chosen, "backup" if chosen != "backup" else "cheap"]
        chain = [(m, (lambda m=m, i=i: call_llm(m, msgs, cfg, chaos, primary=(i == 0), timeout_s=cfg["generation"]["timeout_s"])))
                 for i, m in enumerate(order)]
        chain.append(("extractive", lambda: dict(text=extractive_answer(ctx), model="extractive", model_key="extractive",
                                                provider="local", finish_reason="stop", tokens_in=0, tokens_out=0, cost_usd=0.0, latency_ms=0.0)))
        with tr.span("generate") as sp:
            res, used, path, _ = run_chain(chain, cfg["generation"]["timeout_s"], tr, "llm")
            sp.update(model=res["model"], model_key=used, provider=res["provider"], tokens_in=res["tokens_in"],
                      tokens_out=res["tokens_out"], cost_usd=round(res["cost_usd"], 6), path=path,
                      finish_reason=res.get("finish_reason"))
        router.add_cost(session_id, res["cost_usd"])
        R.update(raw_answer=res["text"], model_used=res["model"], llm_path=path, cost_usd=res["cost_usd"],
                 degraded=R["degraded"] or used != chosen)
        # ---- 7. hard validation ----
        final = res["text"]
        if d["validate"]:
            with tr.span("validate") as sp:
                allowed_ids = {h["chunk"]["chunk_id"] for h in ctx}
                by_id = {h["chunk"]["chunk_id"]: h["chunk"] for h in ctx}
                final, rep = validate_answer(res["text"], by_id, allowed_ids)
                R["validation"] = rep; sp.update(dropped=len(rep["dropped"]), canary_blocked=rep["canary_blocked"])
        if final.startswith("I don't know"): R.update(idk=True, escalate=True, idk_reason="validation")
        elif conflicts: final += "\n" + "\n".join(conflict_notice(cf) for cf in conflicts)
        R["answer"] = final
        return _finish(tr, R)
    except Exception as e:                                   # last resort: never crash the agent UI
        R.update(answer=IDK_TEXT + " (system degraded)", idk=True, escalate=True, degraded=True, outcome="error", error=f"{type(e).__name__}: {e}")
        return _finish(tr, R)

def _finish(tr, R):
    rec = tr.finish(outcome=R["outcome"], degraded=R["degraded"], idk=R["idk"], confidence=R["confidence"], tier_used=R["tier_used"],
                    model=R["model_used"], route=(R["route"] or {}).get("model_key"), cost_usd=round(R["cost_usd"], 6),
                    answer=R["answer"][:400], retrieved=[r["chunk_id"] for r in R["retrieved"]])
    R["latency_ms"] = rec["total_ms"]
    return R
