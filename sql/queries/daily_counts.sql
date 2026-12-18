-- R3 daily numbers of the main table: distinct create events, not late, not erased,
-- grouped by the UTC day of event_time (event time, not ingest time).
WITH erase_keys AS (
  SELECT DISTINCT customer_key FROM ${DATABASE}.staging_events WHERE event_type = 'erase'
),
creates AS (
  SELECT event_id, max(event_time) AS event_time, max(customer_key) AS customer_key, bool_or(is_late) AS is_late
  FROM ${DATABASE}.staging_events
  WHERE event_type = 'create'
  GROUP BY event_id
)
SELECT substr(event_time, 1, 10) AS event_day,
       count_if(NOT is_late) AS main_table,
       count_if(is_late)     AS late
FROM creates
WHERE customer_key NOT IN (SELECT customer_key FROM erase_keys)
GROUP BY substr(event_time, 1, 10)
ORDER BY event_day;
