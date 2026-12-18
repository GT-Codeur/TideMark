"""R6 text-processing study: 5 settings compared on sentiment and on topic quality.

  python3 nlp/r6_study.py --data data          ->  eval/r6_study.json + table on screen
Sentiment: 5-fold stratified CV macro-F1 on the TRAIN part only (hold-out untouched).
Topics: NMF (K=8) on days 1-7 creates; NPMI coherence of each topic's top-10 terms, and
language separation = mean |French share in topic - French share overall| (lower = topics
shared by both languages, which is what we want).
"""
import argparse
import json
import math
import sys
from collections import Counter
from itertools import combinations

import numpy as np
from sklearn.decomposition import NMF
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import make_pipeline

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from nlp.common import ROOT, SEED, frozen_split, labelled_examples, vectorizer  # noqa: E402
from tidemark_core.textfeatures import SETTINGS, analyze  # noqa: E402

NAMES = {"S1": "lower-case word unigrams", "S2": "normalised words 1-2-grams",
         "S3": "normalised + bilingual map", "S4": "character 3-5-grams", "S5": "S3 words + S4 characters"}


def npmi_coherence(top_terms, doc_sets):
    n = len(doc_sets)
    df = Counter(t for d in doc_sets for t in d)
    scores = []
    for a, b in combinations(top_terms, 2):
        both = sum(1 for d in doc_sets if a in d and b in d)
        if both == 0:
            scores.append(-1.0)
            continue
        p_ab, p_a, p_b = both / n, df[a] / n, df[b] / n
        scores.append(math.log(p_ab / (p_a * p_b)) / -math.log(p_ab) if p_ab < 1 else 1.0)
    return float(np.mean(scores))


def topic_quality(setting, docs, langs, k=8):
    vec = vectorizer(setting, min_df=5, max_df=0.5)
    X = vec.fit_transform(docs)
    nmf = NMF(n_components=k, init="nndsvd", random_state=SEED, max_iter=400)
    W = nmf.fit_transform(X)
    terms = vec.get_feature_names_out()
    doc_sets = [set(analyze(d, setting)) for d in docs]
    tops = [[terms[i] for i in comp.argsort()[::-1][:10]] for comp in nmf.components_]
    coherence = float(np.mean([npmi_coherence(t, doc_sets) for t in tops]))
    assign = W.argmax(axis=1)
    fr_all = np.mean([l == "fr" for l in langs])
    sep = []
    for t in range(k):
        members = [langs[i] for i in range(len(docs)) if assign[i] == t]
        if members:
            sep.append(abs(np.mean([l == "fr" for l in members]) - fr_all))
    return coherence, float(np.mean(sep)), tops


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    a = ap.parse_args()
    rows, events = labelled_examples(a.data)
    train, _ = frozen_split(rows)
    X = [r["text"] for r in train]
    y = [r["sentiment"] for r in train]
    ref = [e for e in events.values() if e["event_time"] < "2026-03-08"]       # days 1-7
    docs, langs = [e["text_clean"] for e in ref], [e["language"] for e in ref]
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    results = []
    print(f"{'setting':4s} {'description':30s} {'sentiment macro-F1 (CV)':>24s} {'topic NPMI':>11s} {'lang. sep.':>10s}")
    for s in SETTINGS:
        model = make_pipeline(vectorizer(s), LogisticRegression(class_weight="balanced", max_iter=3000, C=4.0))
        f1 = cross_val_score(model, X, y, cv=cv, scoring="f1_macro")
        coh, sep, tops = topic_quality(s, docs, langs)
        results.append({"setting": s, "description": NAMES[s], "sentiment_macro_f1_mean": round(f1.mean(), 3),
                        "sentiment_macro_f1_std": round(f1.std(), 3), "topic_npmi": round(coh, 3),
                        "language_separation": round(sep, 3), "example_topics": [t[:6] for t in tops[:3]]})
        print(f"{s:4s} {NAMES[s]:30s} {f1.mean():17.3f} ± {f1.std():.3f} {coh:11.3f} {sep:10.3f}")
    out = ROOT / "eval" / "r6_study.json"
    json.dump({"protocol": "5-fold stratified CV on the 600 training labels (seed 42); NMF K=8 on "
                           f"{len(docs)} day 1-7 events", "results": results}, open(out, "w"), indent=1)
    print(f"saved {out}")


if __name__ == "__main__":
    main()
