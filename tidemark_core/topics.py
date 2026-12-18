"""Assign a topic to a message with an exported NMF model, in pure Python (Lambda-ready).

Each topic k is a non-negative weight vector over terms (row k of NMF's H). A new message
is turned into the same TF-IDF vector x (S3 unigrams, sublinear tf, L2 norm) and gets the
topic whose L2-normalised term vector has the highest dot product with x (cosine
similarity). If the best similarity is below the residual threshold, the message goes to
the residual topic -1: "none of the known topics" (new or off-topic content).
"""
import json
import math

from tidemark_core.textfeatures import topic_tokens

RESIDUAL = -1


def export_topics(vectorizer, nmf, path, version, docs, names=None, residual_quantile=0.05):
    terms = vectorizer.get_feature_names_out()
    comps = []
    for row in nmf.components_:
        norm = math.sqrt(float((row ** 2).sum())) or 1.0
        comps.append({terms[j]: round(float(v) / norm, 6) for j, v in enumerate(row) if v > 1e-6})
    model = {"version": version, "idf": {t: round(float(v), 6) for t, v in zip(terms, vectorizer.idf_)},
             "topics": comps, "names": names or [f"topic_{i}" for i in range(len(comps))], "threshold": 0.0}
    # residual threshold: the similarity below which only the 5 % least typical reference messages fall
    sims = sorted(assign(model, d)[1] for d in docs)
    model["threshold"] = round(sims[int(residual_quantile * len(sims))], 6)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(model, fh, ensure_ascii=False, separators=(",", ":"))


def load_topics(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def vector(model, text):
    counts = {}
    for tok in topic_tokens(text):
        if tok in model["idf"]:
            counts[tok] = counts.get(tok, 0) + 1
    weights = {t: (1 + math.log(c)) * model["idf"][t] for t, c in counts.items()}
    norm = math.sqrt(sum(w * w for w in weights.values())) or 1.0
    return {t: w / norm for t, w in weights.items()}


def assign(model, text):
    """(topic id, similarity). Topic -1 = residual."""
    x = vector(model, text)
    if not x:
        return RESIDUAL, 0.0
    sims = [sum(w * comp.get(t, 0.0) for t, w in x.items()) for comp in model["topics"]]
    best = max(range(len(sims)), key=sims.__getitem__)
    if sims[best] < model.get("threshold", 0.0):
        return RESIDUAL, round(sims[best], 4)
    return best, round(sims[best], 4)
