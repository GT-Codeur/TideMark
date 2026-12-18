"""TideMark micro-batch runner (Lambda, started by Step Functions).

Runs the statements of sql/microbatch/microbatch.sql in order with Athena:
staging_events -> Iceberg (erasures, inserts, late events, edits). The same SQL
file runs from a laptop with scripts/run_athena.py, so there is one source of truth.
Also publishes the event-to-queryable latency metric (R11).
"""
import json
import os
import pathlib
import time

import boto3

from tidemark_core.sqlfile import statements

ATHENA = boto3.client("athena")
CLOUDWATCH = boto3.client("cloudwatch")
HERE = pathlib.Path(__file__).resolve().parent
SQL_FILE = HERE / "sql" / "microbatch" / "microbatch.sql"
VARIABLES = {"DATABASE": os.environ.get("DATABASE", "tidemark"), "BUCKET": os.environ.get("BUCKET", "")}
WORKGROUP = os.environ.get("WORKGROUP", "tidemark-wg")


def run_query(sql, poll_seconds=1.0):
    qid = ATHENA.start_query_execution(QueryString=sql, WorkGroup=WORKGROUP)["QueryExecutionId"]
    while True:
        q = ATHENA.get_query_execution(QueryExecutionId=qid)["QueryExecution"]
        state = q["Status"]["State"]
        if state in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(poll_seconds)
    if state != "SUCCEEDED":
        raise RuntimeError(f"{state}: {q['Status'].get('StateChangeReason', '')} | {sql[:200]}")
    return qid, q.get("Statistics", {})


def first_value(qid):
    rows = ATHENA.get_query_results(QueryExecutionId=qid)["ResultSet"]["Rows"]
    return rows[1]["Data"][0].get("VarCharValue") if len(rows) > 1 else None


def handler(event, context):
    started = time.time()
    steps = []
    for number, sql in enumerate(statements(str(SQL_FILE), VARIABLES), start=1):
        qid, stats = run_query(sql)
        step = {"step": number, "statement": " ".join(sql.split()[:4]), "query_id": qid,
                "ms": stats.get("EngineExecutionTimeInMillis"), "bytes_scanned": stats.get("DataScannedInBytes")}
        steps.append(step)
        print(json.dumps(step))

    # Event-to-queryable latency: now (data committed) minus the arrival of the newest event in the table.
    qid, _ = run_query(f"SELECT to_unixtime(max(arrival_time)) FROM {VARIABLES['DATABASE']}.feedback_events")
    newest_arrival = first_value(qid)
    latency = round(time.time() - float(newest_arrival), 1) if newest_arrival else None
    if latency is not None:
        CLOUDWATCH.put_metric_data(Namespace="TideMark", MetricData=[{
            "MetricName": "EventToQueryableSeconds", "Value": latency, "Unit": "Seconds",
            "Dimensions": [{"Name": "Function", "Value": "microbatch"}]}])
    result = {"statements": len(steps), "seconds": round(time.time() - started, 1),
              "event_to_queryable_seconds": latency, "steps": steps}
    print(json.dumps({k: v for k, v in result.items() if k != "steps"}))
    return result
