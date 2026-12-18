"""Load the top terms of every topic (tidemark_core/models/topics_v1.json) into the Iceberg table topic_terms.

  python3 scripts/load_topic_terms.py [--terms 15]
Idempotent: the rows of this model version are deleted, then inserted again.
"""
import argparse
import json
import os
import sys

import boto3

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_athena import athena_context, run  # noqa: E402

MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tidemark_core", "models", "topics_v1.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--terms", type=int, default=15)
    ap.add_argument("--region", default="us-east-1")
    ap.add_argument("--project", default="tidemark")
    a = ap.parse_args()
    model = json.load(open(MODEL, encoding="utf-8"))
    rows = []
    for k, comp in enumerate(model["topics"]):
        top = sorted(comp.items(), key=lambda kv: kv[1], reverse=True)[:a.terms]
        for rank, (term, weight) in enumerate(top, start=1):
            rows.append("('{}', {}, '{}', {}, '{}', {})".format(model["version"], k, model["names"][k], rank,
                                                              term.replace("'", "''"), round(weight, 6)))
    ctx = athena_context(a.region, a.project)
    client = boto3.client("athena", region_name=a.region)
    db = ctx["DATABASE"]
    run(client, f"DELETE FROM {db}.topic_terms WHERE model_version = '{model['version']}'", ctx["WORKGROUP"])
    run(client, f"INSERT INTO {db}.topic_terms VALUES " + ", ".join(rows), ctx["WORKGROUP"])
    print(f"loaded {len(rows)} rows ({len(model['topics'])} topics x {a.terms} terms) into {db}.topic_terms")


if __name__ == "__main__":
    main()
