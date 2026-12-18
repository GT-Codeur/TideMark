"""Business rule 1 (TEAM_CARD.md): decide whether one raw record is valid.

validate(raw_line) -> (True, record_dict) or (False, reason_string)
Pure Python on purpose: the Lambda and analyze_stream.py both import it.
"""
import json
from datetime import datetime, timezone

REQUIRED = ("event_id", "event_type", "event_time", "ingest_time", "customer_key", "schema_version")
EVENT_TYPES = {"create", "edit", "erase"}
SCHEMA_VERSIONS = {1, 2}


def parse_ts(value):
    """Parse an ISO 8601 timestamp and return it in UTC. Raises ValueError if impossible."""
    if not isinstance(value, str):
        raise ValueError("timestamp must be a string")
    ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if ts.tzinfo is None:                      # no zone given: the pack says UTC
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def get_text(record):
    """Schema v2 may carry the text under 'body' instead of 'text'. Accept both."""
    text = record.get("text")
    return text if text is not None else record.get("body")


def _is_int(value):
    # bool is a subclass of int in Python: True == 1, so exclude it explicitly
    return isinstance(value, int) and not isinstance(value, bool)


def validate(raw_line):
    # 1. must be a JSON object
    try:
        record = json.loads(raw_line)
    except (ValueError, TypeError):
        return False, "bad_json"
    if not isinstance(record, dict):
        return False, "not_an_object"
    # 2. required fields present and not empty
    for field in REQUIRED:
        if record.get(field) in (None, ""):
            return False, "missing_field:" + field
    # 3. both timestamps parse
    try:
        parse_ts(record["event_time"])
        parse_ts(record["ingest_time"])
    except ValueError:
        return False, "bad_time"
    # 4. known event type
    if record["event_type"] not in EVENT_TYPES:
        return False, "bad_event_type"
    # 5. known schema version (an integer, 1 or 2)
    if not _is_int(record["schema_version"]) or record["schema_version"] not in SCHEMA_VERSIONS:
        return False, "bad_schema_version"
    # 6. a create or an edit needs non-empty text
    if record["event_type"] in ("create", "edit"):
        text = get_text(record)
        if not isinstance(text, str) or not text.strip():
            return False, "empty_text"
    # 7. rating, when present, is an integer from 1 to 5
    rating = record.get("rating")
    if rating is not None and (not _is_int(rating) or not 1 <= rating <= 5):
        return False, "bad_rating"
    return True, record
