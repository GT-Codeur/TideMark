-- Hidden partitioning by day(event_time): one partition per event day.
SELECT partition, record_count, file_count
FROM "${DATABASE}"."feedback_events$partitions"
ORDER BY partition;
