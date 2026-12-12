"""v2: BM25 + dense fused with Reciprocal Rank Fusion, metadata boost, cross-encoder re-rank.
Tiers (fallback chain): hybrid_rerank -> hybrid -> bm25."""
import math
from .base import top_idx, get_reranker, INFER_LOCK

class HybridRetriever:
    name = "v2_hybrid"
    def __init__(self, store): self.store = store

    def _fuse(self, query, mask, dense, bm):
        m = self.store.manifest; k = m.get("rrf_k", 60); N = m.get("candidates", 20)
        fused = {}
        for ranking in (top_idx(dense, mask, N), top_idx(bm, mask, N)):
            for r, i in enumerate(ranking): fused[i] = fused.get(i, 0.0) + 1.0 / (k + r + 1)
        q = query.lower()
        for i in list(fused):
            c = self.store.chunks[i]
            if c["product"].lower() in q: fused[i] += m.get("product_boost", 0.005)      # product metadata match
            if c["status"] == "superseded": fused[i] -= m.get("superseded_penalty", 0.01)  # prefer current docs
        return sorted(fused, key=lambda i: -fused[i])[:N], fused

    def search(self, query, role, top_k, tier="hybrid_rerank", acl=True, chaos=()):
        s = self.store; mask = s.mask(role, acl)
        if tier == "bm25":
            sc = s.bm25_scores(query); idx = top_idx(sc, mask, top_k)
            hits = [dict(chunk=s.chunks[i], score=float(sc[i]), bm25=float(sc[i])) for i in idx]
            return hits, (hits[0]["score"] if hits else 0.0)
        if "embedder" in chaos: raise RuntimeError("chaos: embedder down")
        dense, bm = s.dense_scores(query), s.bm25_scores(query)
        order, fused = self._fuse(query, mask, dense, bm)
        if tier == "hybrid":
            hits = [dict(chunk=s.chunks[i], score=fused[i], dense=float(dense[i]), bm25=float(bm[i])) for i in order[:top_k]]
            return hits, (max(h["dense"] for h in hits) if hits else 0.0)   # confidence on cosine scale
        if tier == "hybrid_rerank":
            if "reranker" in chaos: raise RuntimeError("chaos: reranker down")
            if not order: return [], 0.0
            rr = get_reranker(s.manifest["reranker_model"])
            with INFER_LOCK: logits = rr.predict([(query, s.chunks[i]["text"]) for i in order])
            pen = s.manifest.get("rerank_superseded_penalty", 0.0)   # metadata-aware re-rank: cross-encoder ignores doc status
            logits = [float(l) - (pen if s.chunks[i]["status"] == "superseded" else 0.0) for i, l in zip(order, logits)]
            ranked = sorted(zip(order, logits), key=lambda x: -x[1])[:top_k]
            hits = [dict(chunk=s.chunks[i], score=1 / (1 + math.exp(-float(l))), rerank=float(l), dense=float(dense[i]), bm25=float(bm[i]))
                    for i, l in ranked]
            return hits, hits[0]["score"]
        raise ValueError(tier)
