-- Daily negative share per source: the series the prediction-drift detector watches (Day 7).
SELECT CAST(date(event_time) AS varchar) AS event_day, source, count(*) AS events,
       round(100.0 * count_if(sentiment = 'negative') / count(*), 1) AS negative_pct,
       count_if(contains(signals, 'churn_risk')) AS churn_risk,
       count_if(contains(signals, 'escalation')) AS escalation
FROM ${DATABASE}.scores
WHERE is_late = false
GROUP BY date(event_time), source
ORDER BY event_day, source;
