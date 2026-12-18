"""Day 4 checkpoint: do the Iceberg tables hold exactly the right rows?

  python3 scripts/check_iceberg.py --dev-checks data/dev_checks.json
Compares the main table and late_events with dev_checks.json, checks there is one
row per event and no erased customer anywhere, and prints a checksum: run it before
and after a second replay + micro-batch to prove idempotency (identical output).
"""
import argparse
import json
import os
import sys

import boto3

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_athena import athena_context, run  # noqa: E402

SUMMARY = """
SELECT
  (SELECT count(*) FROM {db}.feedback_events)                                   AS main_rows,
  (SELECT count(DISTINCT event_id) FROM {db}.feedback_events)                   AS main_distinct_ids,
  (SELECT count(*) FROM {db}.late_events)                                       AS late_rows,
  (SELECT count(*) FROM {db}.erased_customers)                                  AS erased_customers,
  (SELECT count(*) FROM {db}.feedback_events
     WHERE customer_key IN (SELECT customer_key FROM {db}.erased_customers))
  + (SELECT count(*) FROM {db}.late_events
     WHERE customer_key IN (SELECT customer_key FROM {db}.erased_customers))    AS erased_rows_left,
  (SELECT count(*) FROM {db}.feedback_events WHERE status = 'edited')
  + (SELECT count(*) FROM {db}.late_events WHERE status = 'edited')             AS edited_rows,
  (SELECT sum(length(text_clean)) FROM {db}.feedback_events)                    AS text_checksum,
  (SELECT count(*) FROM {db}.scores)                                            AS scores_rows
"""
BY_DAY = "SELECT CAST(date(event_time) AS varchar), count(*) FROM {db}.{table} GROUP BY 1"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev-checks", required=True)
    ap.add_argument("--region", default="us-east-1")
    ap.add_argument("--project", default="tidemark")
    a = ap.parse_args()
    expected = json.load(open(a.dev_checks, encoding="utf-8"))
    ctx = athena_context(a.region, a.project)
    client = boto3.client("athena", region_name=a.region)
    db = ctx["DATABASE"]

    rows, _ = run(client, SUMMARY.format(db=db), ctx["WORKGROUP"])
    s = {k: int(v or 0) for k, v in zip(rows[0], rows[1])}
    want = {"main_rows": sum(expected["events_per_day_main_table"].values()),
            "late_rows": expected["late"], "erased_customers": expected["erase_requests"],
            "erased_rows_left": 0, "edited_rows": expected["edited"],
            "scores_rows": sum(expected["events_per_day_main_table"].values()) + expected["late"]}
    bad = 0
    print("ICEBERG TABLES            athena  expected")
    for key, value in s.items():
        exp = s["main_rows"] if key == "main_distinct_ids" else want.get(key)
        verdict = "" if exp is None else ("OK" if value == exp else "MISMATCH")
        bad += verdict == "MISMATCH"
        print(f"  {key:22s} {value:9d}  {exp if exp is not None else '':>8}  {verdict}")

    for table, key in (("feedback_events", "events_per_day_main_table"), ("late_events", "late_events_by_day")):
        rows, _ = run(client, BY_DAY.format(db=db, table=table), ctx["WORKGROUP"])
        got = {r[0]: int(r[1]) for r in rows[1:]}
        diff = sorted(d for d in set(got) | set(expected[key]) if got.get(d, 0) != expected[key].get(d, 0))
        bad += bool(diff)
        print(f"{table:16s} by day: " + ("all days match" if not diff else f"MISMATCH on {diff}"))
    print("ALL MATCH" if not bad else "SOMETHING DIFFERS (before the last replay part, MISMATCH is expected)")


if __name__ == "__main__":
    main()
