-- Run after every replay: registers the new arrival_date/shard folders as partitions.
MSCK REPAIR TABLE ${DATABASE}.raw_events;
MSCK REPAIR TABLE ${DATABASE}.error_events;
MSCK REPAIR TABLE ${DATABASE}.staging_events;
