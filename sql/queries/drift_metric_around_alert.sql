-- The statistic around an alert, e.g. --var KIND=sentiment_shift --var DIMENSION=source:app_review --var RUN=dev
SELECT CAST(window_end AS varchar) AS window_end, value
FROM ${DATABASE}.drift_metrics
WHERE run_label = '${RUN}' AND kind = '${KIND}' AND dimension = '${DIMENSION}'
  AND window_end BETWEEN TIMESTAMP '2026-03-20 00:00:00' AND TIMESTAMP '2026-03-23 00:00:00'
ORDER BY window_end;
