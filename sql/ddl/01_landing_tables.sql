-- External (non-Iceberg) tables over the three landing zones written by the Lambda.
-- Partition folders are Hive-style (arrival_date=.../shard=...), so MSCK REPAIR TABLE finds them.
-- ${BUCKET} and ${DATABASE} are filled in by scripts/run_athena.py.

CREATE EXTERNAL TABLE IF NOT EXISTS ${DATABASE}.raw_events (
  kinesis_seq   string,
  kinesis_shard string,
  arrival_time  string,
  data          string
)
PARTITIONED BY (arrival_date string, shard string)
ROW FORMAT SERDE 'org.openx.data.jsonserde.JsonSerDe'
LOCATION 's3://${BUCKET}/raw/';

CREATE EXTERNAL TABLE IF NOT EXISTS ${DATABASE}.error_events (
  kinesis_seq   string,
  kinesis_shard string,
  arrival_time  string,
  reason        string,
  data          string
)
PARTITIONED BY (arrival_date string, shard string)
ROW FORMAT SERDE 'org.openx.data.jsonserde.JsonSerDe'
LOCATION 's3://${BUCKET}/errors/';

CREATE EXTERNAL TABLE IF NOT EXISTS ${DATABASE}.staging_events (
  event_id       string,
  event_type     string,
  source         string,
  event_time     string,
  ingest_time    string,
  customer_key   string,
  region         string,
  plan           string,
  rating         int,
  schema_version int,
  locale         string,
  lateness_hours double,
  is_late        boolean,
  text_clean     string,
  pii_found      array<string>,
  language       string,
  sentiment      string,
  topic          int,
  topic_name     string,
  topic_similarity double,
  signals        array<string>,
  model_version  string,
  kinesis_seq    string,
  kinesis_shard  string,
  arrival_time   string
)
PARTITIONED BY (arrival_date string, shard string)
ROW FORMAT SERDE 'org.openx.data.jsonserde.JsonSerDe'
LOCATION 's3://${BUCKET}/staging/';
