"""Day 2 checkpoint: count what the consumer wrote and compare with what was sent.

  python3 scripts/check_ingestion.py --expect-received 8991 --expect-rejected 94
"""
import argparse
import collections
import json

import boto3


def read_rows(s3, bucket, prefix):
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix + "/")
    for page in pages:
        for obj in page.get("Contents", []):
            body = s3.get_object(Bucket=bucket, Key=obj["Key"])["Body"].read().decode("utf-8")
            for line in body.splitlines():
                if line.strip():
                    yield json.loads(line)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--region", default="us-east-1")
    ap.add_argument("--project", default="tidemark")
    ap.add_argument("--expect-received", type=int)
    ap.add_argument("--expect-rejected", type=int)
    a = ap.parse_args()

    account = boto3.client("sts").get_caller_identity()["Account"]
    bucket = f"{a.project}-data-{account}-{a.region}"
    s3 = boto3.client("s3", region_name=a.region)
    sqs = boto3.client("sqs", region_name=a.region)

    raw_rows = list(read_rows(s3, bucket, "raw"))
    raw_distinct = {(r["kinesis_shard"], r["kinesis_seq"]) for r in raw_rows}
    errors = {(r["kinesis_shard"], r["kinesis_seq"]): r["reason"] for r in read_rows(s3, bucket, "errors")}
    staging = {(r["kinesis_shard"], r["kinesis_seq"]) for r in read_rows(s3, bucket, "staging")}
    queue_url = sqs.get_queue_url(QueueName=f"{a.project}-dlq")["QueueUrl"]
    dlq = sqs.get_queue_attributes(QueueUrl=queue_url, AttributeNames=["ApproximateNumberOfMessages"])

    print(f"raw lines written        : {len(raw_rows)}")
    print(f"raw distinct deliveries  : {len(raw_distinct)}   <- this is 'received'")
    print(f"errors (rejected)        : {len(errors)}")
    for reason, n in collections.Counter(errors.values()).most_common():
        print(f"    {reason:30s} {n}")
    print(f"staging (valid)          : {len(staging)}")
    print(f"dead-letter queue (approx): {dlq['Attributes']['ApproximateNumberOfMessages']}")

    ok = len(raw_distinct) == len(errors) + len(staging)
    print(f"raw = errors + staging   : {'OK' if ok else 'MISMATCH'}")
    if a.expect_received is not None:
        print(f"received = {a.expect_received:<13}: {'OK' if len(raw_distinct) == a.expect_received else 'MISMATCH'}")
    if a.expect_rejected is not None:
        print(f"rejected = {a.expect_rejected:<13}: {'OK' if len(errors) == a.expect_rejected else 'MISMATCH'}")


if __name__ == "__main__":
    main()
