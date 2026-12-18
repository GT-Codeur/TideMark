"""Run one or more SQL statements from a file in Athena and print the results.

  python3 scripts/run_athena.py sql/ddl/01_landing_tables.sql
  python3 scripts/run_athena.py sql/queries/quality_report.sql

${BUCKET} and ${DATABASE} are filled in automatically; other ${NAMES} come from
--var NAME=value (e.g. --var SNAPSHOT=1234). Statements are separated by ';' and run
one after another (Athena runs one statement per query).
"""
import argparse
import os
import sys
import time

import boto3

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from tidemark_core.sqlfile import statements as _statements  # noqa: E402


def athena_context(region, project):
    account = boto3.client("sts", region_name=region).get_caller_identity()["Account"]
    return {"BUCKET": f"{project}-data-{account}-{region}", "DATABASE": project,
            "WORKGROUP": f"{project}-wg"}


def statements(path, ctx):
    return _statements(path, ctx)


def run(client, sql, workgroup):
    qid = client.start_query_execution(QueryString=sql, WorkGroup=workgroup)["QueryExecutionId"]
    while True:
        q = client.get_query_execution(QueryExecutionId=qid)["QueryExecution"]
        state = q["Status"]["State"]
        if state in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(1)
    if state != "SUCCEEDED":
        raise RuntimeError(f"{state}: {q['Status'].get('StateChangeReason', '')}\n{sql[:300]}")
    rows = []
    for page in client.get_paginator("get_query_results").paginate(QueryExecutionId=qid):
        rows.extend([c.get("VarCharValue") for c in r["Data"]] for r in page["ResultSet"]["Rows"])
    scanned = q["Statistics"].get("DataScannedInBytes", 0)
    return rows, scanned


def print_table(rows):
    if not rows:
        return
    widths = [max(len(str(r[i] if i < len(r) else "")) for r in rows) for i in range(len(rows[0]))]
    for n, r in enumerate(rows):
        print("  ".join(str(v if v is not None else "").ljust(w) for v, w in zip(r, widths)))
        if n == 0:
            print("  ".join("-" * w for w in widths))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sql_file")
    ap.add_argument("--region", default="us-east-1")
    ap.add_argument("--project", default="tidemark")
    ap.add_argument("--var", action="append", default=[], metavar="NAME=VALUE")
    a = ap.parse_args()
    ctx = athena_context(a.region, a.project)
    ctx.update(v.split("=", 1) for v in a.var)
    client = boto3.client("athena", region_name=a.region)
    try:
        sqls = statements(a.sql_file, ctx)
    except ValueError as exc:
        sys.exit(f"STOP: {exc}")
    for sql in sqls:
        first_line = sql.splitlines()[0][:80]
        try:
            rows, scanned = run(client, sql, ctx["WORKGROUP"])
        except RuntimeError as exc:
            print(f"FAILED  {first_line}\n{exc}", file=sys.stderr)
            sys.exit(1)
        print(f"OK  {first_line}   ({scanned / 1e6:.2f} MB scanned)")
        print_table(rows)


if __name__ == "__main__":
    main()
