-- One micro-batch: staging_events -> Iceberg. Every statement is idempotent, so the
-- whole file can run again on the same staging data without changing any table.
-- Order matters: erasures first, then inserts, then edits.

-- 1) Remember new erasure requests (the tombstone list keeps only the pseudonymous key).
MERGE INTO ${DATABASE}.erased_customers t
USING (
  SELECT customer_key,
         min(CAST(from_iso8601_timestamp(ingest_time) AS timestamp(6))) AS requested_at
  FROM ${DATABASE}.staging_events
  WHERE event_type = 'erase'
  GROUP BY customer_key
) s
ON t.customer_key = s.customer_key
WHEN NOT MATCHED THEN
  INSERT (customer_key, requested_at, recorded_at)
  VALUES (s.customer_key, s.requested_at, CAST(current_timestamp AS timestamp(6)));

-- 2) Erasure (business rule 5): delete every row of an erased customer.
DELETE FROM ${DATABASE}.feedback_events
WHERE customer_key IN (SELECT customer_key FROM ${DATABASE}.erased_customers);

DELETE FROM ${DATABASE}.late_events
WHERE customer_key IN (SELECT customer_key FROM ${DATABASE}.erased_customers);

-- 3) New on-time creates -> main table. Duplicates removed (one row per event_id);
--    an event already in the table is never inserted twice (WHEN NOT MATCHED only).
MERGE INTO ${DATABASE}.feedback_events t
USING (
  SELECT * FROM (
    SELECT s.*,
           row_number() OVER (PARTITION BY event_id ORDER BY ingest_time, arrival_time) AS rn
    FROM ${DATABASE}.staging_events s
    WHERE event_type = 'create'
      AND is_late = false
      AND customer_key NOT IN (SELECT customer_key FROM ${DATABASE}.erased_customers)
  ) WHERE rn = 1
) s
ON t.event_id = s.event_id
WHEN NOT MATCHED THEN
  INSERT (event_id, event_time, ingest_time, arrival_time, source, region, plan, customer_key,
          rating, schema_version, locale, language, text_clean, status, last_change_time)
  VALUES (s.event_id,
          CAST(from_iso8601_timestamp(s.event_time) AS timestamp(6)),
          CAST(from_iso8601_timestamp(s.ingest_time) AS timestamp(6)),
          CAST(from_iso8601_timestamp(s.arrival_time) AS timestamp(6)),
          s.source, s.region, s.plan, s.customer_key, s.rating, s.schema_version, s.locale,
          s.language, s.text_clean, 'active',
          CAST(from_iso8601_timestamp(s.ingest_time) AS timestamp(6)));

-- 4) New late creates (more than 48 h late, business rule 3) -> late_events.
MERGE INTO ${DATABASE}.late_events t
USING (
  SELECT * FROM (
    SELECT s.*,
           row_number() OVER (PARTITION BY event_id ORDER BY ingest_time, arrival_time) AS rn
    FROM ${DATABASE}.staging_events s
    WHERE event_type = 'create'
      AND is_late = true
      AND customer_key NOT IN (SELECT customer_key FROM ${DATABASE}.erased_customers)
  ) WHERE rn = 1
) s
ON t.event_id = s.event_id
WHEN NOT MATCHED THEN
  INSERT (event_id, event_time, ingest_time, arrival_time, lateness_hours, source, region, plan,
          customer_key, rating, schema_version, locale, language, text_clean, status, last_change_time)
  VALUES (s.event_id,
          CAST(from_iso8601_timestamp(s.event_time) AS timestamp(6)),
          CAST(from_iso8601_timestamp(s.ingest_time) AS timestamp(6)),
          CAST(from_iso8601_timestamp(s.arrival_time) AS timestamp(6)),
          s.lateness_hours, s.source, s.region, s.plan, s.customer_key, s.rating, s.schema_version,
          s.locale, s.language, s.text_clean, 'active',
          CAST(from_iso8601_timestamp(s.ingest_time) AS timestamp(6)));

-- 5) Edits (business rule 4): the latest edit wins; one current row per event.
--    The guard "newer than the row's last change" makes re-running a no-op.
MERGE INTO ${DATABASE}.feedback_events t
USING (
  SELECT * FROM (
    SELECT event_id, text_clean, language,
           CAST(from_iso8601_timestamp(ingest_time) AS timestamp(6)) AS edit_time,
           row_number() OVER (PARTITION BY event_id ORDER BY ingest_time DESC) AS rn
    FROM ${DATABASE}.staging_events
    WHERE event_type = 'edit'
  ) WHERE rn = 1
) s
ON t.event_id = s.event_id
WHEN MATCHED AND s.edit_time > t.last_change_time THEN
  UPDATE SET text_clean = s.text_clean, language = s.language,
             status = 'edited', last_change_time = s.edit_time;

MERGE INTO ${DATABASE}.late_events t
USING (
  SELECT * FROM (
    SELECT event_id, text_clean, language,
           CAST(from_iso8601_timestamp(ingest_time) AS timestamp(6)) AS edit_time,
           row_number() OVER (PARTITION BY event_id ORDER BY ingest_time DESC) AS rn
    FROM ${DATABASE}.staging_events
    WHERE event_type = 'edit'
  ) WHERE rn = 1
) s
ON t.event_id = s.event_id
WHEN MATCHED AND s.edit_time > t.last_change_time THEN
  UPDATE SET text_clean = s.text_clean, language = s.language,
             status = 'edited', last_change_time = s.edit_time;

-- 8) Scores (R7-R9): erased customers removed, like the other tables.
DELETE FROM ${DATABASE}.scores
WHERE customer_key IN (SELECT customer_key FROM ${DATABASE}.erased_customers);

-- 9) Scores of new creates (on time AND late), one row per event.
MERGE INTO ${DATABASE}.scores t
USING (
  SELECT * FROM (
    SELECT s.*,
           row_number() OVER (PARTITION BY event_id ORDER BY ingest_time, arrival_time) AS rn
    FROM ${DATABASE}.staging_events s
    WHERE event_type = 'create'
      AND customer_key NOT IN (SELECT customer_key FROM ${DATABASE}.erased_customers)
  ) WHERE rn = 1
) s
ON t.event_id = s.event_id
WHEN NOT MATCHED THEN
  INSERT (event_id, event_time, source, region, plan, language, is_late, sentiment, topic, topic_name,
          topic_similarity, signals, model_version, customer_key, last_change_time)
  VALUES (s.event_id, CAST(from_iso8601_timestamp(s.event_time) AS timestamp(6)), s.source, s.region, s.plan,
          s.language, s.is_late, s.sentiment, s.topic, s.topic_name, s.topic_similarity, s.signals,
          s.model_version, s.customer_key, CAST(from_iso8601_timestamp(s.ingest_time) AS timestamp(6)));

-- 10) An edit re-scores its event (the Lambda scored the edited text).
MERGE INTO ${DATABASE}.scores t
USING (
  SELECT * FROM (
    SELECT event_id, language, sentiment, topic, topic_name, topic_similarity, signals, model_version,
           CAST(from_iso8601_timestamp(ingest_time) AS timestamp(6)) AS edit_time,
           row_number() OVER (PARTITION BY event_id ORDER BY ingest_time DESC) AS rn
    FROM ${DATABASE}.staging_events
    WHERE event_type = 'edit'
  ) WHERE rn = 1
) s
ON t.event_id = s.event_id
WHEN MATCHED AND s.edit_time > t.last_change_time THEN
  UPDATE SET language = s.language, sentiment = s.sentiment, topic = s.topic, topic_name = s.topic_name,
             topic_similarity = s.topic_similarity, signals = s.signals, model_version = s.model_version,
             last_change_time = s.edit_time;
