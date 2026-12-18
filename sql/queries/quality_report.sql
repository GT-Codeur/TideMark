-- R2 quality report, computed from the landing zones (compare with dev_checks.json).
WITH erase_keys AS (
  SELECT DISTINCT customer_key FROM ${DATABASE}.staging_events WHERE event_type = 'erase'
),
creates AS (
  SELECT event_id,
         max(customer_key)  AS customer_key,
         bool_or(is_late)   AS is_late
  FROM ${DATABASE}.staging_events
  WHERE event_type = 'create'
  GROUP BY event_id
)
SELECT
  (SELECT count(DISTINCT kinesis_shard || ':' || kinesis_seq) FROM ${DATABASE}.raw_events)   AS received,
  (SELECT count(DISTINCT kinesis_shard || ':' || kinesis_seq) FROM ${DATABASE}.error_events) AS rejected,
  (SELECT count(*) FROM ${DATABASE}.staging_events)                                          AS valid,
  (SELECT count(*) - count(DISTINCT event_id || '|' || event_type)
     FROM ${DATABASE}.staging_events)                                                        AS duplicates,
  (SELECT count(*) FROM creates)                                                             AS distinct_events,
  (SELECT count(DISTINCT event_id) FROM ${DATABASE}.staging_events
     WHERE event_type = 'edit')                                                              AS edited,
  (SELECT count(DISTINCT event_id) FROM ${DATABASE}.staging_events
     WHERE event_type = 'erase')                                                             AS erase_requests,
  (SELECT count(*) FROM creates WHERE customer_key IN (SELECT customer_key FROM erase_keys)) AS erased,
  (SELECT count(*) FROM creates WHERE is_late
     AND customer_key NOT IN (SELECT customer_key FROM erase_keys))                          AS late;
