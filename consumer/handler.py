"""TideMark Kinesis consumer.

For each batch: 1) write every record unchanged to raw/  2) validate each record
3) rejected -> errors/ + dead-letter queue  4) valid -> cleaned (text_clean without
personal data, language, lateness) -> staging/  5) metrics.
Returns a partial batch response so that only records that hit an unexpected
error are retried.
"""
import base64
import json
import os
import time

import boto3

from tidemark_core.process import process_event
from tidemark_core.validate import validate

S3 = boto3.client("s3")
SQS = boto3.client("sqs")
BUCKET = os.environ["BUCKET"]
DLQ_URL = os.environ["DLQ_URL"]


def _to_jsonl(rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode("utf-8")


def _write(prefix, date, shard, first_seq, last_seq, rows):
    """One object per batch. The key depends only on the batch, so a retry of the
    same batch overwrites the same object instead of creating a duplicate."""
    if not rows:
        return
    key = f"{prefix}/arrival_date={date}/shard={shard}/{first_seq}-{last_seq}.jsonl"
    S3.put_object(Bucket=BUCKET, Key=key, Body=_to_jsonl(rows))


def _send_to_dlq(rejected):
    for start in range(0, len(rejected), 10):            # SQS takes at most 10 per call
        chunk = rejected[start:start + 10]
        entries = [{"Id": str(i), "MessageBody": json.dumps(r, ensure_ascii=False)[:250_000]}
                   for i, r in enumerate(chunk)]
        SQS.send_message_batch(QueueUrl=DLQ_URL, Entries=entries)


def _emit_metrics(received, valid, rejected):
    """CloudWatch Embedded Metric Format: a JSON log line becomes custom metrics."""
    print(json.dumps({
        "_aws": {"Timestamp": int(time.time() * 1000),
                 "CloudWatchMetrics": [{"Namespace": "TideMark", "Dimensions": [["Function"]],
                                        "Metrics": [{"Name": n, "Unit": "Count"}
                                                    for n in ("Received", "Valid", "Rejected")]}]},
        "Function": "consumer", "Received": received, "Valid": valid, "Rejected": rejected}))


def handler(event, context):
    records = event.get("Records", [])
    if not records:
        return {"batchItemFailures": []}

    now = time.gmtime()
    arrival = time.strftime("%Y-%m-%dT%H:%M:%SZ", now)
    date = time.strftime("%Y-%m-%d", now)
    shard = records[0]["eventID"].split(":")[0]
    first_seq = records[0]["kinesis"]["sequenceNumber"]
    last_seq = records[-1]["kinesis"]["sequenceNumber"]

    decoded = []
    for r in records:
        data = base64.b64decode(r["kinesis"]["data"]).decode("utf-8", errors="replace")
        decoded.append((r["kinesis"]["sequenceNumber"], data))

    # 1) RAW FIRST. If this write fails, the exception fails the whole batch and
    #    Lambda retries it: nothing is processed before it is safely stored.
    _write("raw", date, shard, first_seq, last_seq,
           [{"kinesis_seq": s, "kinesis_shard": shard, "arrival_time": arrival, "data": d}
            for s, d in decoded])

    valid, rejected, failures = [], [], []
    for seq, data in decoded:
        try:
            ok, result = validate(data)
            if ok:
                valid.append({**process_event(result), "kinesis_seq": seq, "kinesis_shard": shard,
                              "arrival_time": arrival})
            else:
                rejected.append({"kinesis_seq": seq, "kinesis_shard": shard, "arrival_time": arrival,
                                 "reason": result, "data": data})
        except Exception as exc:  # unexpected bug or transient problem: retry this record
            print(json.dumps({"level": "ERROR", "kinesis_seq": seq, "error": repr(exc)}))
            failures.append({"itemIdentifier": seq})

    # 2) a rejected record is HANDLED (kept with its reason), never retried
    _write("errors", date, shard, first_seq, last_seq, rejected)
    if rejected:
        _send_to_dlq(rejected)

    # 3) cleaned records wait in staging for the Iceberg micro-batch (Day 4)
    _write("staging", date, shard, first_seq, last_seq, valid)

    _emit_metrics(len(records), len(valid), len(rejected))
    return {"batchItemFailures": failures}
