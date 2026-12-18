-- R8 acceptance check: topic share per day (event time), main-table events only.
SELECT CAST(date(event_time) AS varchar) AS event_day, topic, topic_name, count(*) AS events,
       round(100.0 * count(*) / sum(count(*)) OVER (PARTITION BY date(event_time)), 1) AS share_pct
FROM ${DATABASE}.scores
WHERE is_late = false
GROUP BY date(event_time), topic, topic_name
ORDER BY event_day, topic;
