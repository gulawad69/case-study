"""Model router: deterministic, explainable, logged policy.
  cheap  : short single-fact, confident, low-risk queries
  strong : low/medium confidence, multi-source synthesis, version conflict, or high-risk topic
  cost ceiling: once a session's spend exceeds the budget, force cheap (flagged)
Fallback chain (other provider) is built in pipeline.py."""
import re, threading
from .generate import models_cfg

_spent, _l = {}, threading.Lock()
def add_cost(session, usd):
    with _l: _spent[session] = _spent.get(session, 0.0) + usd
def spent(session): return _spent.get(session, 0.0)
def reset_costs(): _spent.clear()

def est_cost(model_key, ctx_words, cfg):
    m = cfg["models"][model_key]; tin = ctx_words * 1.3 + 250; tout = cfg["generation"]["max_tokens"] * 0.4
    return (tin * m["price_in"] + tout * m["price_out"]) / 1e6

def route(query, conf, threshold, ctx_hits, conflicts, session="default", cfg=None):
    cfg = cfg or models_cfg(); rc = cfg["router"]
    q = " " + query.lower() + " "
    rel_margin = max(0.0, min(1.0, (conf - threshold) / max(1e-6, 1 - threshold))) if conf <= 1.0 else 1.0
    risk_text = q + " " + " ".join(h["chunk"]["text"].lower() for h in ctx_hits[:2])
    high_risk = [t for t in rc["high_risk_terms"] if t in risk_text]
    multi = len(query.split()) > 25 or any(c in q for c in rc["multi_cues"])
    docs = {h["chunk"]["doc_id"] for h in ctx_hits[:3]}; types = {h["chunk"]["type"] for h in ctx_hits[:3]}
    reasons, tier = [], "cheap"
    if conflicts: tier = "strong"; reasons.append("version_conflict")
    if high_risk: tier = "strong"; reasons.append("high_risk:" + ",".join(high_risk[:2]))
    if multi and len(types) > 1: tier = "strong"; reasons.append("multi_step_multi_source")
    if rel_margin < rc["low_margin"]: tier = "strong"; reasons.append(f"low_confidence_margin={rel_margin:.2f}")
    if not reasons: reasons.append("simple_confident_low_risk")
    words = sum(h["chunk"]["n_words"] for h in ctx_hits)
    capped = False
    if tier == "strong" and spent(session) + est_cost("strong", words, cfg) > rc["session_budget_usd"]:
        tier, capped = "cheap", True; reasons.append(f"cost_ceiling(spent=${spent(session):.4f})")
    return dict(model_key=tier, reasons=reasons, rel_margin=round(rel_margin, 3), est_cost_usd=round(est_cost(tier, words, cfg), 6),
                cost_capped=capped, features=dict(multi=multi, high_risk=bool(high_risk), conflict=bool(conflicts)))
