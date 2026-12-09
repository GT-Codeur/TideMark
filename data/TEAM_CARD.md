# Group B data card: TideMark (Skerrywick Broadband, fictional)

**Your twist: bilingual.** About one event in five is written in French, with its own wording for outages, bills and prices. Your cleaning, sentiment, topics and signals have to work in both languages, and `language` in your results must say which.

## What is in this folder
- `stream/events_dev.jsonl`: 8,991 delivered records for days 1 to 30 (2026-03-01 to 2026-03-30, UTC), in ingestion order. One record per line.
- `labels/dev_labels.json`: sentiment, signals and source for 800 events (300 from the reference window, days 1 to 7). Labels describe the **latest text** of an event.
- `labels/late_labels.jsonl`: 600 labels for other events that arrived 3 to 9 days after the event (`labelled_at`). They are for checking concept drift as the labels come in.
- `labels/dev_drift_events.json`: the two drift events planted in the dev period.
- `dev_checks.json`: counts and daily numbers to check your own pipeline against.

## The records
Fields: `event_id`, `event_type` (`create`, `edit`, `erase`), `source` (`app_review`, `chat`, `ticket`, `social`, `survey`), `event_time`, `ingest_time` (both UTC, ISO 8601), `customer_key`, `region`, `plan`, `text`, `rating` (app reviews and surveys only, 1 to 5), `schema_version`.
- Schema version 1 is the fields above. Version 2 adds `locale`, and the text may be under `body` instead of `text`. Accept both.
- An `edit` has the `event_id` of the event it replaces and the new text. An `erase` has a `customer_key` and no text.
- The same delivery can arrive more than once. Records are in ingestion order, so an event can sit far from its event time.

## Business rules
1. **Valid record.** `event_id`, `event_type`, `event_time`, `ingest_time`, `customer_key` and `schema_version` are present; `event_time` and `ingest_time` parse; `event_type` is create, edit or erase; `schema_version` is 1 or 2; a create or edit has non-empty text; `rating` is 1 to 5 when present. Anything else is rejected, kept in your error area and counted.
2. **Duplicates.** A second delivery of the same `event_id` and `event_type` is a duplicate. It changes nothing and is counted.
3. **Late events.** An event whose `ingest_time` is more than 48 hours after its `event_time` is late. It is stored and counted separately and is not part of the daily numbers of the main table.
4. **Edits.** An edit replaces the text of its event. The old text must stay reachable through Iceberg time travel until the snapshots are expired.
5. **Erasure.** An erasure request removes every event of that `customer_key`, including repeated deliveries. No current table and, after snapshot expiry, no snapshot may return that customer's text. The customer does not appear in the stream again.
6. **Personal data** in the text (names, telephone numbers, e-mail addresses, account numbers of the form SB-1234567) must not appear in anything you publish.
7. **Signals.** `outage_report`: the customer reports a service that is down or unstable now. `billing_dispute`: the customer disputes a charge. `churn_risk`: the customer says they may leave. `escalation`: the customer asks for a manager or a formal complaint. Negated or past mentions ("no need to escalate", "I was thinking of cancelling but it is sorted") are not signals.

## Time
Day 1 is Sunday 1 March 2026. The reference window for your detectors is **days 1 to 7**. The hidden stream covers days 31 to 38 (31 March to 7 April 2026); that period includes the Easter weekend.

## Drift in your dev period
- New product names (SkyMesh, FibreFlex) start to appear in the text. (new_vocabulary, 2026-03-13T08:00:00Z to 2026-03-15T08:00:00Z)
- An app update makes the app-store reviews far more negative. (sentiment_shift, source:app_review, 2026-03-21T00:00:00Z to 2026-03-23T12:00:00Z)
The hidden stream contains other drift events and quiet stretches that must not raise alerts.
