-- R4 erasure proof. Run with: --var CUSTOMER=c_2606 [--var SNAPSHOT=<snapshot before the DELETE>]
-- (a) current tables: must be 0 everywhere
SELECT (SELECT count(*) FROM ${DATABASE}.feedback_events WHERE customer_key = '${CUSTOMER}') AS main_rows,
       (SELECT count(*) FROM ${DATABASE}.late_events     WHERE customer_key = '${CUSTOMER}') AS late_rows,
       (SELECT count(*) FROM ${DATABASE}.erased_customers WHERE customer_key = '${CUSTOMER}') AS tombstone;
-- (b) an older snapshot still holds the text until VACUUM expires that snapshot
SELECT event_id, event_time, text_clean
FROM ${DATABASE}.feedback_events FOR VERSION AS OF ${SNAPSHOT}
WHERE customer_key = '${CUSTOMER}';
