"""Concept drift (R10): does the model stay right as labels arrive late?

Labels in late_labels.jsonl become known only at `labelled_at` (days after the event).
At each new label, take the last WINDOW labels known so far and compute the macro-F1 of
the frozen model's predictions on them; compare with the hold-out macro-F1 (0.968).
A drop larger than MAX_DROP for CONSECUTIVE checks is a concept-drift warning.
It is kept in drift_metrics / SNS and NOT added to drift_report.json: none of the six
scorable kinds is "concept", and an unmatched alert would only cost precision (D-034).
"""
import json

from sklearn.metrics import f1_score

WINDOW, MAX_DROP, CONSECUTIVE, BASELINE = 100, 0.10, 3, 0.968


def concept_drift(late_labels_path, predictions):
    labels = sorted((json.loads(l) for l in open(late_labels_path, encoding="utf-8") if l.strip()),
                    key=lambda r: r["labelled_at"])
    known, points, warnings, run = [], [], [], 0
    for lab in labels:
        if lab["event_id"] not in predictions:
            continue                                   # erased since, or never valid
        known.append((lab["sentiment"], predictions[lab["event_id"]]))
        if len(known) < WINDOW:
            continue
        recent = known[-WINDOW:]
        f1 = f1_score([t for t, _ in recent], [p for _, p in recent], average="macro",
                      labels=["negative", "neutral", "positive"], zero_division=0)
        points.append({"labelled_at": lab["labelled_at"], "macro_f1_last_100": round(f1, 3)})
        run = run + 1 if BASELINE - f1 > MAX_DROP else 0
        if run == CONSECUTIVE:
            warnings.append({"kind": "concept", "detected_at": lab["labelled_at"], "value": round(f1, 3),
                             "threshold": round(BASELINE - MAX_DROP, 3)})
    return {"labels_used": len(known), "series": points, "warnings": warnings,
            "rule": f"macro-F1 of the last {WINDOW} known labels < {BASELINE} - {MAX_DROP} for {CONSECUTIVE} checks"}
