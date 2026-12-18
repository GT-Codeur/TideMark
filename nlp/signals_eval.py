"""R9: evaluate the signal rules (and, for comparison, one logistic regression per signal).

  python3 nlp/signals_eval.py --data data
Rules have no training: they were written looking at the TRAIN labels only, and are
measured on the hold-out. The classifiers use the same frozen split.
"""
import argparse
import json
import sys
import warnings

from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_recall_fscore_support

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from nlp.common import ROOT, SIGNALS, frozen_split, labelled_examples, vectorizer  # noqa: E402
from tidemark_core.signals import detect  # noqa: E402

warnings.filterwarnings("ignore", category=FutureWarning, module="sklearn")


def prf(y, p):
    pr, rc, f1, _ = precision_recall_fscore_support(y, p, average="binary", zero_division=0)
    return {"precision": round(pr, 3), "recall": round(rc, 3), "f1": round(f1, 3),
            "tp": int(sum(a and b for a, b in zip(y, p))), "fp": int(sum(b and not a for a, b in zip(y, p))),
            "fn": int(sum(a and not b for a, b in zip(y, p)))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    a = ap.parse_args()
    rows, _ = labelled_examples(a.data)
    train, hold = frozen_split(rows)
    rule_pred = [set(detect(r["text"])) for r in hold]
    out = {"rules": {}, "logreg_S4": {}}
    print(f"{'signal':16s} {'rules P':>8s} {'R':>6s} {'F1':>6s}   {'logreg P':>9s} {'R':>6s} {'F1':>6s}   n(hold-out)")
    for s in SIGNALS:
        y = [s in r["signals"] for r in hold]
        out["rules"][s] = prf(y, [s in p for p in rule_pred])
        clf = LogisticRegression(class_weight="balanced", max_iter=3000)
        vec = vectorizer("S4")
        clf.fit(vec.fit_transform([r["text"] for r in train]), [s in r["signals"] for r in train])
        out["logreg_S4"][s] = prf(y, list(clf.predict(vec.transform([r["text"] for r in hold]))))
        r_, l_ = out["rules"][s], out["logreg_S4"][s]
        print(f"{s:16s} {r_['precision']:8.3f} {r_['recall']:6.3f} {r_['f1']:6.3f}   "
              f"{l_['precision']:9.3f} {l_['recall']:6.3f} {l_['f1']:6.3f}   {sum(y)}")
    errors = []
    for r, p in zip(hold, rule_pred):
        for s in SIGNALS:
            truth, pred = s in r["signals"], s in p
            if truth != pred:
                errors.append({"event_id": r["event_id"], "signal": s,
                               "kind": "miss" if truth else "false alarm", "language": r["language"], "text": r["text"]})
    print(f"\n{len(errors)} rule errors on the hold-out (eval/signal_errors.json)")
    json.dump(out, open(ROOT / "eval" / "signals.json", "w"), indent=1)
    json.dump(errors, open(ROOT / "eval" / "signal_errors.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
