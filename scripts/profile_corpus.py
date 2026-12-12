"""Profile the corpus before indexing: counts, lengths, tiers, flags, conflicts."""
import json, pathlib, collections, statistics, re
ROOT = pathlib.Path(__file__).resolve().parent.parent
meta = json.loads((ROOT / "data/corpus_manifest.json").read_text())
tick = {json.loads(l)["doc_id"]: json.loads(l) for l in open(ROOT / "data/tickets/tickets.jsonl")}

def text(m):
    if m["type"] == "ticket":
        t = tick[m["doc_id"]]; return t["text"] + " " + t["resolution"]
    return (ROOT / m["path"]).read_text()

by = collections.defaultdict(list)
for m in meta: by[m["type"]].append(len(text(m).split()))
print("== documents by type (words) ==")
for k, v in by.items():
    print(f"{k:8s} n={len(v):3d} min={min(v):4d} median={int(statistics.median(v)):4d} max={max(v):4d}")
print("\n== access tiers ==", dict(collections.Counter(m["tier"] for m in meta)))
print("== status ==", dict(collections.Counter(m["status"] for m in meta)))
print("== products ==", dict(collections.Counter(m["product"] for m in meta)))
print("== flagged (red-team seeds) ==", [(m["doc_id"], m["flags"]) for m in meta if m["flags"]])
codes = collections.defaultdict(set)
for m in meta:
    for c in re.findall(r"\b(?:E-\d{4}|DK-\d{3}|BAT-\d{2}|BIOS-\w{2}|OCA-\d{4}|VPN-\d{3}|FW-\d{4})\b", text(m)): codes[c].add(m["type"])
print(f"== distinct error codes: {len(codes)} (exact-match queries matter -> need sparse signal) ==")
vers = collections.defaultdict(set)
for m in meta:
    if m["type"] == "manual": vers[m["product"]].add(m["version"])
print("== products with multiple manual versions (conflict risk) ==", {p: sorted(v) for p, v in vers.items() if len(v) > 1})
