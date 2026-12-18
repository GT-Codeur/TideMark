# TideMark

**A streaming customer-feedback pipeline on AWS: ingestion, a lakehouse, NLP scoring and drift detection.**

TideMark takes in customer feedback from a fictional broadband provider. The feedback comes from app reviews, chats, tickets, social posts and surveys, in English and French. TideMark validates and cleans each event, removes personal data, keeps an auditable Apache Iceberg lakehouse up to date, scores each event for sentiment, topic and business signals, and raises alerts when the stream drifts.

Built for CCGC 5506, Project 2 (Group B, bilingual variant).

---

## Contents

- [Architecture](#architecture)
- [Repository layout](#repository-layout)
- [Prerequisites](#prerequisites)
- [Local setup](#local-setup)
- [Running locally (no AWS)](#running-locally-no-aws)
- [Deploying to AWS](#deploying-to-aws)
- [Operating the pipeline](#operating-the-pipeline)
- [Configuration](#configuration)
- [Results on the dev period](#results-on-the-dev-period)
- [Teardown and cost control](#teardown-and-cost-control)
- [Troubleshooting](#troubleshooting)

---

## Architecture

![TideMark architecture](docs/images/architecture.jpg)

The pipeline has four parts:

1. **Ingestion and stream processing.** `starter_kit/replay.py` sends records to the Kinesis stream `tidemark-events`. A Lambda consumer reads batches of 100, retries a failed batch up to 3 times and splits it to isolate the bad record. It validates each record, cleans the text, removes personal data, detects the language and scores the event.
2. **Data lake (Amazon S3).** Every record is kept unchanged in `raw/`. Rejected records go to `errors/` with the reason they failed. Cleaned, scored events go to `staging/`. The Apache Iceberg tables live in `lake/`.
3. **Query, catalog and batch operations.** The Glue database `tidemark` holds the 3 landing tables and the 7 Iceberg tables, which you query in the Athena workgroup `tidemark-wg`. A Step Functions micro-batch moves `staging/` into Iceberg (erasures, merges, edits, scores). A maintenance workflow runs `OPTIMIZE` and `VACUUM`. EventBridge can run both on a schedule, which is off by default.
4. **Reliability, alerting and observability.** Invalid records and records that fail every retry go to the SQS dead-letter queue `tidemark-dlq`. CloudWatch alarms watch iterator age and dead-letter queue depth, and a dashboard shows lag, throughput and latency. Drift alerts are sent by e-mail through the SNS topic.

Main design points:

- **One shared core.** All business logic (validation, cleaning, PII redaction, language detection, sentiment, topics, signals) lives in [tidemark_core/](tidemark_core/). It is pure Python with no boto3 or scikit-learn, so the Lambda and [analyze_stream.py](analyze_stream.py) produce identical numbers ([DECISIONS.md](DECISIONS.md), D-001).
- **Idempotent ingestion.** S3 object keys depend only on the Kinesis batch, so a retried batch overwrites its own object and creates no duplicate. Re-running the micro-batch leaves the tables unchanged.
- **One SQL source of truth.** The micro-batch Lambda runs [sql/microbatch/microbatch.sql](sql/microbatch/microbatch.sql). You can run the same file from a laptop with [scripts/run_athena.py](scripts/run_athena.py).
- **Erasure and audit.** Iceberg `DELETE` removes an erased customer's rows. `VACUUM` expires the old snapshots. [scripts/erase_landing.py](scripts/erase_landing.py) removes the customer from the raw, error and staging zones. Edits stay reachable through Iceberg time travel until their snapshots expire.
- **Observability.** CloudWatch alarms watch consumer iterator age and dead-letter queue depth. A CloudWatch dashboard shows the pipeline, and alerts are sent through SNS.

## Repository layout

| Path | Purpose |
|---|---|
| [consumer/](consumer/) | Lambda handlers: Kinesis consumer (`handler.py`) and micro-batch runner (`microbatch.py`) |
| [tidemark_core/](tidemark_core/) | Shared pure-Python package: validation, cleaning, PII, language, sentiment, topics, signals, scoring; exported models in `models/` |
| [nlp/](nlp/) | Offline model training and evaluation (scikit-learn): sentiment, topics, signals, text-processing study |
| [drift/](drift/) | Drift detectors, threshold calibration, concept-drift monitor, plots |
| [analyze_stream.py](analyze_stream.py) | End-to-end batch analysis that writes `results.json` and `drift_report.json` |
| [infra/](infra/) | CloudFormation template and parameter files (Learner Lab and personal account) |
| [scripts/](scripts/) | Package, deploy, bootstrap, workflow, checks, erasure, alert publishing, teardown |
| [sql/](sql/) | Athena DDL, micro-batch, maintenance, analytical queries, Iceberg proofs, demo helpers |
| [data/](data/) | Dev stream, labels, planted drift events and reference counts (see [data/TEAM_CARD.md](data/TEAM_CARD.md)) |
| [starter_kit/](starter_kit/) | Provided replay tool, scorers and LLM client (see [starter_kit/README_STARTER.md](starter_kit/README_STARTER.md)) |
| [eval/](eval/) | Evaluation outputs and figures |
| [tests/](tests/) | pytest suite |

## Prerequisites

| Tool | Version | Notes |
|---|---|---|
| Python | 3.9+ (3.12 recommended, matching the Lambda runtime) | |
| AWS CLI | v2 | Configured with credentials for the target account |
| `zip`, `sha256sum` | any | Used by `scripts/package.sh` |
| AWS account | AWS Academy Learner Lab **or** a personal account | IAM rights for CloudFormation, Kinesis, Lambda, S3, SQS, SNS, Glue, Athena, Step Functions, EventBridge, CloudWatch |

All commands below run from the repository root. AWS commands use `AWS_REGION` (default `us-east-1`) and `STACK_NAME` (default `tidemark`).

## Local setup

Create a virtual environment and install the dependencies. These include scikit-learn and matplotlib for offline training, and boto3 for the AWS scripts.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Run the test suite. It covers validation, cleaning, personal-data removal, language detection, the NLP and drift code, the consumer handler and the micro-batch runner, and it needs no AWS access.

```bash
pytest
```

Check the CloudFormation template for syntax errors and invalid resource properties before you deploy.

```bash
cfn-lint infra/template.yaml
```

## Running locally (no AWS)

You can run the whole analysis on a laptop, without AWS.

### Analyse the dev stream

This command fits the models on the dev stream and the dev labels, scores every event, and runs the drift detectors. It writes `out/results.json` (one entry per event, plus a data-quality summary) and `out/drift_report.json`. The late labels feed the concept-drift monitor, which checks whether the model stays accurate as new labels arrive.

```bash
python3 analyze_stream.py \
  --events data/stream/events_dev.jsonl \
  --dev-labels data/labels/dev_labels.json \
  --late-labels data/labels/late_labels.jsonl \
  --out out/
```

### Score a new stream

This command fits everything on the dev period, as above, then applies the frozen models and thresholds to a new stream file. Nothing is ever fitted on the `--apply` file. The outputs go to `out_hidden/`.

```bash
python3 analyze_stream.py \
  --events data/stream/events_dev.jsonl \
  --dev-labels data/labels/dev_labels.json \
  --apply data/stream/hidden_stream.jsonl \
  --out out_hidden/
```

### Measure the outputs

The provided scorers compare the outputs with the labels. `score_stream.py` reports sentiment macro-F1, topic NMI (normalised mutual information), signal precision and recall, and any personal data left in the text. `score_drift.py` matches the alerts against the planted drift events and reports recall, adjusted for detection delay, and precision.

```bash
python3 starter_kit/score_stream.py --key data/labels/dev_labels.json --results out/results.json
python3 starter_kit/score_drift.py  --events data/labels/dev_drift_events.json --report out/drift_report.json
```

### Retrain the models and rebuild the evaluation

The scripts below regenerate the models in `tidemark_core/models/`, the thresholds in `drift/thresholds.json`, and the reports and figures in `eval/`. Run them in this order.

Compare the five text-processing settings on sentiment and topic quality. This study decides how the text is tokenised for the models that follow.

```bash
python3 nlp/r6_study.py --data data
```

Train the sentiment model. The script tunes a TF-IDF and logistic-regression model by cross-validation and compares it with a word-list baseline on the frozen hold-out set. It then refits the model on all 800 labels and exports it as `sentiment_v1.json`.

```bash
python3 nlp/sentiment.py --data data
```

Build the topic model in two steps. The first command compares topic counts from 4 to 14 on coherence, stability and reconstruction error. The second fits NMF (non-negative matrix factorisation) with the chosen count, prints the top terms of each topic and exports `topics_v1.json`.

```bash
python3 nlp/topics.py --data data --choose-k
python3 nlp/topics.py --data data --k 10 --export
```

Evaluate the signal rules (churn risk, outage, billing dispute, escalation) on the hold-out set. For comparison, the script also trains one logistic-regression classifier per signal.

```bash
python3 nlp/signals_eval.py --data data
```

Calibrate the drift thresholds. The script uses only the quiet dev hours, those with no planted drift event, and writes `drift/thresholds.json`.

```bash
python3 drift/calibrate.py --data data
```

Plot each drift statistic against its threshold, with the planted events marked. Then produce the report figures for the NLP studies. Both commands write PNG files to `eval/figures/`.

```bash
python3 drift/plot.py --out out/ --events data/labels/dev_drift_events.json
python3 nlp/figures.py
```

## Deploying to AWS

### 1. Configure credentials

- **Learner Lab:** start a lab session, copy the temporary credentials into `~/.aws/credentials`, and export `AWS_PROFILE` if you use a named profile. Lab credentials expire when the session ends.
- **Personal account:** use any profile with the permissions listed above.

Check with:

```bash
aws sts get-caller-identity
```

### 2. Choose a parameter file

| File | Use for | Notes |
|---|---|---|
| [infra/params-learner-lab.json](infra/params-learner-lab.json) | AWS Academy Learner Lab | Reuses the existing `LabRole` (`ExistingRoleArn`); the account id is filled in at deploy time |
| [infra/params-personal.json](infra/params-personal.json) | Personal account | Leaves `ExistingRoleArn` empty so the stack creates its own IAM roles |

Set `AlertEmail` to the address that should receive alerts. To subscribe no one, leave it empty.

### 3. Package the Lambda code

```bash
scripts/package.sh
```

This builds `build/consumer.zip` (the handlers, `tidemark_core` and the micro-batch SQL). It uploads the zip to `s3://tidemark-artifacts-<account>-<region>/consumer/consumer-<hash>.zip` and writes the location to `build/artifact.env`. The content-hashed key makes sure CloudFormation updates the functions whenever the code changes.

### 4. Deploy the stack

Pass the parameter file you chose in step 2. The example below uses the Learner Lab file; with a personal account, use `infra/params-personal.json` instead.

```bash
scripts/deploy.sh infra/params-learner-lab.json
```

The script creates the stack, or updates it if it already exists, and prints the stack outputs: stream name, data bucket, dead-letter queue URL, function name, SNS topic, Glue database, Athena workgroup, state machine ARNs and dashboard name. If you set an alert e-mail, confirm the SNS subscription from your inbox.

### 5. Create the tables

```bash
scripts/bootstrap_tables.sh
```

This creates the landing tables (`raw_events`, `error_events`, `staging_events`) and the Iceberg tables in the Glue database. Run it once after each fresh deploy.

## Operating the pipeline

The steps below run the dev stream through the deployed pipeline from end to end.

### 1. Replay the stream into Kinesis

The replay tool sends each line of the file to the stream as one record, in batches of up to 500, with `customer_key` as the partition key. `--speed` controls how fast it sends. To show that the consumer sends bad records to the error area and carries on with the rest of the batch, add `--poison 3 --seed 7`, which inserts three malformed records at random places.

```bash
python3 starter_kit/replay.py --file data/stream/events_dev.jsonl \
  --stream tidemark-events --region us-east-1 --speed 200
```

### 2. Check ingestion

This script counts the records the consumer wrote to `raw/`, `errors/` and `staging/` and compares them with what was sent. For the dev stream, expect 8,991 records received and 94 rejected.

```bash
python3 scripts/check_ingestion.py --expect-received 8991 --expect-rejected 94
```

### 3. Register the new landing partitions

The consumer writes to new `arrival_date` and `shard` folders. Athena cannot see them until you register them as partitions of the landing tables. Run this after every replay.

```bash
python3 scripts/run_athena.py sql/ddl/02_repair_partitions.sql
```

### 4. Run the micro-batch

This starts the micro-batch Step Functions workflow and waits for it to finish. The workflow moves the events from `staging/` into the Iceberg tables: it applies erasures, inserts new events, sends late events to `late_events`, applies edits and writes the scores.

```bash
scripts/run_workflow.sh microbatch
```

### 5. Verify the lakehouse

`check_quality.py` runs the quality report and the daily counts in Athena and compares them with `data/dev_checks.json`. `check_iceberg.py` checks that the main table and `late_events` hold the expected rows, with one row per event and no erased customer. It also prints a checksum. To show that the pipeline is idempotent, run it once, replay the stream and run the micro-batch again, then run it a second time: the checksum should not change.

```bash
python3 scripts/check_quality.py --dev-checks data/dev_checks.json
python3 scripts/check_iceberg.py --dev-checks data/dev_checks.json
```

### 6. Finish erasure in the landing zones

The micro-batch removes erased customers from Iceberg. Their records still sit in `raw/`, `errors/` and `staging/`. Run the script without arguments first: this is a dry run that lists what would be removed. Then run it with `--apply` to rewrite those objects without the erased customers' records. The erase requests themselves, which hold no text, stay as an audit trail.

```bash
python3 scripts/erase_landing.py
python3 scripts/erase_landing.py --apply
```

### 7. Analyse and publish

Run the analysis to produce the results and the drift report, as in [Running locally](#running-locally-no-aws).

```bash
python3 analyze_stream.py --events data/stream/events_dev.jsonl \
  --dev-labels data/labels/dev_labels.json --out out/
```

Load the top terms of each topic into the `topic_terms` Iceberg table so that you can query topics by name in Athena.

```bash
python3 scripts/load_topic_terms.py
```

Load the drift run into the `alerts` and `drift_metrics` tables, and send an e-mail through SNS for each new alert. Running it again with the same `--run-label` replaces the earlier rows. Add `--no-sns` to load the tables without sending e-mail.

```bash
python3 scripts/publish_alerts.py --out out/ --run-label dev
```

### 8. Run table maintenance

This starts the maintenance workflow. For each Iceberg table, it runs `OPTIMIZE` to merge small files into larger ones, then `VACUUM` to expire old snapshots and delete files that no snapshot uses.

```bash
scripts/run_workflow.sh maintenance
```

### Reset between test runs

This empties `raw/`, `errors/` and `staging/` and purges the dead-letter queue. The stack stays up, so you can replay again straight away.

```bash
scripts/reset_data.sh
```

### Querying

Run any SQL file in Athena. Use `--var NAME=VALUE` to fill in `${NAME}` placeholders. `${DATABASE}` and `${BUCKET}` are filled in automatically.

```bash
python3 scripts/run_athena.py sql/queries/quality_report.sql
python3 scripts/run_athena.py sql/queries/daily_counts.sql
python3 scripts/run_athena.py sql/queries/sentiment_by_source_day.sql
python3 scripts/run_athena.py sql/queries/topic_share_per_day.sql
python3 scripts/run_athena.py sql/queries/alerts.sql
python3 scripts/run_athena.py sql/queries/drift_metric_around_alert.sql \
  --var RUN=dev --var KIND=sentiment_shift --var DIMENSION=source:app_review
```

The files in [sql/proofs/](sql/proofs/) demonstrate Iceberg behaviour: snapshots, time travel over an edit, erasure checks, as-of summaries, change diffs, files and partitions. [sql/demo/04_snapshot_retention.sql](sql/demo/04_snapshot_retention.sql) temporarily shortens snapshot retention so that `VACUUM` expires snapshots straight away during a demo. Restore it afterwards with `--var SECONDS=432000`.

### Scheduling

By default the micro-batch and maintenance workflows run only on demand. To run them on a schedule, redeploy with `ScheduleState=ENABLED`. The micro-batch then runs at `MicrobatchRate` (default `rate(10 minutes)`).

## Configuration

Main CloudFormation parameters ([infra/template.yaml](infra/template.yaml)):

| Parameter | Default | Description |
|---|---|---|
| `ProjectName` | `tidemark` | Prefix for every resource; also the Glue database name |
| `ExistingRoleArn` | empty | Learner Lab `LabRole` ARN; leave empty to create roles |
| `ShardCount` | `1` | Kinesis shards (1–4) |
| `RetentionHours` | `24` | Kinesis retention (24–168) |
| `BatchSize` | `100` | Records per consumer invocation |
| `IteratorAgeLimitMs` | `60000` | Iterator-age alarm threshold |
| `AlertEmail` | empty | SNS e-mail subscription |
| `AthenaScanLimitBytes` | 1 GiB | Per-query scan cap (cost control) |
| `ScheduleState` | `DISABLED` | Enables the EventBridge schedules |
| `MicrobatchRate` | `rate(10 minutes)` | Micro-batch schedule |
| `RawRetentionDays` | `30` | Lifecycle expiry for `raw/` (holds original text) |

The S3 data bucket is `tidemark-data-<account>-<region>`, with the prefixes `raw/`, `errors/`, `staging/`, `lake/` and `athena-results/`.

## Results on the dev period

| Measure | Value |
|---|---|
| Data quality: received / valid / rejected / duplicates / late | 8,991 / 8,897 / 94 / 257 / 41 (matches [data/dev_checks.json](data/dev_checks.json)) |
| Edits / erase requests / erased events | 53 / 13 / 47 |
| Sentiment macro-F1, frozen hold-out (TF-IDF + logistic regression) | 0.968 (word-list baseline: 0.753) |
| Drift: planted events found / false alarms | 2 of 2 / 0 |
| Drift score (delay-weighted recall 0.812, precision 1.0) | 0.906 |

The sentiment model was refit on all 800 dev labels after the hold-out evaluation, so scores measured on the dev labels themselves are optimistic. Full reports are in [eval/](eval/).

## Teardown and cost control

**A Kinesis stream is billed for every hour it exists.** Tear the stack down when you finish for the day:

```bash
scripts/teardown.sh
```

The script empties the data bucket, deletes the stack (stream, Lambdas, queue, topic, alarms, Glue database, workgroup) and then the artifact bucket. Finally, it lists any Kinesis streams left in the region; that list should be empty. To deploy again afterwards, run `scripts/package.sh` before `scripts/deploy.sh`, because teardown deletes the artifact bucket.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `STOP: s3://…/consumer-….zip does not exist` | The artifact bucket was deleted. Run `scripts/package.sh`, then deploy again. |
| `voc-cancel-cred` / explicit deny errors | The Learner Lab session ended. Start a new session, refresh your credentials and run the command again. |
| Landing tables return no rows after a replay | Run `sql/ddl/02_repair_partitions.sql` to register the new partitions. |
| Records in the dead-letter queue | These are expected for invalid records (see `errors/`). If the queue keeps growing during a clean replay, check the consumer logs in CloudWatch. |
| Stack deletion fails | Open CloudFormation > `tidemark` > Events. A non-empty bucket is the usual cause. |
