"""Calibrate drift thresholds on QUIET dev hours (no planted event), then evaluate on dev.

  python3 drift/calibrate.py --data data
Rule (the same for every detector): threshold = MARGIN x the largest |statistic| seen in a
quiet hour, never below a floor. Quiet = dev hours after day 7 whose window does not overlap
a planted event [start - window, max(end, start + 48 h)]. The planted events are only
excluded, never used to tune. Writes drift/thresholds.json and eval/drift_series.json.
"""
import argparse
import collections
import json
import pathlib
import sys
from datetime import timedelta

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from drift.detect import HERE, WINDOW_H, run_drift, two_sided  # noqa: E402
from tidemark_core.ledger import Ledger  # noqa: E402
from tidemark_core.scoring import score  # noqa: E402
from tidemark_core.validate import parse_ts  # noqa: E402

MARGIN = 1.25
FLOORS = {"volume": 0.25, "sentiment_shift": 0.15, "topic_shift": 0.03, "new_vocabulary": 0.03,
          "schema": 0.05, "quality": 0.03}


def score_all(ledger):
    return {i: score(e["text_clean"], e.get("rating")) for i, e in ledger.events().items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    a = ap.parse_args()
    d = pathlib.Path(a.data)
    ledger = Ledger.from_file(d / "stream" / "events_dev.jsonl")
    results = score_all(ledger)
    planted = json.load(open(d / "labels" / "dev_drift_events.json"))
    busy = [(parse_ts(e["start"]) - timedelta(hours=WINDOW_H),
             max(parse_ts(e["end"]), parse_ts(e["start"]) + timedelta(hours=48))) for e in planted]
    _, all_series = run_drift(ledger, ledger, results, results, thresholds_path=HERE / "_none.json")

    quiet_max = collections.defaultdict(float)
    for (kind, dim), points in all_series.items():
        group = kind if not dim else f"{kind}:{dim.split(':')[0]}"
        for h, value, _ in points:
            if any(lo <= h <= hi + timedelta(hours=WINDOW_H) for lo, hi in busy):
                continue
            quiet_max[group] = max(quiet_max[group], abs(value) if two_sided(kind) else value)
    thresholds = {g: round(max(MARGIN * m, FLOORS[g.split(":")[0]]), 4) for g, m in sorted(quiet_max.items())}
    thresholds["_rule"] = f"max(|statistic| on quiet dev hours) x {MARGIN}, floor {FLOORS}"
    json.dump(thresholds, open(HERE / "thresholds.json", "w"), indent=1)
    print("thresholds (group: quiet max -> threshold)")
    for g in sorted(quiet_max):
        print(f"  {g:26s} {quiet_max[g]:7.4f} -> {thresholds[g]}")
    out = {f"{k}|{dim}": [(h.strftime("%Y-%m-%dT%H"), round(v, 4)) for h, v, _ in pts]
           for (k, dim), pts in all_series.items()}
    json.dump(out, open(pathlib.Path(__file__).resolve().parents[1] / "eval" / "drift_series.json", "w"))


if __name__ == "__main__":
    main()
