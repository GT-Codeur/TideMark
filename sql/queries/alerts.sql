SELECT run_label, kind, dimension, CAST(detected_at AS varchar) AS detected_at, value, threshold, evidence
FROM ${DATABASE}.alerts ORDER BY run_label, detected_at;
