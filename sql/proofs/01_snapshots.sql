-- Every write (MERGE, DELETE, OPTIMIZE) is a new snapshot. Note the snapshot ids:
-- the time-travel and "what changed" proofs need them.
SELECT committed_at, snapshot_id, operation,
       element_at(summary, 'added-records')   AS added,
       element_at(summary, 'deleted-records') AS deleted,
       element_at(summary, 'total-records')   AS total
FROM "${DATABASE}"."feedback_events$snapshots"
ORDER BY committed_at;
