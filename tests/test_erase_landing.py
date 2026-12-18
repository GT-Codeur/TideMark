import json
import sys

sys.path.insert(0, "scripts")
from erase_landing import keep_line  # noqa: E402

ERASED = {"c_2606"}


def raw(rec):
    return json.dumps({"kinesis_seq": "1", "kinesis_shard": "s", "arrival_time": "t", "data": json.dumps(rec)})


def test_raw_line_of_erased_customer_is_removed():
    assert not keep_line(raw({"event_type": "create", "customer_key": "c_2606", "text": "x"}), ERASED)


def test_staging_line_of_erased_customer_is_removed():
    assert not keep_line(json.dumps({"event_type": "edit", "customer_key": "c_2606", "text_clean": "x"}), ERASED)


def test_other_customers_and_the_erase_request_are_kept():
    assert keep_line(raw({"event_type": "create", "customer_key": "c_0001", "text": "x"}), ERASED)
    assert keep_line(raw({"event_type": "erase", "customer_key": "c_2606"}), ERASED)
    assert keep_line(raw("not json at all"), ERASED) and keep_line('{"broken', ERASED)
