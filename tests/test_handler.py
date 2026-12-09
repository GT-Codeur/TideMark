"""Run the Lambda handler on a fake Kinesis batch, with fake S3 and SQS clients."""
import base64
import importlib
import json
import os

os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
os.environ.setdefault("BUCKET", "test-bucket")
os.environ.setdefault("DLQ_URL", "https://sqs.example/test-dlq")


class FakeS3:
    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body):
        self.objects[Key] = Body.decode("utf-8")


class FakeSQS:
    def __init__(self):
        self.messages = []

    def send_message_batch(self, QueueUrl, Entries):
        self.messages.extend(json.loads(e["MessageBody"]) for e in Entries)


def kinesis_event(lines):
    return {"Records": [{
        "eventID": f"shardId-000000000000:{1000 + i}",
        "kinesis": {"sequenceNumber": str(1000 + i),
                    "data": base64.b64encode(l.encode("utf-8")).decode("ascii")}}
        for i, l in enumerate(lines)]}


def load_handler(monkeypatch):
    handler = importlib.import_module("consumer.handler")
    s3, sqs = FakeS3(), FakeSQS()
    monkeypatch.setattr(handler, "S3", s3)
    monkeypatch.setattr(handler, "SQS", sqs)
    return handler, s3, sqs


def rows(s3, prefix):
    return [json.loads(l) for k, body in s3.objects.items() if k.startswith(prefix + "/")
            for l in body.splitlines()]


GOOD = ('{"event_id": "e%d", "event_type": "create", "event_time": "2026-03-01T10:00:00Z", '
        '"ingest_time": "2026-03-01T10:00:05Z", "customer_key": "c_1", "text": "hello", "schema_version": 1}')


def test_poison_record_is_rejected_and_rest_of_batch_processed(monkeypatch):
    handler, s3, sqs = load_handler(monkeypatch)
    lines = [GOOD % 1, GOOD % 2, '{"event_id": "poison-1", "text": ', GOOD % 3, GOOD % 4]

    response = handler.handler(kinesis_event(lines), None)

    assert response == {"batchItemFailures": []}          # nothing to retry
    assert len(rows(s3, "raw")) == 5                       # every delivery kept
    assert len(rows(s3, "staging")) == 4                   # the rest of the batch went through
    assert [r["reason"] for r in rows(s3, "errors")] == ["bad_json"]
    assert len(sqs.messages) == 1 and sqs.messages[0]["kinesis_seq"] == "1002"


def test_unexpected_error_reports_only_that_record(monkeypatch):
    handler, s3, sqs = load_handler(monkeypatch)
    real_validate = handler.validate

    def flaky(raw):
        if '"e2"' in raw:
            raise RuntimeError("simulated bug")
        return real_validate(raw)

    monkeypatch.setattr(handler, "validate", flaky)
    response = handler.handler(kinesis_event([GOOD % 1, GOOD % 2, GOOD % 3]), None)
    assert response == {"batchItemFailures": [{"itemIdentifier": "1001"}]}


def test_retry_of_same_batch_does_not_duplicate_raw(monkeypatch):
    handler, s3, sqs = load_handler(monkeypatch)
    event = kinesis_event([GOOD % 1, GOOD % 2])
    handler.handler(event, None)
    handler.handler(event, None)                           # Lambda retries the same batch
    assert len(rows(s3, "raw")) == 2
