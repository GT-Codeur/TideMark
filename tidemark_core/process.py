"""Turn one valid record into the clean record kept in staging.

The original text never leaves raw/: staging and everything after it only hold
text_clean (personal data removed). Business rule 3 (lateness) is computed here.
"""
from tidemark_core.clean import normalize
from tidemark_core.language import detect
from tidemark_core.pii import redact
from tidemark_core.scoring import score
from tidemark_core.validate import get_text, parse_ts

LATE_LIMIT_HOURS = 48
PASS_THROUGH = ("event_id", "event_type", "source", "event_time", "ingest_time", "customer_key",
                "region", "plan", "rating", "schema_version", "locale")


def process_event(record):
    out = {field: record.get(field) for field in PASS_THROUGH}
    lateness = (parse_ts(record["ingest_time"]) - parse_ts(record["event_time"])).total_seconds() / 3600
    out["lateness_hours"] = round(lateness, 3)
    out["is_late"] = lateness > LATE_LIMIT_HOURS          # strictly more than 48 h
    if record["event_type"] == "erase":                    # an erasure request carries no text
        out.update(text_clean=None, pii_found=[], language=None, sentiment=None, topic=None,
                   topic_name=None, topic_similarity=None, signals=[], model_version=None)
        return out
    text_clean, found = redact(normalize(get_text(record)))
    out.update(text_clean=text_clean, pii_found=found, language=detect(text_clean))
    out.update(score(text_clean, record.get("rating")))   # sentiment, topic, signals (Day 5-6 models)
    return out
