"""v1 baseline: dense-only cosine retrieval (BM25 exists only as the fallback tier)."""
from .base import top_idx

class DenseRetriever:
    name = "v1_dense"
    def __init__(self, store): self.store = store

    def search(self, query, role, top_k, tier="dense", acl=True, chaos=()):
        s = self.store; mask = s.mask(role, acl)
        if tier == "dense":
            if "embedder" in chaos: raise RuntimeError("chaos: embedder down")
            sc = s.dense_scores(query)
            idx = top_idx(sc, mask, top_k)
            hits = [dict(chunk=s.chunks[i], score=float(sc[i]), dense=float(sc[i])) for i in idx]
            conf = hits[0]["score"] if hits else 0.0
        elif tier == "bm25":
            sc = s.bm25_scores(query)
            idx = top_idx(sc, mask, top_k)
            hits = [dict(chunk=s.chunks[i], score=float(sc[i]), bm25=float(sc[i])) for i in idx]
            conf = hits[0]["score"] if hits else 0.0
        else:
            raise ValueError(tier)
        return hits, conf
