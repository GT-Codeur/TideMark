"""Day 3 checkpoint: quality report and daily counts from Athena vs dev_checks.json.

  python3 scripts/check_quality.py --dev-checks data/dev_checks.json
"""
import argparse
import json
import os
import sys

import boto3

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_athena import athena_context, run, statements  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev-checks", required=True)
    ap.add_argument("--region", default="us-east-1")
    ap.add_argument("--project", default="tidemark")
    a = ap.parse_args()
    expected = json.load(open(a.dev_checks, encoding="utf-8"))
    ctx = athena_context(a.region, a.project)
    client = boto3.client("athena", region_name=a.region)

    (sql,) = statements("sql/queries/quality_report.sql", ctx)
    rows, _ = run(client, sql, ctx["WORKGROUP"])
    report = {k: int(v) for k, v in zip(rows[0], rows[1])}
    bad = 0
    print("QUALITY REPORT          athena  dev_checks")
    for key, value in report.items():
        ok = value == expected.get(key)
        bad += not ok
        print(f"  {key:20s} {value:7d} {expected.get(key, '-'):>10}  {'OK' if ok else 'MISMATCH'}")

    (sql,) = statements("sql/queries/daily_counts.sql", ctx)
    rows, _ = run(client, sql, ctx["WORKGROUP"])
    days = {r[0]: (int(r[1]), int(r[2])) for r in rows[1:]}
    daily_bad = [d for d, n in expected["events_per_day_main_table"].items() if days.get(d, (0, 0))[0] != n]
    late_bad = [d for d, n in expected["late_events_by_day"].items() if days.get(d, (0, 0))[1] != n]
    print(f"DAILY COUNTS: {len(expected['events_per_day_main_table']) - len(daily_bad)}/"
          f"{len(expected['events_per_day_main_table'])} days match"
          + (f"  MISMATCH on {daily_bad}" if daily_bad else ""))
    print(f"LATE BY DAY:  {'all match' if not late_bad else 'MISMATCH on ' + str(late_bad)}")
    print("ALL MATCH" if not (bad or daily_bad or late_bad) else "SOMETHING DIFFERS: read the lines above")


if __name__ == "__main__":
    main()
