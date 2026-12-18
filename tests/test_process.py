import json

from tidemark_core.process import process_event

BASE = {"event_id": "e1", "event_type": "create", "source": "chat", "region": "north", "plan": "fibre100",
        "event_time": "2026-03-01T10:00:00Z", "ingest_time": "2026-03-01T10:05:00Z", "customer_key": "c_1",
        "schema_version": 1, "text": "Panne depuis ce matin. Contact luc.tremblay12@example.com - Luc Tremblay"}


def test_clean_record_has_no_raw_text_and_no_personal_data():
    out = process_event(dict(BASE))
    assert "text" not in out and "body" not in out
    assert out["text_clean"] == "Panne depuis ce matin. Contact [EMAIL] - [NAME]"
    assert out["language"] == "fr" and out["pii_found"] == ["EMAIL", "NAME"]
    assert "example.com" not in json.dumps(out)


def test_lateness_rule_is_strictly_more_than_48_hours():
    exactly = process_event(dict(BASE, ingest_time="2026-03-03T10:00:00Z"))
    over = process_event(dict(BASE, ingest_time="2026-03-03T10:00:01Z"))
    assert exactly["lateness_hours"] == 48 and exactly["is_late"] is False
    assert over["is_late"] is True


def test_body_field_of_schema_v2():
    rec = dict(BASE, schema_version=2, locale="en-CA")
    rec["body"] = rec.pop("text").replace("Panne depuis ce matin.", "Internet is down.")
    assert process_event(rec)["text_clean"].startswith("Internet is down.")


def test_erase_request_keeps_only_its_key():
    out = process_event({"event_id": "e9", "event_type": "erase", "customer_key": "c_1",
                         "event_time": "2026-03-04T10:00:00Z", "ingest_time": "2026-03-04T10:00:01Z",
                         "schema_version": 2})
    assert out["text_clean"] is None and out["customer_key"] == "c_1"
