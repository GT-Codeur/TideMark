"""Finish an erasure outside Iceberg: remove erased customers' records from the landing zones.

  python3 scripts/erase_landing.py            # dry run: shows what would be removed
  python3 scripts/erase_landing.py --apply    # rewrites the objects without those records

Iceberg rows are removed by the micro-batch (DELETE) and old snapshots by VACUUM; this
script handles raw/, errors/ and staging/, which keep the original or cleaned text.
The erase request records themselves (no text, only the pseudonymous key) are kept as
the audit trail. The bucket has no versioning, so a rewritten object keeps no old copy.
"""
import argparse
import json
import os
import sys

import boto3

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_athena import athena_context, run  # noqa: E402

PREFIXES = ("raw/", "errors/", "staging/")


def record_of(line):
    """The business record inside a landing-zone line (raw/errors wrap it in 'data')."""
    try:
        row = json.loads(line)
    except ValueError:
        return None
    if isinstance(row, dict) and isinstance(row.get("data"), str):
        try:
            inner = json.loads(row["data"])
        except ValueError:
            return None
        return inner if isinstance(inner, dict) else None
    return row if isinstance(row, dict) else None


def keep_line(line, erased):
    rec = record_of(line)
    if not rec or rec.get("customer_key") not in erased:
        return True
    return rec.get("event_type") == "erase"          # keep the request itself (audit, no text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--region", default="us-east-1")
    ap.add_argument("--project", default="tidemark")
    a = ap.parse_args()
    ctx = athena_context(a.region, a.project)
    rows, _ = run(boto3.client("athena", region_name=a.region),
                  f"SELECT customer_key FROM {ctx['DATABASE']}.erased_customers", ctx["WORKGROUP"])
    erased = {r[0] for r in rows[1:]}
    print(f"{len(erased)} erased customers")
    s3 = boto3.client("s3", region_name=a.region)
    total_removed = 0
    for prefix in PREFIXES:
        removed = objects = 0
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=ctx["BUCKET"], Prefix=prefix):
            for obj in page.get("Contents", []):
                body = s3.get_object(Bucket=ctx["BUCKET"], Key=obj["Key"])["Body"].read().decode("utf-8")
                lines = body.splitlines()
                kept = [l for l in lines if keep_line(l, erased)]
                if len(kept) == len(lines):
                    continue
                removed += len(lines) - len(kept)
                objects += 1
                if a.apply:
                    if kept:
                        s3.put_object(Bucket=ctx["BUCKET"], Key=obj["Key"], Body=("\n".join(kept) + "\n").encode("utf-8"))
                    else:
                        s3.delete_object(Bucket=ctx["BUCKET"], Key=obj["Key"])
        total_removed += removed
        print(f"  {prefix:9s} {removed:5d} records in {objects} objects {'removed' if a.apply else 'would be removed'}")
    if not a.apply:
        print("dry run: nothing changed. Add --apply to rewrite the objects.")


if __name__ == "__main__":
    main()
