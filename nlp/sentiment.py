"""R7 sentiment: word-list baseline vs TF-IDF + logistic regression (class_weight balanced).

  python3 nlp/sentiment.py --data data
Tunes C by 5-fold CV on the training labels, evaluates both models ONCE on the frozen
hold-out (per class, macro-F1, by source, by language), lists the hold-out errors,
then refits on all 800 labels and exports the model for the Lambda / analyze_stream.py.
"""
import argparse
import json
import sys

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, f1_score
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from nlp.common import CLASSES, ROOT, SEED, frozen_split, labelled_examples, vectorizer  # noqa: E402
from tidemark_core import sentiment_lexicon  # noqa: E402
from tidemark_core.sentiment_linear import export_model, load_model, model_text, predict  # noqa: E402

SETTING = "S2"   # chosen in the R6 study (most stable sentiment F1, readable features)


def report(name, y_true, y_pred, rows):
    out = {"model": name, "macro_f1": round(f1_score(y_true, y_pred, average="macro"), 3),
           "per_class": {c: {k: round(v, 3) for k, v in m.items() if k != "support"} | {"n": int(m["support"])}
                         for c, m in classification_report(y_true, y_pred, labels=CLASSES, output_dict=True,
                                                           zero_division=0).items() if c in CLASSES}}
    for group in ("source", "language"):
        out[f"by_{group}"] = {}
        for g in sorted({r[group] for r in rows}):
            idx = [i for i, r in enumerate(rows) if r[group] == g]
            out[f"by_{group}"][g] = {"n": len(idx), "macro_f1": round(f1_score(
                [y_true[i] for i in idx], [y_pred[i] for i in idx], average="macro", labels=CLASSES,
                zero_division=0), 3), "accuracy": round(float(np.mean([y_true[i] == y_pred[i] for i in idx])), 3)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    a = ap.parse_args()
    rows, _ = labelled_examples(a.data)
    train, hold = frozen_split(rows)

    pipe = Pipeline([("tfidf", vectorizer(SETTING)),
                     ("lr", LogisticRegression(class_weight="balanced", max_iter=3000))])
    grid = GridSearchCV(pipe, {"lr__C": [0.5, 1, 2, 4, 8, 16]}, scoring="f1_macro",
                        cv=StratifiedKFold(5, shuffle=True, random_state=SEED))
    grid.fit([model_text(r["text"], r["rating"]) for r in train], [r["sentiment"] for r in train])
    best_c = grid.best_params_["lr__C"]
    print(f"best C = {best_c} (CV macro-F1 {grid.best_score_:.3f})")

    y = [r["sentiment"] for r in hold]
    base = [sentiment_lexicon.predict(r["text"], r["rating"]) for r in hold]
    strong = list(grid.predict([model_text(r["text"], r["rating"]) for r in hold]))
    results = [report("word-list baseline", y, base, hold), report(f"TF-IDF {SETTING} + LogReg", y, strong, hold)]
    for res in results:
        print(f"\n{res['model']}: macro-F1 {res['macro_f1']}")
        for c, m in res["per_class"].items():
            print(f"   {c:9s} P {m['precision']:.3f}  R {m['recall']:.3f}  F1 {m['f1-score']:.3f}  n {m['n']}")
        print("   by source  :", {g: v["macro_f1"] for g, v in res["by_source"].items()})
        print("   by language:", {g: v["macro_f1"] for g, v in res["by_language"].items()})
    errors = [{"event_id": r["event_id"], "source": r["source"], "language": r["language"], "rating": r["rating"],
               "true": t, "predicted": p, "text": r["text"]} for r, t, p in zip(hold, y, strong) if t != p]
    print(f"\n{len(errors)} hold-out errors of the stronger model (eval/sentiment_errors.json)")

    # final model: refit on all 800 labels with the chosen C, then export
    pipe.set_params(lr__C=best_c).fit([model_text(r["text"], r["rating"]) for r in rows],
                                      [r["sentiment"] for r in rows])
    path = ROOT / "tidemark_core" / "models" / "sentiment_v1.json"
    export_model(pipe, SETTING, path, version="sentiment_v1")
    model = load_model(path)
    check = rows[:200]
    same = sum(predict(model, r["text"], r["rating"]) == p for r, p in
               zip(check, pipe.predict([model_text(r["text"], r["rating"]) for r in check])))
    print(f"exported {path.name}: pure-Python parity {same}/{len(check)}")
    json.dump({"setting": SETTING, "best_C": best_c, "cv_macro_f1": round(grid.best_score_, 3),
               "holdout": results, "parity": f"{same}/{len(check)}"}, open(ROOT / "eval" / "sentiment.json", "w"),
              indent=1)
    json.dump(errors, open(ROOT / "eval" / "sentiment_errors.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
