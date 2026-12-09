# Project 2 (TideMark) starter kit: what you get and what you do not

One thing before the details. The scripts in this kit measure the build part of the project (60 marks). The oral is the other 40: a recorded demo of at most 6 minutes (10, team), individual questions (20 each) and a live change (10, team). Nothing here can tell you whether you will do well there. The way to prepare is to know why your pipeline does what it does, because every member is asked about every part.

## You get

- `replay.py`: puts a stream file into a Kinesis data stream at a speed you choose (also into a local folder, or just counts).
- `score_stream.py`: sentiment, topics, signals, personal data and erasures, on the dev labels. The hidden stream is scored with the same code.
- `score_drift.py`: scores the alerts in your drift report against the planted drift events. The same code scores the hidden stream.
- `llm_client.py`: one interface for Bedrock (personal account), Ollama (local) and a mock for plumbing tests.
- `textmetrics.py`: the metric code the two scorers share. Read it if you want to know exactly what a number means.
- `examples/`: five tiny files that show every format, and that the scripts run on as they are.
- Your data pack (the folder named for your group, that is, `group_B`, in the same download as this kit): `stream/`, `labels/`, `dev_checks.json`, `TEAM_CARD.md`.

## You do not get

The consumer, the tables, the models, the detectors, the CloudFormation template or the tests for them. Building those is the project.

## Try the scripts first

    python3 score_stream.py --key examples/dev_labels_example.json --results examples/results_example.json
    python3 score_drift.py  --events examples/drift_events_example.json --report examples/drift_report_example.json
    python3 replay.py --file examples/events_example.jsonl --dry-run

Python 3.9 or newer, standard library only. The replay needs `boto3` when it talks to a real stream (it is already there in CloudShell and in Lambda).

## Replay

    python3 replay.py --file stream/events_dev.jsonl --stream tidemark-events --region us-east-1 --speed 200
    python3 replay.py --file stream/events_dev.jsonl --local-dir ./local_queue          # no AWS at all
    python3 replay.py --file stream/hidden_stream.jsonl --stream tidemark-events --poison 3 --seed 7

Each line of the file is sent unchanged as one record. The partition key is `customer_key`, so the events of one customer stay in order (`--partition-key event_id` spreads them evenly instead). Batches are at most 500 records; records that fail are retried a few times with a short back-off and counted. `--poison N` slips N malformed records in at random places; use it to show that your consumer sends a bad record to the error area and carries on with the rest of the batch.

The replay does not create or delete the stream. Your template creates it and your teardown deletes it. **A Kinesis stream is billed every hour it exists, so delete it when you stop for the day.**

The pack files are already in ingestion order. If you shuffle or edit a file, `--sort-by-ingest` puts it back in order by `ingest_time`.

## The two files your `analyze_stream.py` writes

    python3 analyze_stream.py --events stream/events_dev.jsonl --dev-labels labels/dev_labels.json --out out/
    python3 analyze_stream.py --events stream/events_dev.jsonl --dev-labels labels/dev_labels.json --apply stream/hidden_stream.jsonl --out out_hidden/

The second form fits everything on the dev period and the dev labels, then scores the new file. Never fit anything on the hidden file. When you submit the hidden run, name its two outputs `hidden_results.json` and `hidden_drift_report.json`; the formats are the ones below.

`results.json` is a dict with an `events` dict keyed by `event_id` (a flat dict keyed by event id is accepted too):

    {"events": {"e000123": {"text_clean": "...personal data removed...", "sentiment": "negative",
                            "topic": 2, "signals": ["outage_report"], "language": "en"}},
     "quality": {"received": 9140, "valid": 9011, "rejected": 129, "duplicates": 271, "late": 83, "edited": 40, "erased": 12}}

`sentiment` is negative, neutral or positive. `signals` may hold churn_risk, outage_report, billing_dispute and escalation. `topic` is a number; the numbers only have to be consistent, what they mean is yours to name. `quality` is optional for the scorer; it is what you compare with `dev_checks.json`.

An event removed by an erasure request must not appear in `results.json` at all. The scorer looks for the erased events in your file, and any that are still there count against you.

`drift_report.json`:

    {"alerts": [{"kind": "topic_shift", "dimension": "region:north", "detected_at": "2026-03-14T09:00:00Z",
                 "value": 0.31, "threshold": 0.2, "evidence": {"top_terms": ["price", "increase"]}}]}

`kind` is one of volume, topic_shift, sentiment_shift, new_vocabulary, schema, quality. `dimension` is optional. `detected_at` is the event time at which your detector fired, not the clock time of your run.

The late labels (`labels/late_labels.jsonl`) are one JSON object per line, `{"event_id": "e000123", "labelled_at": "2026-03-20T10:00:00Z", "sentiment": "negative", "signals": ["outage_report"]}`; a label is only known from `labelled_at` on, which is what makes concept drift hard to see in real time.

The dev labels (`labels/dev_labels.json`) look like `{"e000123": {"sentiment": "negative", "signals": ["outage_report"], "source": "chat"}}`. The drift events (`labels/dev_drift_events.json`) look like `{"id": "d1", "kind": "topic_shift", "dimension": "plan:fibre100", "start": "...", "end": "...", "description": "..."}`.

## How the scores are worked out

Open each script for the full text; this is the short version.

`score_stream.py` scores only the parts that are in both the key and your file. Sentiment is macro-F1 over the three classes, with per-class results and a breakdown by source. Topics are compared with normalised mutual information (NMI), so the topic numbers do not matter, only the grouping. Signals get precision, recall and F1 each. The composite the marking bands use is the mean of sentiment macro-F1, topic NMI and the mean F1 of churn_risk and escalation. Personal data counts events whose `text_clean` still contains an e-mail address, a telephone number or a string the key lists.

`score_drift.py` follows six rules:

1. Alerts are sorted by `detected_at`. Alerts of the same kind within 6 hours of the first alert of that kind in a run count as one.
2. An alert matches a planted event when the kind is equal, the dimension is equal if both name one, and `start <= detected_at <= max(end, start + 48 h)`. An alert matches at most one event, the earliest that fits.
3. An event is found if at least one alert matches it. Its credit is 1 minus the delay divided by 48 hours, never below 0. A missed event gets 0.
4. Delay-weighted recall is the mean credit over all planted events.
5. Precision is matching alerts divided by all alerts after rule 1. No alerts at all gives precision 0.
6. `drift_score` is the mean of delay-weighted recall and precision.

Alerts that match nothing are listed as false alarms so that you can see why each one fired. An alert every hour does not help you: after rule 1 it becomes an alert every six hours, nearly all of them false.

When the instructor marks, the same scripts run with `--strict` on the hidden file: a part that is missing from your file then counts as 0 instead of being skipped. An event that is missing from `results.json` counts as a wrong answer, so write one entry for every event of the hidden file, and all of `results.json` and `drift_report.json`, even if one part is weak.

## Honest limits of the scores

- The dev labels are 800 events. A score on events you also trained on is optimistic. Hold some back, or cross-validate, and say in your report which you did.
- Two planted drift events in the dev period is very few to tune on. Do not fit a threshold to hit exactly those two; explain why the threshold makes sense and what it costs in false alarms.
- A good number here is not the aim by itself. The report and the oral ask why your system gets it, and where it fails.

## LLM providers

    from llm_client import get_client
    client = get_client("ollama", model="llama3.2:3b")                                       # local, laptop with 8 GB RAM or more
    client = get_client("bedrock", model_id="<a model you have access to>", region="us-east-1")   # personal account only
    client = get_client("mock", replies=["negative"])                                        # plumbing tests
    client.chat(system_prompt, user_prompt)

Bedrock is not available in the AWS Academy Learner Lab. If you use it, say so in your report and keep every Learner Lab component working without it. Nothing required in this project depends on a language model.

## If a script and the brief disagree

Tell the instructor straight away, with the line that disagrees. The brief and the scripts were written together, but the scripts were checked only on small examples, not yet on every team's data, so a mismatch is possible and is the instructor's to resolve, not yours to work around.
