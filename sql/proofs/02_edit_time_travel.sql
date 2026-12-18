-- R4 edit proof. Run with: --var EVENT_ID=e003383 --var SNAPSHOT=<snapshot before the edit>
-- (a) one current row, with the edited text
SELECT 'current' AS version, count(*) OVER () AS rows_for_event, event_id, status, text_clean
FROM ${DATABASE}.feedback_events
WHERE event_id = '${EVENT_ID}';
-- (b) the old text, read from an older snapshot
SELECT 'before edit' AS version, event_id, status, text_clean
FROM ${DATABASE}.feedback_events FOR VERSION AS OF ${SNAPSHOT}
WHERE event_id = '${EVENT_ID}';
