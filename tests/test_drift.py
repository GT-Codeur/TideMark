from datetime import datetime, timedelta, timezone

from drift.detect import _jsd, alerts_from

T0 = datetime(2026, 3, 10, tzinfo=timezone.utc)


def points(values):
    return [(T0 + timedelta(hours=i), v, {}) for i, v in enumerate(values)]


def test_one_hour_above_threshold_is_not_enough():
    assert alerts_from({("topic_shift", ""): points([0.0, 0.2, 0.0, 0.2, 0.0])}, {"topic_shift": 0.1}) == []


def test_two_consecutive_hours_fire_once_at_the_second():
    al = alerts_from({("topic_shift", ""): points([0.0, 0.2, 0.3, 0.3, 0.3])}, {"topic_shift": 0.1})
    assert len(al) == 1 and al[0]["detected_at"] == "2026-03-10T02:00:00Z"


def test_rearm_and_cooldown():
    vals = [0.2, 0.2] + [0.0] * 5 + [0.2, 0.2] + [0.0] * 20 + [0.2, 0.2]
    al = alerts_from({("topic_shift", ""): points(vals)}, {"topic_shift": 0.1})
    assert [a["detected_at"] for a in al] == ["2026-03-10T01:00:00Z", "2026-03-11T06:00:00Z"]   # 2nd burst in cooldown


def test_two_sided_detectors_see_drops_and_dimension_is_reported():
    al = alerts_from({("sentiment_shift", "source:chat"): points([-0.5, -0.5])}, {"sentiment_shift:source": 0.3})
    assert al[0]["dimension"] == "source:chat" and al[0]["value"] == -0.5


def test_jsd_is_zero_for_same_mix_and_grows_with_difference():
    assert _jsd({0: 50, 1: 50}, {0: 50, 1: 50}) < 1e-9
    assert _jsd({0: 50, 1: 50}, {0: 90, 1: 10}) > _jsd({0: 50, 1: 50}, {0: 60, 1: 40})
