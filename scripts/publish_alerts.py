"""R11: load a drift run into Iceberg (alerts, drift_metrics) and e-mail NEW alerts through SNS.

  python3 scripts/publish_alerts.py --out out/ --run-label dev [--no-sns]
Idempotent: rows of the same run label are replaced; an alert already in the table
(same run, kind, dimension, detected_at) is not e-mailed again.
"""
import argparse
import json
import os
import sys

import boto3

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_athena import athena_context, run  # noqa: E402


def q(s):
    return "'" + str(s).replace("'", "''") + "'"


def ts(s):
    return f"TIMESTAMP '{s.replace('T', ' ').replace('Z', '')}'"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--run-label", required=True, help="e.g. dev, hidden")
    ap.add_argument("--no-sns", action="store_true")
    ap.add_argument("--region", default="us-east-1")
    ap.add_argument("--project", default="tidemark")
    a = ap.parse_args()
    report = json.load(open(os.path.join(a.out, "drift_report.json"), encoding="utf-8"))
    metrics = json.load(open(os.path.join(a.out, "drift_metrics.json"), encoding="utf-8"))
    version = json.load(open(os.path.join(a.out, "results.json"), encoding="utf-8"))["events"]
    version = next(iter(version.values()))["model_version"] if version else "unknown"
    ctx = athena_context(a.region, a.project)
    athena = boto3.client("athena", region_name=a.region)
    db, wg, label = ctx["DATABASE"], ctx["WORKGROUP"], q(a.run_label)

    rows, _ = run(athena, f"SELECT kind, coalesce(dimension, ''), CAST(detected_at AS varchar) FROM {db}.alerts "
                          f"WHERE run_label = {label}", wg)
    already = {(r[0], r[1], r[2][:19]) for r in rows[1:]}
    run(athena, f"DELETE FROM {db}.alerts WHERE run_label = {label}", wg)
    if report["alerts"]:
        values = ", ".join(
            f"({label}, {q(al['kind'])}, {q(al.get('dimension', ''))}, {ts(al['detected_at'])}, {al['value']}, "
            f"{al['threshold']}, {q(json.dumps(al['evidence'], ensure_ascii=False))}, {q(version)}, "
            f"CAST(current_timestamp AS timestamp(6)))" for al in report["alerts"])
        run(athena, f"INSERT INTO {db}.alerts VALUES {values}", wg)
    run(athena, f"DELETE FROM {db}.drift_metrics WHERE run_label = {label}", wg)
    for i in range(0, len(metrics), 1000):
        chunk = metrics[i:i + 1000]
        values = ", ".join(f"({label}, {ts(m['window_end'])}, {q(m['kind'])}, {q(m['dimension'])}, {m['value']})"
                           for m in chunk)
        run(athena, f"INSERT INTO {db}.drift_metrics (run_label, window_end, kind, dimension, value) VALUES {values}", wg)
    print(f"{len(report['alerts'])} alerts and {len(metrics)} metric points stored for run '{a.run_label}'")

    new = [al for al in report["alerts"]
           if (al["kind"], al.get("dimension", ""), al["detected_at"].replace("T", " ")[:19]) not in already]
    if a.no_sns or not new:
        print(f"{len(new)} new alerts; SNS {'skipped' if a.no_sns else 'not needed'}")
        return
    account = boto3.client("sts").get_caller_identity()["Account"]
    topic = f"arn:aws:sns:{a.region}:{account}:{a.project}-alerts"
    sns = boto3.client("sns", region_name=a.region)
    for al in new:
        subject = f"[TideMark] {al['kind']} {al.get('dimension', '')}".strip()[:100]
        body = (f"Drift alert ({a.run_label} run)\n\nkind:        {al['kind']}\ndimension:   {al.get('dimension', '-')}\n"
                f"detected_at: {al['detected_at']} (event time)\nvalue:       {al['value']}\n"
                f"threshold:   {al['threshold']}\nevidence:    {json.dumps(al['evidence'], ensure_ascii=False)}\n"
                f"model:       {version}\n")
        sns.publish(TopicArn=topic, Subject=subject, Message=body)
    print(f"{len(new)} new alerts e-mailed through {topic}")


if __name__ == "__main__":
    main()
