"""Tune the 'I don't know' cutoff per version+tier on the DEV split; report on TEST.
objective = false_idk + bad_answer   (bad_answer = answered while unanswerable OR top-1 not an expected doc)
This is the 'minimise false IDK and low-confidence hallucination' trade-off; re-run after ANY retrieval change."""
import argparse, json, pathlib
import numpy as np
from src import pipeline, versioning
from eval.run_eval import load_golden

ROOT = pathlib.Path(__file__).resolve().parent.parent
TH = ROOT / "config/thresholds.json"

def collect(version, tier, split):
    pipeline.warm(version); man = versioning.load_manifest(version); retr = pipeline.get_retriever(version); out = []
    for it in load_golden(split):
        hits, conf = retr.search(it["question"], it["role"], man["top_k"], tier)
        top_ok = bool(hits) and hits[0]["chunk"]["doc_id"] in set(it["expected_docs"])
        out.append((conf, it["answerable"], top_ok))
    return out

def score(data, thr):
    fi = ba = 0
    for conf, ans, top_ok in data:
        answered = conf >= thr
        if ans and not answered: fi += 1
        if answered and (not ans or not top_ok): ba += 1
    return fi, ba

def sweep(version, tier, write=False):
    dev, test = collect(version, tier, "dev"), collect(version, tier, "test")
    confs = sorted({c for c, _, _ in dev}); cands = [confs[0] - 1e-3] + [(a + b) / 2 for a, b in zip(confs, confs[1:])] + [confs[-1] + 1e-3]
    rows = [(t, *score(dev, t)) for t in cands]; best = min(r[1] + r[2] for r in rows)
    opt = [r[0] for r in rows if r[1] + r[2] == best]; thr = float(np.median(opt))      # middle of the optimal plateau = most robust
    fi, ba = score(dev, thr); tfi, tba = score(test, thr)
    nA, nT = sum(1 for _, a, _ in dev if a), len(dev); tA, tN = sum(1 for _, a, _ in test if a), len(test)
    print(f"\n[{version}/{tier}] chosen threshold = {thr:.4f}  (optimal plateau {min(opt):.3f}..{max(opt):.3f})")
    print(f"  dev : false_idk={fi}/{nA}  bad_answer={ba}/{nT}   test: false_idk={tfi}/{tA}  bad_answer={tba}/{tN}")
    csv = ROOT / f"eval/threshold_{version}_{tier}.csv"
    csv.write_text("threshold,false_idk,bad_answer\n" + "\n".join(f"{t:.4f},{a},{b}" for t, a, b in rows))
    if write:
        d = json.loads(TH.read_text()) if TH.exists() else {}
        d.setdefault(version, {})[tier] = round(thr, 4); TH.write_text(json.dumps(d, indent=1))
        m = versioning.load_manifest(version); m["idk_threshold"][tier] = round(thr, 4); versioning.save_manifest(version, m)
    return thr

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--versions", default="v1,v2"); ap.add_argument("--write", action="store_true")
    for v in ap.parse_args().versions.split(","):
        for t in versioning.load_manifest(v)["tiers"]: sweep(v, t, ap.parse_args().write)
