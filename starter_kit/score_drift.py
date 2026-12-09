"""Score the drift alerts of a stream run against the planted drift events.

  python3 score_drift.py --events labels/dev_drift_events.json --report out/drift_report.json
  python3 score_drift.py --events hidden_drift_events.json --report hidden_drift_report.json          (instructor)

drift_report.json (written by your analyze_stream.py):
  {"alerts": [{"kind": "topic_shift", "dimension": "region:north", "detected_at": "2026-03-14T09:00:00Z",
               "value": 0.31, "threshold": 0.2, "evidence": {"top_terms": ["price", "increase"]}}, ...]}
  kind is one of volume, topic_shift, sentiment_shift, new_vocabulary, schema, quality. dimension is optional.
  detected_at is the EVENT time at which your detector fired (not the wall-clock time of your run).

events (dev_drift_events.json): [{"id": "d1", "kind": "topic_shift", "dimension": "plan:fibre100" (optional),
                                  "start": "2026-03-10T00:00:00Z", "end": "2026-03-12T00:00:00Z", "description": "..."}]

The rules (the same code scores the hidden stream):
  1. Alerts are sorted by detected_at. Alerts of the same kind within 6 hours of the FIRST alert of that kind in a run
     count as one alert (so an alert every hour becomes about one alert every 6 hours, which is still a lot).
  2. An alert matches a planted event if the kind is equal, the dimension is equal when both name one, and
     start <= detected_at <= max(end, start + 48 h). Each alert matches at most one event (the earliest one that fits).
  3. An event is found if at least one alert matches it. Its credit is 1 - delay/48 h, where delay = first matching alert
     minus start, never below 0. A missed event gets 0.
  4. delay_weighted_recall = mean credit over all planted events.
  5. precision = matching alerts / all alerts (after rule 1). No alerts at all gives precision 0.
  6. drift_score = mean(delay_weighted_recall, precision)          <- the number the marking bands use
Alerts that match nothing are your false alarms; they are listed so that you can see why each one fired.
"""
import argparse
import json
import statistics
import sys
from datetime import datetime, timedelta, timezone


def parse_time(s):
    t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def score(events, report, dedupe_hours=6.0, max_delay_hours=48.0):
    raw = report.get("alerts", []) if isinstance(report, dict) else report
    bad, alerts = [], []
    for a in raw:
        try:
            alerts.append((parse_time(a["detected_at"]), a))
        except (KeyError, ValueError, TypeError):
            bad.append(a)
    alerts.sort(key=lambda x: x[0])
    kept, anchor = [], {}
    for t, a in alerts:
        k = a.get("kind")
        if k in anchor and (t - anchor[k]) <= timedelta(hours=dedupe_hours):
            continue
        anchor[k] = t
        kept.append((t, a))
    evs = sorted(events, key=lambda e: parse_time(e["start"]))
    first = {e["id"]: None for e in evs}
    matched, false_alarms = 0, []
    for t, a in kept:
        hit = None
        for e in evs:
            s, en = parse_time(e["start"]), parse_time(e["end"])
            hi = max(en, s + timedelta(hours=max_delay_hours))
            if a.get("kind") != e["kind"]:
                continue
            if e.get("dimension") and a.get("dimension") and e["dimension"] != a["dimension"]:
                continue
            if s <= t <= hi:
                hit = e
                break
        if hit is None:
            false_alarms.append({"kind": a.get("kind"), "dimension": a.get("dimension"), "detected_at": a["detected_at"]})
        else:
            matched += 1
            if first[hit["id"]] is None:
                first[hit["id"]] = t
    per_event, credits, delays = [], [], []
    for e in evs:
        t = first[e["id"]]
        if t is None:
            per_event.append({"id": e["id"], "kind": e["kind"], "found": False, "credit": 0.0})
            credits.append(0.0)
        else:
            delay = (t - parse_time(e["start"])).total_seconds() / 3600
            credit = max(0.0, 1 - delay / max_delay_hours)
            per_event.append({"id": e["id"], "kind": e["kind"], "found": True, "delay_hours": round(delay, 2), "credit": round(credit, 3)})
            credits.append(credit)
            delays.append(delay)
    recall = sum(credits) / len(credits) if credits else 0.0
    precision = matched / len(kept) if kept else 0.0
    out = {"planted_events": len(evs), "found": len(delays), "missed": len(evs) - len(delays),
           "alerts_raw": len(raw), "alerts_after_merge": len(kept), "matching_alerts": matched,
           "false_alarms": len(false_alarms), "false_alarm_list": false_alarms[:20],
           "median_delay_hours": round(statistics.median(delays), 2) if delays else None,
           "delay_weighted_recall": round(recall, 3), "precision": round(precision, 3),
           "drift_score": round((recall + precision) / 2, 3), "per_event": per_event}
    if bad:
        out["alerts_ignored_bad_detected_at"] = len(bad)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--events", required=True)
    ap.add_argument("--report", required=True)
    ap.add_argument("--dedupe-hours", type=float, default=6.0)
    ap.add_argument("--max-delay-hours", type=float, default=48.0)
    a = ap.parse_args(argv)
    try:
        with open(a.events, encoding="utf-8") as fh:
            events = json.load(fh)
        if isinstance(events, dict):
            events = events.get("events", [])
        with open(a.report, encoding="utf-8") as fh:
            report = json.load(fh)
        out = score(events, report, a.dedupe_hours, a.max_delay_hours)
    except (ValueError, KeyError, OSError) as e:
        print("cannot read the files: %s" % e, file=sys.stderr)
        return 2
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
