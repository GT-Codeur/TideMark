-- Table maintenance (R5), also run by the Step Functions maintenance workflow.
-- OPTIMIZE rewrites many small files into fewer large ones; VACUUM expires snapshots
-- older than vacuum_max_snapshot_age_seconds and deletes files no snapshot uses.
OPTIMIZE ${DATABASE}.feedback_events REWRITE DATA USING BIN_PACK;
OPTIMIZE ${DATABASE}.late_events REWRITE DATA USING BIN_PACK;
OPTIMIZE ${DATABASE}.erased_customers REWRITE DATA USING BIN_PACK;
OPTIMIZE ${DATABASE}.scores REWRITE DATA USING BIN_PACK;
VACUUM ${DATABASE}.feedback_events;
VACUUM ${DATABASE}.late_events;
VACUUM ${DATABASE}.erased_customers;
VACUUM ${DATABASE}.scores;
