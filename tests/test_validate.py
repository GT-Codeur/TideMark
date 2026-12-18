import collections
import json
import pathlib

import pytest

from tidemark_core.validate import validate

GOOD = {"event_id": "e1", "event_type": "create", "source": "chat",
        "event_time": "2026-03-01T10:00:00Z", "ingest_time": "2026-03-01T10:00:05Z",
        "customer_key": "c_1", "text": "Internet is down", "schema_version": 1}


def line(**changes):
    rec = dict(GOOD)
    for k, v in changes.items():
        if v is ...:            # ... means "remove this field"
            rec.pop(k, None)
        else:
            rec[k] = v
    return json.dumps(rec)


def test_good_record_is_valid():
    ok, rec = validate(line())
    assert ok and rec["event_id"] == "e1"


@pytest.mark.parametrize("raw, reason", [
    ('{"event_id": "x", "text": ', "bad_json"),
    ("not json at all", "bad_json"),
    ("[1, 2, 3]", "not_an_object"),
    (line(customer_key=...), "missing_field:customer_key"),
    (line(event_time=...), "missing_field:event_time"),
    (line(event_id=""), "missing_field:event_id"),
    (line(event_time="2026-13-45T25:61:00Z"), "bad_time"),
    (line(event_type="update"), "bad_event_type"),
    (line(schema_version=3), "bad_schema_version"),
    (line(schema_version="1"), "bad_schema_version"),
    (line(schema_version=True), "bad_schema_version"),
    (line(text=""), "empty_text"),
    (line(text="   "), "empty_text"),
    (line(rating=9), "bad_rating"),
    (line(rating=0), "bad_rating"),
])
def test_rejections(raw, reason):
    assert validate(raw) == (False, reason)


def test_body_is_accepted_in_schema_v2():
    ok, _ = validate(line(text=..., body="Panne depuis ce matin", schema_version=2, locale="fr-CA"))
    assert ok


def test_erase_needs_no_text():
    ok, _ = validate(line(event_type="erase", text=..., source=...))
    assert ok


def test_rating_null_or_valid_is_accepted():
    assert validate(line(rating=None))[0]
    assert validate(line(rating=5))[0]


DEV = pathlib.Path(__file__).resolve().parents[1] / "data/group_B/stream/events_dev.jsonl"


@pytest.mark.skipif(not DEV.exists(), reason="data pack not in data/group_B")
def test_dev_stream_rejects_match_dev_checks():
    reasons = collections.Counter()
    with DEV.open(encoding="utf-8") as fh:
        for raw in fh:
            ok, result = validate(raw)
            if not ok:
                reasons[result] += 1
    assert sum(reasons.values()) == 94          # dev_checks.json "rejected"
    assert reasons == {
        "missing_field:customer_key": 14, "missing_field:event_time": 14, "bad_time": 14,
        "bad_event_type": 13, "bad_schema_version": 13, "empty_text": 13, "bad_rating": 13,
    }
