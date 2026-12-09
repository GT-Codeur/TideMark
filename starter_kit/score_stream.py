"""Score the text analytics of a stream run (sentiment, topics, signals, personal data, erasures).

  python3 score_stream.py --key dev_labels.json --results out/results.json
  python3 score_stream.py --key hidden_key.json --results hidden_results.json --strict          (instructor, marking mode)

results.json (written by your analyze_stream.py):
  {"events": {"e000123": {"text_clean": "...personal data removed...", "sentiment": "negative", "topic": 2,
                          "signals": ["outage_report"], "language": "en"}, ...},
   "quality": {"received": 9140, "valid": 9011, "rejected": 129, "duplicates": 271, "late": 83, "edited": 40, "erased": 12}}
`quality` is optional here (it is what you compare with dev_checks.json). A flat dict keyed by event id is also accepted.

key (dev_labels.json): {"e000123": {"sentiment": "negative", "signals": ["outage_report"], "source": "chat"}, ...}
  The hidden key also holds "topic", "pii" lists and "erased": true for events that an erasure request removed.

What is scored (only parts present in both files; --strict scores a missing part as 0):
  sentiment   macro-F1 over negative / neutral / positive, per-class precision and recall, and a breakdown by source
  topics      NMI between your topic numbers and the key's topics (the numbers themselves do not matter)
  signals     precision / recall / F1 for churn_risk, outage_report, billing_dispute, escalation
  composite   mean(sentiment macro-F1, topic NMI, mean F1 of churn_risk and escalation)   <- the number the marking bands use
  personal_data  events whose text_clean still holds an e-mail address, a phone number, or a string the key lists
  erasure     events the key marks as erased that are still in your results
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import textmetrics as M

SIGNALS = ("churn_risk", "outage_report", "billing_dispute", "escalation")
COMPOSITE = ("churn_risk", "escalation")


def events_of(results):
    if isinstance(results, dict):
        ev = results.get("events", results)
        if isinstance(ev, list):
            return {r["event_id"]: r for r in ev}
        return ev
    if isinstance(results, list):
        return {r["event_id"]: r for r in results}
    raise ValueError("results.json must be a dict with an 'events' dict, or a dict/list of events")


def score(key, results, strict=False):
    ev = events_of(results)
    erased = [i for i, k in key.items() if k.get("erased")]
    live = {i: k for i, k in key.items() if not k.get("erased")}
    r = M.score_items(live, ev, SIGNALS, COMPOSITE, "source", strict)
    r["extra_events_not_in_key"] = sum(1 for i in ev if i not in key)
    if erased:
        present = [i for i in erased if i in ev and (ev[i].get("text_clean") or ev[i].get("sentiment"))]
        r["erasure"] = {"erased_in_key": len(erased), "still_in_results": len(present), "examples": present[:5]}
    if isinstance(results, dict) and isinstance(results.get("quality"), dict):
        r["quality_reported"] = results["quality"]
    return r


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--key", required=True)
    ap.add_argument("--results", required=True)
    ap.add_argument("--strict", action="store_true", help="marking mode: a missing part scores 0")
    a = ap.parse_args(argv)
    try:
        key = M.load_keyed(a.key, ("event_id", "id"))
        with open(a.results, encoding="utf-8") as fh:
            results = json.load(fh)
        out = score(key, results, a.strict)
    except (ValueError, KeyError, OSError) as e:
        print("cannot read the files: %s" % e, file=sys.stderr)
        return 2
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
