"""The stronger sentiment model, runnable without scikit-learn (Lambda, analyze_stream.py).

export_model(): saves vocabulary, idf, coefficients and intercepts of a fitted
TF-IDF + LogisticRegression pipeline to JSON. predict(): recomputes the same TF-IDF
(sublinear tf, smooth idf, L2 norm) with the same pure-Python analyzer, then argmax(W.x + b).
"""
import json
import math

from tidemark_core.textfeatures import analyze


def model_text(text, rating=None):
    """The rating is part of the evidence: it is appended as a token ('rating4')."""
    return (text or "") + (f" rating{rating}" if isinstance(rating, int) else "")


def export_model(pipeline, setting, path, version):
    tfidf, lr = pipeline.named_steps["tfidf"], pipeline.named_steps["lr"]
    vocab = {term: int(i) for term, i in tfidf.vocabulary_.items()}
    model = {"version": version, "setting": setting, "classes": list(lr.classes_),
             "idf": [round(float(v), 6) for v in tfidf.idf_],
             "coef": [[round(float(v), 6) for v in row] for row in lr.coef_],
             "intercept": [round(float(v), 6) for v in lr.intercept_], "vocabulary": vocab}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(model, fh, ensure_ascii=False, separators=(",", ":"))


def load_model(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def scores(model, text, rating=None):
    counts = {}
    for tok in analyze(model_text(text, rating), model["setting"]):
        j = model["vocabulary"].get(tok)
        if j is not None:
            counts[j] = counts.get(j, 0) + 1
    weights = {j: (1 + math.log(c)) * model["idf"][j] for j, c in counts.items()}   # sublinear tf * idf
    norm = math.sqrt(sum(w * w for w in weights.values())) or 1.0
    return [b + sum(row[j] * w / norm for j, w in weights.items())
            for row, b in zip(model["coef"], model["intercept"])]


def predict(model, text, rating=None):
    s = scores(model, text, rating)
    return model["classes"][max(range(len(s)), key=s.__getitem__)]
