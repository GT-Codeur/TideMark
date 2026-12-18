SELECT topic, topic_name, array_join(array_agg(term ORDER BY term_rank), ', ') AS top_terms
FROM ${DATABASE}.topic_terms
GROUP BY topic, topic_name
ORDER BY topic;
