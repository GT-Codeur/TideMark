"""Replay a stream file into Kinesis Data Streams (or into a local folder, or just count it).

  python3 replay.py --file stream/events_dev.jsonl --stream tidemark-events --region us-east-1 --speed 200
  python3 replay.py --file stream/events_dev.jsonl --dry-run
  python3 replay.py --file stream/events_dev.jsonl --local-dir ./local_queue --batch 100
  python3 replay.py --file stream/hidden_stream.jsonl --stream tidemark-events --poison 3 --seed 7

What it does
  - reads the file in order (the pack files are already in ingestion order; --sort-by-ingest re-sorts by ingest_time)
  - sends each line, unchanged, as one record. Partition key = customer_key (events of one customer keep their order),
    or event_id with --partition-key event_id
  - sends in batches (PutRecords, at most 500 records), retries the records that fail with a short back-off, and reports
    sent / retried / failed / records per second
  - --speed N paces the replay at about N records per second (0 = as fast as possible)
  - --poison N inserts N malformed records at random places so that you can show your consumer rejecting a bad record
    without losing the rest of its batch (poison records are counted separately)

What it does not do: create or delete the stream, or consume anything. Your CloudFormation template creates the stream and
your teardown deletes it. A stream left running is billed every hour.
Credentials come from the usual AWS places (in the Learner Lab: the lab credentials in your environment or CloudShell).
"""
import argparse
import json
import os
import random
import sys
import time

MAX_BATCH = 500
MAX_BATCH_BYTES = 4 * 1024 * 1024        # stay under the 5 MB PutRecords limit
POISON_TEMPLATES = (
    '{"event_id": "poison-%d", "event_type": "create", "text": ',                      # truncated JSON
    '{"event_id": "poison-%d", "event_type": "create", "source": "app_review", "event_time": "not-a-date", "text": "x"}',
    'not json at all %d',
)


def read_lines(path, sort_by_ingest=False, skip=0, limit=None):
    with open(path, encoding="utf-8") as fh:
        lines = [ln.rstrip("\n") for ln in fh if ln.strip()]
    if sort_by_ingest:
        def key(ln):
            try:
                return json.loads(ln).get("ingest_time", "")
            except ValueError:
                return ""
        lines.sort(key=key)
    lines = lines[skip:]
    return lines[:limit] if limit else lines


def insert_poison(lines, n, seed):
    rng = random.Random(seed)
    out = list(lines)
    poison_positions = set()
    for k in range(n):
        pos = rng.randrange(0, len(out) + 1)
        out.insert(pos, ("POISON", POISON_TEMPLATES[k % len(POISON_TEMPLATES)] % (k + 1)))
        poison_positions.add(k)
    return out


def partition_key(line, mode):
    try:
        d = json.loads(line)
        return str(d.get(mode) or d.get("event_id") or "unknown")
    except (ValueError, AttributeError):
        return "poison"


def batches(items, size):
    cur, nbytes = [], 0
    for it in items:
        line = it[1] if isinstance(it, tuple) else it
        b = len(line.encode("utf-8"))
        if cur and (len(cur) >= size or nbytes + b > MAX_BATCH_BYTES):
            yield cur
            cur, nbytes = [], 0
        cur.append(it)
        nbytes += b
    if cur:
        yield cur


def send_batch(client, stream, batch, pkey_mode, sleep=time.sleep, max_retries=5):
    """PutRecords with retry of the failed records only. Returns (sent, retried, failed)."""
    records = [{"Data": (it[1] if isinstance(it, tuple) else it).encode("utf-8"),
                "PartitionKey": partition_key(it[1] if isinstance(it, tuple) else it, pkey_mode)} for it in batch]
    sent = retried = 0
    attempt = 0
    while records:
        resp = client.put_records(StreamName=stream, Records=records)
        failed_idx = [i for i, r in enumerate(resp["Records"]) if "ErrorCode" in r]
        sent += len(records) - len(failed_idx)
        if not failed_idx:
            return sent, retried, 0
        attempt += 1
        if attempt > max_retries:
            return sent, retried, len(failed_idx)
        retried += len(failed_idx)
        records = [records[i] for i in failed_idx]
        sleep(min(5.0, 0.2 * 2 ** attempt))
    return sent, retried, 0


def run(args, client=None, sleep=time.sleep, clock=time.monotonic):
    lines = read_lines(args.file, args.sort_by_ingest, args.skip, args.limit)
    items = insert_poison(lines, args.poison, args.seed) if args.poison else lines
    n_poison = sum(1 for it in items if isinstance(it, tuple))
    total = len(items)
    if args.dry_run:
        print("dry run: %d records (%d of them poison). First records:" % (total, n_poison))
        for it in items[:5]:
            print("  ", (it[1] if isinstance(it, tuple) else it)[:140])
        return {"records": total, "poison": n_poison, "sent": 0, "retried": 0, "failed": 0}
    if args.local_dir:
        os.makedirs(args.local_dir, exist_ok=True)
    elif client is None:
        import boto3
        client = boto3.client("kinesis", region_name=args.region or os.environ.get("AWS_REGION", "us-east-1"))
    sent = retried = failed = 0
    t0 = clock()
    for bi, batch in enumerate(batches(items, min(args.batch, MAX_BATCH)), 1):
        if args.local_dir:
            with open(os.path.join(args.local_dir, "batch_%06d.jsonl" % bi), "w", encoding="utf-8") as fh:
                for it in batch:
                    fh.write((it[1] if isinstance(it, tuple) else it) + "\n")
            s, r, f = len(batch), 0, 0
        else:
            s, r, f = send_batch(client, args.stream, batch, args.partition_key, sleep)
        sent += s; retried += r; failed += f
        if args.speed > 0:
            due = (sent + failed) / args.speed
            wait = due - (clock() - t0)
            if wait > 0:
                sleep(wait)
        if bi % 20 == 0:
            print("  %d / %d records" % (sent + failed, total), file=sys.stderr)
    elapsed = max(clock() - t0, 1e-9)
    result = {"records": total, "poison": n_poison, "sent": sent, "retried": retried, "failed": failed,
              "seconds": round(elapsed, 2), "records_per_second": round(sent / elapsed, 1)}
    print(json.dumps(result))
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", required=True)
    ap.add_argument("--stream", help="Kinesis stream name (not needed with --dry-run or --local-dir)")
    ap.add_argument("--region")
    ap.add_argument("--speed", type=float, default=50, help="records per second, 0 = as fast as possible")
    ap.add_argument("--batch", type=int, default=100, help="records per PutRecords call (max 500)")
    ap.add_argument("--partition-key", default="customer_key", choices=["customer_key", "event_id"])
    ap.add_argument("--sort-by-ingest", action="store_true")
    ap.add_argument("--skip", type=int, default=0)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--poison", type=int, default=0, help="insert N malformed records")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--local-dir")
    args = ap.parse_args(argv)
    if not (args.dry_run or args.local_dir or args.stream):
        ap.error("give --stream, or --dry-run, or --local-dir")
    run(args)


if __name__ == "__main__":
    main()
