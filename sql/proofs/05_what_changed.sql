-- R5 "what changed": compare the main table between two snapshots.
-- Run with: --var FROM_SNAPSHOT=<id> --var TO_SNAPSHOT=<id>
WITH a AS (SELECT event_id, text_clean FROM ${DATABASE}.feedback_events FOR VERSION AS OF ${FROM_SNAPSHOT}),
     b AS (SELECT event_id, text_clean FROM ${DATABASE}.feedback_events FOR VERSION AS OF ${TO_SNAPSHOT})
SELECT CASE WHEN a.event_id IS NULL THEN 'inserted'
            WHEN b.event_id IS NULL THEN 'deleted (erasure)'
            ELSE 'updated (edit)' END AS change,
       count(*) AS events,
       min(coalesce(b.event_id, a.event_id)) AS example_event
FROM a FULL OUTER JOIN b ON a.event_id = b.event_id
WHERE a.event_id IS NULL OR b.event_id IS NULL OR a.text_clean <> b.text_clean
GROUP BY 1
ORDER BY 1;
