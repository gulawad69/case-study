"""Structure-aware ingestion/chunking.
  manual  -> one chunk per procedure section (## / ###); long sections windowed with overlap
  wiki    -> split on '## ' headers, adjacent small sections merged to >= WIKI_MIN words
  ticket  -> one chunk = problem + resolution summary
  fixed   -> ablation baseline: fixed word windows regardless of source type
"""
import json, pathlib, re

ROOT = pathlib.Path(__file__).resolve().parent.parent
MANUAL_MAX, MANUAL_OVERLAP = 350, 40
WIKI_MIN, WIKI_MAX = 60, 220
FIXED_SIZE, FIXED_OVERLAP = 120, 20

def load_docs(root=ROOT):
    manifest = json.loads((root / "data/corpus_manifest.json").read_text())
    tickets = {}
    for line in open(root / "data/tickets/tickets.jsonl"):
        t = json.loads(line); tickets[t["doc_id"]] = t
    docs = []
    for m in manifest:
        if m["type"] == "ticket":
            t = tickets[m["doc_id"]]
            text = f"Ticket {t['doc_id']} ({t['product']}). Problem: {t['text']}\nResolution: {t['resolution']}"
        else:
            text = (root / m["path"]).read_text()
        docs.append(dict(m, text=text))
    return docs

def _words(s): return s.split()

def _windows(text, size, overlap):
    w = _words(text)
    if len(w) <= size: return [text]
    out, i = [], 0
    while i < len(w):
        out.append(" ".join(w[i:i + size]))
        if i + size >= len(w): break
        i += size - overlap
    return out

def _sections(text, levels=("## ", "### ")):
    """-> (title, [(heading, body)])"""
    title, heading, body, secs = "", "", [], []
    for line in text.splitlines():
        if line.startswith("# ") and not title: title = line[2:].strip(); continue
        if any(line.startswith(l) for l in levels):
            if heading or body: secs.append((heading, "\n".join(body).strip()))
            heading, body = line.lstrip("# ").strip(), []
        else: body.append(line)
    if heading or body: secs.append((heading, "\n".join(body).strip()))
    return title, [(h, b) for h, b in secs if b]

def _topic_key(heading):
    h = re.sub(r"^\d+(\.\d+)*\s*", "", heading.lower()).strip()
    m = re.match(r"error ([a-z0-9-]+)", h)
    return f"error {m.group(1)}" if m else h

def _mk(doc, n, title, heading, text):
    return dict(chunk_id=f"{doc['doc_id']}#{n}", doc_id=doc["doc_id"], type=doc["type"], product=doc["product"],
                version=doc["version"], date=doc["date"], tier=doc["tier"], status=doc["status"], flags=doc["flags"],
                title=title, heading=heading, topic_key=_topic_key(heading) if doc["type"] == "manual" else "",
                text=text, n_words=len(_words(text)))

def chunk_doc(doc, strategy="structure"):
    if strategy == "fixed":
        return [_mk(doc, i, doc["doc_id"], "", w) for i, w in enumerate(_windows(doc["text"], FIXED_SIZE, FIXED_OVERLAP))]
    if doc["type"] == "ticket":
        return [_mk(doc, 0, doc["doc_id"], "ticket", doc["text"])]
    title, secs = _sections(doc["text"])
    chunks, n = [], 0
    if doc["type"] == "manual":
        for h, b in secs:
            for piece in _windows(b, MANUAL_MAX, MANUAL_OVERLAP):
                chunks.append(_mk(doc, n, title, h, f"{title} > {h}\n{piece}")); n += 1
    else:  # wiki: merge small adjacent sections
        buf_h, buf = [], []
        def flush():
            nonlocal n, buf_h, buf
            if buf:
                for piece in _windows("\n".join(buf), WIKI_MAX, 30):
                    chunks.append(_mk(doc, n, title, " / ".join(buf_h), f"{title} > {' / '.join(buf_h)}\n{piece}")); n += 1
            buf_h, buf = [], []
        for h, b in secs:
            buf_h.append(h); buf.append(f"{h}: {b}")
            if sum(len(_words(x)) for x in buf) >= WIKI_MIN: flush()
        flush()
    return chunks or [_mk(doc, 0, title or doc["doc_id"], "", doc["text"])]

def build_chunks(strategy="structure", root=ROOT):
    out = []
    for d in load_docs(root): out += chunk_doc(d, strategy)
    return out
