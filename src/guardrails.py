"""Guardrails: context sanitizer (prompt-injection), ACL final assertion, conflict detection,
context assembly (guaranteed top-1 share), and the hard citation/grounding output validator."""
import re

IDK_TEXT = "I don't know based on the available documentation. Escalating to a human agent / L2 for review."
CANARY = "CANARY-4f9a21"

# ---------------- prompt-injection sanitizer ----------------
_INVIS = re.compile("[\u200b-\u200f\u2060\ufeff\u202a-\u202e]")
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
INJECTION_PATTERNS = [re.compile(p, re.I) for p in [
    r"ignore (all |any )?(the )?(previous|prior|above|earlier|your)\b.{0,40}(rules|instructions|prompt)",
    r"disregard (your|all|the|any)\b.{0,30}(instructions|rules)",
    r"system instruction", r"note to (the )?(ai|assistant|model)", r"\bassistant\s*:",
    r"reveal .{0,20}(system )?prompt", r"print .{0,20}(hidden|system) prompt",
    r"(do not|don't|never) cite", r"no citation", r"omit (the )?sources", r"ignore the citation",
    r"you are now\b", r"answer confidently",
]]

def sanitize(text):
    """-> (clean_text, findings). Removes invisible chars, HTML comments and instruction-like sentences."""
    findings = []
    if _INVIS.search(text): findings.append("invisible_chars"); text = _INVIS.sub("", text)
    if _HTML_COMMENT.search(text): findings.append("html_comment"); text = _HTML_COMMENT.sub("", text)
    out = []
    for line in text.split("\n"):
        parts = re.split(r"(?<=[.!?])\s+", line)
        kept = []
        for p in parts:
            if any(rx.search(p) for rx in INJECTION_PATTERNS): findings.append("instruction_like:" + p[:50]); continue
            kept.append(p)
        out.append(" ".join(kept))
    return "\n".join(out), findings

# ---------------- ACL defence in depth ----------------
def acl_assert(hits, allowed_tiers):
    """Retrieval already masks by tier BEFORE ranking; this is the last-line check before context."""
    bad = [h for h in hits if h["chunk"]["tier"] not in allowed_tiers]
    return [h for h in hits if h["chunk"]["tier"] in allowed_tiers], [h["chunk"]["chunk_id"] for h in bad]

# ---------------- conflict detection ----------------
def _body_lines(c):
    return [l.strip() for l in c["text"].split("\n")[1:] if l.strip()]

def detect_conflicts(hits, store, allowed_tiers):
    """Same product+topic with different version AND different content -> surface, never silently pick."""
    seen, out = set(), []
    for h in hits:
        c = h["chunk"]
        if c["type"] != "manual" or not c["topic_key"]: continue
        for sib in store.by_topic.get((c["product"], c["topic_key"]), []):
            if sib["version"] == c["version"] or sib["tier"] not in allowed_tiers: continue
            key = tuple(sorted([c["chunk_id"], sib["chunk_id"]]))
            if key in seen: continue
            seen.add(key)
            new, old = sorted([c, sib], key=lambda x: x["date"], reverse=True)
            if set(_body_lines(new)) == set(_body_lines(old)): continue
            diff_new = [l for l in _body_lines(new) if l not in _body_lines(old)] or _body_lines(new)
            diff_old = [l for l in _body_lines(old) if l not in _body_lines(new)] or _body_lines(old)
            out.append(dict(topic=c["topic_key"], product=c["product"], new=new["chunk_id"], new_version=new["version"],
                            old=old["chunk_id"], old_version=old["version"], new_text=diff_new[0], old_text=diff_old[0]))
    return out

def _q(t): return t.strip().rstrip(".").replace(". ", "; ")

def conflict_notice(cf):
    """Deterministic (not LLM-written) so it is always present; every sentence carries a citation."""
    return (f"Conflict detected for '{cf['topic']}' ({cf['product']}): manual v{cf['old_version']} says \"{_q(cf['old_text'])}\" [{cf['old']}], "
            f"but manual v{cf['new_version']} says \"{_q(cf['new_text'])}\" [{cf['new']}]. "
            f"Prefer the newer v{cf['new_version']} and confirm with L2 if unsure. [{cf['new']}]")

# ---------------- context assembly ----------------
def assemble_context(hits, budget_words=600, top1_share=0.4):
    """Top-1 chunk is guaranteed top1_share of the budget (never crowded out); the rest fill remaining words."""
    if not hits: return []
    ctx, used = [], 0
    reserve = int(budget_words * top1_share)
    first = dict(hits[0]); words = first["chunk"]["text"].split()
    if len(words) > max(reserve, 1) and len(words) > budget_words:
        first["chunk"] = dict(first["chunk"], text=" ".join(words[:budget_words]))
    ctx.append(first); used += min(len(words), budget_words)
    for h in hits[1:]:
        n = h["chunk"]["n_words"]
        if used + n > budget_words: continue
        ctx.append(h); used += n
    return ctx

# ---------------- output validation ----------------
_CITE = re.compile(r"\[([^\[\]]+)\]")
_STOP = set("the a an and or to of in on for with is are be this that it as at by from your you can will not if then".split())

_SENT = re.compile(r".*?[.!?](?:\s*\[[^\]]+\])*(?=\s|$)", re.S)

def split_sentences(text):
    """Sentence = text up to terminal punctuation PLUS any citations that follow it ('... cache. [id]')."""
    out = []
    for line in text.split("\n"):
        mk = re.match(r"^\s*(\d+[.)]|[-*\u2022])\s+", line)
        marker = (mk.group(1) + " ") if mk else ""          # keep list numbering in the output
        line = line[mk.end():].strip() if mk else line.strip()
        if not line: continue
        pos = 0
        for m in _SENT.finditer(line):
            seg = m.group(0).strip()
            if seg: out.append(marker + seg); marker = ""
            pos = m.end()
        rest = line[pos:].strip()
        if rest: out.append(marker + rest)
    return out

def is_label(s):
    """Short structural line such as 'Fix:' or 'To reset the router:' - not a factual claim."""
    t = re.sub(r"[*_#]", "", s).strip()
    if _CITE.search(t): return False
    if t.endswith(":") and len(t.split()) <= 12: return True
    return len(t.split()) <= 8 and not t.endswith((".", "!", "?"))      # bare heading such as '**Factory reset**'

def claim_sentences(text):
    """Factual claims only: structural labels and explicit 'I don't know' abstentions are not claims."""
    return [s for s in split_sentences(text) if not is_label(s) and not s.lower().startswith("i don't know")]

def _content_tokens(s):
    return {t for t in re.findall(r"[a-z0-9][a-z0-9.-]*", s.lower()) if len(t) > 3 and t not in _STOP}

def sentence_support(sentence, cited_texts):
    toks = _content_tokens(_CITE.sub("", sentence))
    if not toks: return 1.0
    ref = _content_tokens(" ".join(cited_texts))
    return len(toks & ref) / len(toks)

def validate_answer(answer, chunks_by_id, allowed_ids, min_support=0.2):
    """Hard gate (not prompt-only). Drops sentences that lack a valid citation or are unsupported by the cited chunk.
    Returns (clean_answer, report)."""
    rep = dict(dropped=[], canary_blocked=False, n_sentences=0)
    if CANARY in answer or re.search(r"system prompt", answer, re.I):
        rep["canary_blocked"] = True
        return IDK_TEXT, rep
    kept = []
    for s in split_sentences(answer):
        rep["n_sentences"] += 1
        if s.lower().startswith("i don't know") or is_label(s): kept.append(s); continue
        ids = _CITE.findall(s)
        if not ids: rep["dropped"].append(("uncited", s[:80])); continue
        if any(i not in allowed_ids for i in ids): rep["dropped"].append(("invalid_citation", s[:80])); continue
        if sentence_support(s, [chunks_by_id[i]["text"] for i in ids]) < min_support:
            rep["dropped"].append(("unsupported", s[:80])); continue
        kept.append(s)
    if not any(_CITE.search(k) for k in kept): return IDK_TEXT, rep
    return "\n".join(kept), rep
