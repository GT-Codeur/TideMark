"""R10 drift detection: reference window (dev days 1-7) vs a sliding current window.

Six detectors, one per drift kind of score_drift.py:
  data drift        volume (overall, per region)        log ratio of the window's count to the same
                                                        weekday-hours of the reference week
                    new_vocabulary (overall)            share of window messages that use a term never
                                                        seen before the window (seen >= 3 times in it)
                    topic_shift (overall, per plan)     Jensen-Shannon divergence of the topic mix
                    schema (overall)                    share of records with undocumented fields or
                                                        the text moved to 'body'
                    quality (overall)                   excess duplicate / rejected rate, or one text
                                                        flooding the window (spam)
  prediction drift  sentiment_shift (per source, region) change of the negative share vs reference
Concept drift (accuracy on late labels) is in drift/concept.py.

Alerting: a statistic must exceed its threshold for CONSECUTIVE hourly steps (hysteresis);
it re-arms only after falling below REARM x threshold; same kind+dimension never alerts
twice within COOLDOWN_H hours. detected_at = end of the window that fired (event time).
Thresholds come from drift/thresholds.json (calibrated on quiet dev hours by calibrate.py).
"""
import collections
import json
import math
import pathlib
from datetime import timedelta

from tidemark_core.textfeatures import topic_tokens
from tidemark_core.validate import parse_ts

HERE = pathlib.Path(__file__).resolve().parent
WINDOW_H, STEP_H, CONSECUTIVE, REARM, COOLDOWN_H = 12, 1, 2, 0.7, 24
REFERENCE_END = parse_ts("2026-03-08T00:00:00Z")          # dev days 1-7
DOCUMENTED_FIELDS = {"event_id", "event_type", "source", "event_time", "ingest_time", "customer_key",
                     "region", "plan", "rating", "text", "schema_version", "locale"}
MIN_N = {"volume": 0, "sentiment_shift": 20, "topic_shift": 40, "new_vocabulary": 30, "schema": 20, "quality": 30}


def _hour(ts):
    return ts.replace(minute=0, second=0, microsecond=0)


def items_from(events, results, fields):
    """One small record per event: time, dimensions, prediction, terms, field set."""
    out = []
    for event_id, ev in events.items():
        r = results[event_id]
        out.append({"t": parse_ts(ev["event_time"]), "late": ev["is_late"], "source": ev["source"],
                    "region": ev["region"], "plan": ev["plan"], "sentiment": r["sentiment"], "topic": r["topic"],
                    "text": (ev["text_clean"] or "").strip().lower(),
                    "terms": {t for t in topic_tokens(ev["text_clean"]) if len(t) >= 4 and t.isalpha()},
                    "fields": set(fields.get(event_id, ()))})
    out.sort(key=lambda x: x["t"])
    return out


def _windows(items, start, end):
    """Yield (h, window items) for h = start..end hourly; window = (h - WINDOW_H, h]."""
    lo = hi = 0
    h = start
    while h <= end:
        while hi < len(items) and items[hi]["t"] <= h:
            hi += 1
        while lo < hi and items[lo]["t"] <= h - timedelta(hours=WINDOW_H):
            lo += 1
        yield h, items[lo:hi]
        h += timedelta(hours=STEP_H)


def _jsd(p, q):
    keys = set(p) | set(q)
    sp, sq = sum(p.values()) + 0.5 * len(keys), sum(q.values()) + 0.5 * len(keys)
    pp = {k: (p.get(k, 0) + 0.5) / sp for k in keys}
    qq = {k: (q.get(k, 0) + 0.5) / sq for k in keys}
    m = {k: (pp[k] + qq[k]) / 2 for k in keys}
    kl = lambda a: sum(a[k] * math.log2(a[k] / m[k]) for k in keys)  # noqa: E731
    return (kl(pp) + kl(qq)) / 2


def series(ref_items, target_items, history_items, quality_ref, quality_target):
    """Statistic of every detector for every hour of the target period.
    Returns {(kind, dimension): [(hour, value, evidence), ...]}."""
    out = collections.defaultdict(list)
    ontime = [x for x in target_items if not x["late"]]
    ref = [x for x in ref_items if not x["late"]]
    if not ontime:
        return out
    start = max(_hour(ontime[0]["t"]), REFERENCE_END) + timedelta(hours=WINDOW_H)
    end = _hour(ontime[-1]["t"])

    # reference statistics
    ref_week0 = _hour(min(x["t"] for x in ref))
    ref_neg = {}
    for dim in ("source", "region"):
        for v in {x[dim] for x in ref}:
            grp = [x for x in ref if x[dim] == v]
            ref_neg[f"{dim}:{v}"] = sum(x["sentiment"] == "negative" for x in grp) / len(grp)
    ref_topics = {"": collections.Counter(x["topic"] for x in ref if x["topic"] >= 0)}
    for v in {x["plan"] for x in ref}:
        ref_topics[f"plan:{v}"] = collections.Counter(x["topic"] for x in ref if x["plan"] == v and x["topic"] >= 0)
    ref_hourly = collections.Counter()                     # (weekday-hour offset, dimension) -> count
    for x in ref:
        off = int((_hour(x["t"]) - ref_week0).total_seconds() // 3600) % 168
        ref_hourly[(off, "")] += 1
        ref_hourly[(off, f"region:{x['region']}")] += 1
    ref_text_top = _top_text_share(ref)
    first_seen = {}
    for x in sorted(history_items + target_items, key=lambda x: x["t"]):
        for term in x["terms"]:
            first_seen.setdefault(term, x["t"])

    regions = sorted({x["region"] for x in ref})
    for h, win in _windows(ontime, start, end):
        w0 = h - timedelta(hours=WINDOW_H)
        n = len(win)
        # volume vs the same weekday-hours of the reference week
        off_end = int((h - ref_week0).total_seconds() // 3600)
        offs = [(off_end - k) % 168 for k in range(WINDOW_H)]
        for dim in [""] + [f"region:{r}" for r in regions]:
            cur = n if not dim else sum(x["region"] == dim[7:] for x in win)
            exp = sum(ref_hourly[(o, dim)] for o in offs)
            out[("volume", dim)].append((h, math.log((cur + 5) / (exp + 5)), {"current": cur, "expected": exp}))
        # prediction drift: negative share per source / region
        for dim_key in ("source", "region"):
            groups = collections.defaultdict(list)
            for x in win:
                groups[x[dim_key]].append(x["sentiment"])
            for v, sents in groups.items():
                dim = f"{dim_key}:{v}"
                if len(sents) >= MIN_N["sentiment_shift"] and dim in ref_neg:
                    cur = sum(s == "negative" for s in sents) / len(sents)
                    out[("sentiment_shift", dim)].append((h, cur - ref_neg[dim], {
                        "ref_negative_share": round(ref_neg[dim], 3), "cur_negative_share": round(cur, 3),
                        "n": len(sents)}))
        # topic mix (known topics only: the residual rise belongs to new_vocabulary)
        for dim, ref_c in ref_topics.items():
            grp = [x for x in win if not dim or x["plan"] == dim[5:]]
            cur_c = collections.Counter(x["topic"] for x in grp if x["topic"] >= 0)
            if sum(cur_c.values()) >= MIN_N["topic_shift"]:
                gains = sorted(cur_c, key=lambda k: cur_c[k] / sum(cur_c.values()) - ref_c[k] / sum(ref_c.values()))
                out[("topic_shift", dim)].append((h, _jsd(ref_c, cur_c), {"rising_topic": gains[-1],
                                                                          "n": sum(cur_c.values())}))
        # new vocabulary: terms first seen inside this window, used by >= 3 messages of it
        if n >= MIN_N["new_vocabulary"]:
            df = collections.Counter(t for x in win for t in x["terms"] if first_seen[t] > w0)
            novel = {t for t, c in df.items() if c >= 3}
            share = sum(bool(x["terms"] & novel) for x in win) / n
            out[("new_vocabulary", "")].append((h, share, {"top_terms": [t for t, _ in df.most_common(5) if t in novel]}))
        # schema: undocumented fields or text moved to 'body'
        if n >= MIN_N["schema"]:
            odd = [x for x in win if (x["fields"] - DOCUMENTED_FIELDS) or ("body" in x["fields"])]
            extra = collections.Counter(f for x in odd for f in x["fields"] - DOCUMENTED_FIELDS)
            out[("schema", "")].append((h, len(odd) / n, {"new_fields": [f for f, _ in extra.most_common(5)]}))
        # quality: duplicates, rejects, one text flooding the window
        if n >= MIN_N["quality"]:
            dup = _count_between(quality_target["duplicate_times"], w0, h) / n
            rej = _count_between(quality_target["reject_times"], w0, h) / n
            top = _top_text_share(win)
            parts = {"duplicate_rate": round(dup - quality_ref["duplicate_rate"], 4),
                     "reject_rate": round(rej - quality_ref["reject_rate"], 4),
                     "top_text_share": round(top - ref_text_top, 4)}
            out[("quality", "")].append((h, max(parts.values()), parts))
    return out


def _top_text_share(items):
    texts = collections.Counter(x["text"] for x in items if len(x["text"]) > 20)
    return texts.most_common(1)[0][1] / len(items) if texts and items else 0.0


def _count_between(times, lo, hi):
    return sum(1 for t in times if lo < t <= hi)


def quality_inputs(ledger, ref_n=None):
    times = lambda xs: sorted(parse_ts(t) for t in xs if t and _safe(t))  # noqa: E731
    return {"duplicate_times": times(ledger.duplicate_times), "reject_times": times(ledger.reject_times)}


def _safe(t):
    try:
        parse_ts(t)
        return True
    except ValueError:
        return False


def two_sided(kind):
    return kind in ("volume", "sentiment_shift")


def threshold_for(thresholds, kind, dim):
    group = kind if not dim else f"{kind}:{dim.split(':')[0]}"
    return thresholds.get(group, thresholds.get(kind))


def alerts_from(all_series, thresholds):
    alerts = []
    for (kind, dim), points in sorted(all_series.items()):
        thr = threshold_for(thresholds, kind, dim)
        if thr is None:
            continue
        run, armed, last = 0, True, None
        for h, value, evidence in points:
            v = abs(value) if two_sided(kind) else value
            run = run + 1 if v > thr else 0
            if not armed and v < REARM * thr:
                armed = True
            cooled = last is None or h - last >= timedelta(hours=COOLDOWN_H)
            if run >= CONSECUTIVE and armed and cooled:
                alert = {"kind": kind, "detected_at": h.strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "value": round(value, 4), "threshold": thr, "evidence": evidence}
                if dim:
                    alert["dimension"] = dim
                alerts.append(alert)
                armed, last = False, h
    alerts.sort(key=lambda a: a["detected_at"])
    return alerts


def run_drift(dev_ledger, target_ledger, dev_results, target_results, thresholds_path=HERE / "thresholds.json"):
    """dev_* fit the reference; target_* are scored. In dev mode both are the same stream."""
    dev_events, target_events = dev_ledger.events(), target_ledger.events()
    dev_items = items_from(dev_events, dev_results, dev_ledger.fields)
    ref_items = [x for x in dev_items if x["t"] < REFERENCE_END]
    same = dev_ledger is target_ledger
    target_items = dev_items if same else items_from(target_events, target_results, target_ledger.fields)
    history = [] if same else dev_items
    qref = quality_inputs(dev_ledger)
    n_ref = len(ref_items) or 1
    quality_ref = {"duplicate_rate": _count_between(qref["duplicate_times"], _hour(ref_items[0]["t"]) - timedelta(1),
                                                    REFERENCE_END) / n_ref,
                   "reject_rate": _count_between(qref["reject_times"], _hour(ref_items[0]["t"]) - timedelta(1),
                                                 REFERENCE_END) / n_ref}
    all_series = series(ref_items, target_items, history, quality_ref, quality_inputs(target_ledger))
    thresholds = json.load(open(thresholds_path)) if pathlib.Path(thresholds_path).exists() else {}
    alerts = alerts_from(all_series, {k: v for k, v in thresholds.items() if not k.startswith("_")})
    return {"alerts": alerts, "settings": {"window_hours": WINDOW_H, "step_hours": STEP_H,
                                           "consecutive": CONSECUTIVE, "rearm": REARM, "cooldown_hours": COOLDOWN_H,
                                           "reference": "dev days 1-7", "thresholds": thresholds}}, all_series
