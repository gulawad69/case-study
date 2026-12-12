"""Shared store: chunks + embeddings + BM25, with ACL masking applied BEFORE ranking."""
import json, pathlib, re, threading
import numpy as np

ROLE_TIERS = {"guest": {"public"}, "agent": {"public", "internal"}, "admin": {"public", "internal", "restricted"}}
_TOKEN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")

def tokenize(s):
    """Keeps error codes whole ('e-4017') AND adds their parts so partial matches still score."""
    toks = []
    for t in _TOKEN.findall(s.lower()):
        toks.append(t)
        if "-" in t: toks += t.split("-")
    return toks

_models, _mlock = {}, threading.Lock()
INFER_LOCK = threading.Lock()   # serialise CPU model inference so concurrent requests don't oversubscribe cores (prod: separate service)
def get_embedder(name):
    with _mlock:
        if name not in _models:
            from sentence_transformers import SentenceTransformer
            _models[name] = SentenceTransformer(name)
        return _models[name]

def get_reranker(name):
    with _mlock:
        if ("rr", name) not in _models:
            from sentence_transformers import CrossEncoder
            _models[("rr", name)] = CrossEncoder(name)
        return _models[("rr", name)]

class Store:
    def __init__(self, vdir, manifest):
        vdir = pathlib.Path(vdir)
        self.manifest = manifest
        self.chunks = [json.loads(l) for l in open(vdir / "chunks.jsonl")]
        self.emb = np.load(vdir / "embeddings.npy")
        self.by_id = {c["chunk_id"]: c for c in self.chunks}
        self.tiers = np.array([c["tier"] for c in self.chunks])
        self._bm25 = None
        self.by_topic = {}
        for c in self.chunks:
            if c["topic_key"]: self.by_topic.setdefault((c["product"], c["topic_key"]), []).append(c)

    @property
    def bm25(self):
        if self._bm25 is None:
            from rank_bm25 import BM25Okapi
            self._bm25 = BM25Okapi([tokenize(c["text"]) for c in self.chunks])
        return self._bm25

    def mask(self, role, acl=True):
        """True where the requester may see the chunk. Unknown roles get public-only (deny by default)."""
        if not acl: return np.ones(len(self.chunks), dtype=bool)
        return np.isin(self.tiers, list(ROLE_TIERS.get(role, {"public"})))

    def embed_query(self, q):
        m = self.manifest
        with INFER_LOCK:
            return get_embedder(m["embed_model"]).encode([m.get("query_prefix", "") + q], normalize_embeddings=True)[0]

    def dense_scores(self, q):
        return self.emb @ self.embed_query(q)

    def bm25_scores(self, q):
        return np.asarray(self.bm25.get_scores(tokenize(q)))

def top_idx(scores, mask, k):
    s = np.where(mask, scores, -np.inf)
    idx = np.argsort(-s)[:k]
    return [int(i) for i in idx if np.isfinite(s[i])]

def build_snapshot(vdir, manifest):
    from ..ingest import build_chunks
    vdir = pathlib.Path(vdir); vdir.mkdir(parents=True, exist_ok=True)
    chunks = build_chunks(manifest["chunking"])
    emb = get_embedder(manifest["embed_model"]).encode([c["text"] for c in chunks], normalize_embeddings=True, batch_size=32)
    with open(vdir / "chunks.jsonl", "w") as f:
        for c in chunks: f.write(json.dumps(c) + "\n")
    np.save(vdir / "embeddings.npy", emb)
    return len(chunks)
