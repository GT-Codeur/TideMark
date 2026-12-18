-- R5 as-of query: the daily summary exactly as the table knew it at a given moment
-- (processing time, via the snapshot), for events that happened before a given day
-- (event time, via WHERE). Run with: --var "AS_OF=2026-12-17 01:30:00 UTC" --var BEFORE_DAY=2026-03-15
SELECT CAST(date(event_time) AS varchar) AS event_day, count(*) AS events,
       count_if(status = 'edited') AS edited
FROM ${DATABASE}.feedback_events FOR TIMESTAMP AS OF TIMESTAMP '${AS_OF}'
WHERE event_time < TIMESTAMP '${BEFORE_DAY} 00:00:00'
GROUP BY date(event_time)
ORDER BY event_day;
