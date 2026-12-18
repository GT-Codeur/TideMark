"""R8 topics: NMF on the day 1-7 events, K chosen with evidence, exported for pure-Python use.

  python3 nlp/topics.py --data data --choose-k          # K = 4..14: coherence, stability, error  -> eval/topics_k.json + figure
  python3 nlp/topics.py --data data --k 9 --export      # fit, print top terms, export tidemark_core/models/topics_v1.json
Tokens: S3 unigrams without style words (R6 decision). No labels are used.
"""
# Names given after reading the top terms and 10 example messages of each topic (K = 10, seed 42).
NAMES_K10 = ["outage_reports", "price_and_plan_changes", "mobile_app", "bill_higher_than_expected",
             "speed_and_buffering", "router_and_connection", "statements_and_refunds",
             "technician_and_installation", "wifi_disconnects", "payments_and_late_fees"]
import argparse
import json
import sys
import warnings
from itertools import combinations

import numpy as np
from sklearn.decomposition import NMF
from sklearn.feature_extraction.text import TfidfVectorizer

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from nlp.common import ROOT, SEED, labelled_examples  # noqa: E402
from nlp.r6_study import npmi_coherence  # noqa: E402
from tidemark_core.textfeatures import topic_tokens  # noqa: E402
from tidemark_core.topics import assign, export_topics, load_topics  # noqa: E402

warnings.filterwarnings("ignore", category=FutureWarning, module="sklearn")
REFERENCE_END = "2026-03-08"          # days 1-7 = 1-7 March 2026


def reference_docs(data):
    _, events = labelled_examples(data)
    ref = [e for e in events.values() if e["event_time"] < REFERENCE_END]
    return [e["text_clean"] for e in ref], [e["language"] for e in ref], events


def fit(docs, k, seed=SEED, sample=None):
    vec = TfidfVectorizer(analyzer=topic_tokens, sublinear_tf=True, min_df=5, max_df=0.4)
    X = vec.fit_transform(docs if sample is None else [docs[i] for i in sample])
    nmf = NMF(n_components=k, init="nndsvda", random_state=seed, max_iter=600)
    W = nmf.fit_transform(X)
    return vec, nmf, W, X


def top_terms(vec, nmf, n=10):
    terms = vec.get_feature_names_out()
    return [[terms[i] for i in comp.argsort()[::-1][:n]] for comp in nmf.components_]


def stability(docs, k, runs=5):
    """Fit on 5 bootstrap samples (80 %); match each topic to its best twin; mean Jaccard of top-10 terms."""
    rng = np.random.default_rng(SEED)
    base = [set(t) for t in top_terms(*fit(docs, k)[:2])]
    scores = []
    for r in range(runs):
        sample = rng.choice(len(docs), size=int(0.8 * len(docs)), replace=False)
        other = [set(t) for t in top_terms(*fit(docs, k, seed=SEED + r + 1, sample=sample)[:2])]
        scores.append(np.mean([max(len(b & o) / len(b | o) for o in other) for b in base]))
    return float(np.mean(scores))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--choose-k", action="store_true")
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--export", action="store_true")
    a = ap.parse_args()
    docs, langs, events = reference_docs(a.data)
    if a.choose_k:
        doc_sets = [set(topic_tokens(d)) for d in docs]
        rows = []
        print(f"{'K':>3s} {'NPMI':>7s} {'stability':>10s} {'recon. error':>13s}")
        for k in range(4, 15):
            vec, nmf, W, X = fit(docs, k)
            coh = float(np.mean([npmi_coherence(t, doc_sets) for t in top_terms(vec, nmf)]))
            stab = stability(docs, k)
            rows.append({"k": k, "npmi": round(coh, 3), "stability": round(stab, 3),
                         "reconstruction_error": round(float(nmf.reconstruction_err_), 3)})
            print(f"{k:3d} {coh:7.3f} {stab:10.3f} {nmf.reconstruction_err_:13.3f}")
        json.dump({"reference_events": len(docs), "rows": rows}, open(ROOT / "eval" / "topics_k.json", "w"), indent=1)
        return
    vec, nmf, W, X = fit(docs, a.k)
    tops = top_terms(vec, nmf, 12)
    path = ROOT / "tidemark_core" / "models" / "topics_v1.json"
    if a.export:
        export_topics(vec, nmf, path, version="topics_v1", docs=docs,
                      names=NAMES_K10 if a.k == 10 else None)
        model = load_topics(path)
        ours = [assign(model, d)[0] for d in docs]
        share = {}
        for t in ours:
            share[t] = share.get(t, 0) + 1
        sk = list(W.argmax(axis=1))
        residual = sum(t == -1 for t in ours)
        agree = sum(o == s for o, s in zip(ours, sk) if o != -1) / max(1, len(docs) - residual)
        print(f"exported {path.name}; agreement with sklearn argmax {agree:.1%}; residual {residual}/{len(docs)}")
    for i, t in enumerate(tops):
        members = [l for l, w in zip(langs, W.argmax(axis=1)) if w == i]
        fr = sum(l == "fr" for l in members) / max(1, len(members))
        name = NAMES_K10[i] if a.k == 10 else f"topic_{i}"
        print(f"topic {i} {name:28s} n={len(members):4d} fr={fr:4.0%}  {' '.join(t)}")


if __name__ == "__main__":
    main()
