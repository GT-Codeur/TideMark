-- R5 compaction proof: number and size of data files, before and after OPTIMIZE.
SELECT 'feedback_events' AS table_name, count(*) AS data_files,
       round(sum(file_size_in_bytes) / 1024.0, 1) AS total_kb,
       round(avg(file_size_in_bytes) / 1024.0, 1) AS avg_kb
FROM "${DATABASE}"."feedback_events$files"
UNION ALL
SELECT 'late_events', count(*), round(sum(file_size_in_bytes) / 1024.0, 1), round(avg(file_size_in_bytes) / 1024.0, 1)
FROM "${DATABASE}"."late_events$files";
