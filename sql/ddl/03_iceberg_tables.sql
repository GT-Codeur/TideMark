-- Iceberg tables (R4). Partitioned by the UTC day of event_time (hidden partitioning:
-- a filter on event_time prunes partitions automatically).
-- vacuum_max_snapshot_age_seconds = 432000 (5 days): how long old snapshots stay
-- reachable by time travel before VACUUM expires them.

CREATE TABLE IF NOT EXISTS ${DATABASE}.feedback_events (
  event_id         string,
  event_time       timestamp,
  ingest_time      timestamp,
  arrival_time     timestamp,
  source           string,
  region           string,
  plan             string,
  customer_key     string,
  rating           int,
  schema_version   int,
  locale           string,
  language         string,
  text_clean       string,
  status           string,
  last_change_time timestamp
)
PARTITIONED BY (day(event_time))
LOCATION 's3://${BUCKET}/lake/feedback_events/'
TBLPROPERTIES ('table_type' = 'ICEBERG', 'format' = 'parquet',
               'vacuum_max_snapshot_age_seconds' = '432000');

CREATE TABLE IF NOT EXISTS ${DATABASE}.late_events (
  event_id         string,
  event_time       timestamp,
  ingest_time      timestamp,
  arrival_time     timestamp,
  lateness_hours   double,
  source           string,
  region           string,
  plan             string,
  customer_key     string,
  rating           int,
  schema_version   int,
  locale           string,
  language         string,
  text_clean       string,
  status           string,
  last_change_time timestamp
)
PARTITIONED BY (day(event_time))
LOCATION 's3://${BUCKET}/lake/late_events/'
TBLPROPERTIES ('table_type' = 'ICEBERG', 'format' = 'parquet',
               'vacuum_max_snapshot_age_seconds' = '432000');

CREATE TABLE IF NOT EXISTS ${DATABASE}.erased_customers (
  customer_key string,
  requested_at timestamp,
  recorded_at  timestamp
)
LOCATION 's3://${BUCKET}/lake/erased_customers/'
TBLPROPERTIES ('table_type' = 'ICEBERG', 'format' = 'parquet',
               'vacuum_max_snapshot_age_seconds' = '432000');

-- One row per event with its current scores (R7-R9). Same keys as feedback_events, so
-- dashboards join on event_id; edits re-score the row, erasure deletes it.
CREATE TABLE IF NOT EXISTS ${DATABASE}.scores (
  event_id         string,
  event_time       timestamp,
  source           string,
  region           string,
  plan             string,
  language         string,
  is_late          boolean,
  sentiment        string,
  topic            int,
  topic_name       string,
  topic_similarity double,
  signals          array<string>,
  model_version    string,
  customer_key     string,
  last_change_time timestamp
)
PARTITIONED BY (day(event_time))
LOCATION 's3://${BUCKET}/lake/scores/'
TBLPROPERTIES ('table_type' = 'ICEBERG', 'format' = 'parquet',
               'vacuum_max_snapshot_age_seconds' = '432000');

-- The top terms of every topic of the topic model (R8), loaded by scripts/load_topic_terms.py.
CREATE TABLE IF NOT EXISTS ${DATABASE}.topic_terms (
  model_version string,
  topic         int,
  topic_name    string,
  term_rank     int,
  term          string,
  weight        double
)
LOCATION 's3://${BUCKET}/lake/topic_terms/'
TBLPROPERTIES ('table_type' = 'ICEBERG', 'format' = 'parquet');

-- R11: every drift alert with its evidence (written by scripts/publish_alerts.py).
CREATE TABLE IF NOT EXISTS ${DATABASE}.alerts (
  run_label     string,
  kind          string,
  dimension     string,
  detected_at   timestamp,
  value         double,
  threshold     double,
  evidence      string,
  model_version string,
  created_at    timestamp
)
LOCATION 's3://${BUCKET}/lake/alerts/'
TBLPROPERTIES ('table_type' = 'ICEBERG', 'format' = 'parquet');

-- R10: the hourly statistic of every detector, to plot and to audit thresholds.
CREATE TABLE IF NOT EXISTS ${DATABASE}.drift_metrics (
  run_label  string,
  window_end timestamp,
  kind       string,
  dimension  string,
  value      double
)
PARTITIONED BY (kind)
LOCATION 's3://${BUCKET}/lake/drift_metrics/'
TBLPROPERTIES ('table_type' = 'ICEBERG', 'format' = 'parquet');
