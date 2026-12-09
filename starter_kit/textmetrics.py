"""Metric helpers used by the scorers in this kit. Pure Python: no scikit-learn, NumPy or pandas needed.

Students use the scorers on their dev labels; the instructor uses the same code on the hidden key.
Rule for every scorer: only the parts that are present in BOTH the key and your file are scored.
Add --strict (marking mode) and a missing part counts as 0 instead of being skipped.
"""
import json
import math
import re
from collections import Counter

SENTIMENTS = ("negative", "neutral", "positive")

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RES = (
    re.compile(r"(?<!\d)(?:\+?\d{1,2}[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]\d{3}[\s.-]\d{4}(?!\d)"),   # 416-555-0188, (416) 555 0188, +1 416.555.0188
    re.compile(r"(?<![\d+])\+\d{1,3}[\s.-]?\d{2,4}[\s.-]?\d{3,4}[\s.-]?\d{3,4}(?!\d)"),            # +44 20 7946 0958
)


def f1_value(tp, fp, fn):
    return 0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn)


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(f1_value(tp, fp, fn), 3), "tp": tp, "fp": fp, "fn": fn}


def sentiment_report(truth, pred):
    """accuracy, per-class precision/recall/F1 and macro-F1 over negative, neutral, positive."""
    n = len(truth)
    out = {"n": n, "accuracy": round(sum(a == b for a, b in zip(truth, pred)) / n, 3), "per_class": {}}
    f = []
    for c in SENTIMENTS:
        tp = sum(a == c and b == c for a, b in zip(truth, pred))
        fp = sum(a != c and b == c for a, b in zip(truth, pred))
        fn = sum(a == c and b != c for a, b in zip(truth, pred))
        out["per_class"][c] = prf(tp, fp, fn)
        f.append(f1_value(tp, fp, fn))
    out["macro_f1"] = round(sum(f) / len(f), 3)
    out["_raw"] = sum(f) / len(f)
    return out


def nmi_purity(truth, pred):
    """Normalised mutual information (arithmetic mean normalisation, the scikit-learn default) and purity.
    Topic numbers are arbitrary: only the grouping matters."""
    n = len(truth)
    ct = Counter(zip(truth, pred)); a = Counter(truth); b = Counter(pred)
    mi = sum(c / n * math.log((c / n) / ((a[t] / n) * (b[p] / n))) for (t, p), c in ct.items())
    ha = -sum(v / n * math.log(v / n) for v in a.values())
    hb = -sum(v / n * math.log(v / n) for v in b.values())
    if ha == 0 and hb == 0:
        nmi = 1.0
    elif ha == 0 or hb == 0:
        nmi = 0.0
    else:
        nmi = max(0.0, mi) / ((ha + hb) / 2)
    purity = sum(max(c for (t, p), c in ct.items() if p == pp) for pp in b) / n
    return {"nmi": round(nmi, 3), "purity": round(purity, 3), "k_true": len(a), "k_predicted": len(b), "_raw": nmi}


def regex_leaks(text):
    """True if the text still holds an e-mail address or a telephone number in a common format."""
    t = text or ""
    return bool(EMAIL_RE.search(t)) or any(rx.search(t) for rx in PHONE_RES)


def pii_report(key, ans, ids):
    """Count messages whose cleaned text still holds personal data.
    contact = e-mail or phone found by pattern, or any string listed under key[id]["pii"] (phones, emails, account_nos ...)
    names   = any string listed under key[id]["pii"]["names"]
    Only ids where the answer has text_clean are checked."""
    checked = [i for i in ids if "text_clean" in ans[i]]
    if not checked:
        return None
    contact = names = 0
    for i in checked:
        t = ans[i]["text_clean"] or ""
        pii = key[i].get("pii", {}) or {}
        listed = [x for k, v in pii.items() if k != "names" for x in v]
        if regex_leaks(t) or any(x and x in t for x in listed):
            contact += 1
        if any(x and x in t for x in pii.get("names", [])):
            names += 1
    return {"checked": len(checked), "contact_leaks": contact, "name_leaks": names}


def score_items(key, ans, signals, composite_signals, group_field=None, strict=False):
    """Score sentiment, topics and signals for items keyed by id (events, documents, notes).

    key[id]: {"sentiment": ..., "signals": [...], "topic": ... (optional), <group_field>: ... (optional), "pii": {...} (optional)}
    ans[id]: {"sentiment": ..., "signals": [...], "topic": ..., "text_clean": ... (optional)}
    composite = mean(sentiment macro-F1, topic NMI, mean F1 of composite_signals): the number the marking bands use.
    """
    n_missing = len([i for i in key if i not in ans]); missing_examples = [i for i in key if i not in ans][:10]
    if strict and n_missing:
        ans = dict(ans)              # marking mode: an item that is missing from the answer counts as wrong, not as skipped
        for i in key:
            if i not in ans:
                ans[i] = {"sentiment": "__missing__", "topic": "__missing__%s" % i, "signals": []}
    ids = [i for i in key if i in ans]
    r = {"scored": len(ids), "n_missing": n_missing, "missing_examples": missing_examples}
    if strict and n_missing:
        r["missing_counted_as_wrong"] = n_missing
    if not ids:
        return r
    parts = {}
    if all("sentiment" in key[i] and "sentiment" in ans[i] for i in ids):
        r["sentiment"] = sentiment_report([key[i]["sentiment"] for i in ids], [ans[i]["sentiment"] for i in ids])
        parts["sentiment"] = r["sentiment"]["_raw"]
        if group_field and all(group_field in key[i] for i in ids):
            groups = {}
            for g in sorted({key[i][group_field] for i in ids}):
                gi = [i for i in ids if key[i][group_field] == g]
                rep = sentiment_report([key[i]["sentiment"] for i in gi], [ans[i]["sentiment"] for i in gi])
                groups[g] = {"n": rep["n"], "accuracy": rep["accuracy"], "macro_f1": rep["macro_f1"]}
            r["sentiment_by_" + group_field] = groups
    if all("topic" in key[i] and "topic" in ans[i] for i in ids):
        r["topics"] = nmi_purity([key[i]["topic"] for i in ids], [ans[i]["topic"] for i in ids])
        parts["topics"] = r["topics"]["_raw"]
    if all("signals" in key[i] and "signals" in ans[i] for i in ids):
        r["signals"] = {}
        raw_f1 = {}
        for s in signals:
            tp = sum(s in key[i]["signals"] and s in ans[i]["signals"] for i in ids)
            fp = sum(s not in key[i]["signals"] and s in ans[i]["signals"] for i in ids)
            fn = sum(s in key[i]["signals"] and s not in ans[i]["signals"] for i in ids)
            r["signals"][s] = prf(tp, fp, fn)
            raw_f1[s] = f1_value(tp, fp, fn)
        unknown = sorted({s for i in ids for s in ans[i]["signals"]} - set(signals))
        if unknown:
            r["unknown_signals_ignored"] = unknown
        parts["signals"] = sum(raw_f1[s] for s in composite_signals) / len(composite_signals)
    wanted = ("sentiment", "topics", "signals")
    if strict:
        r["composite"] = round(sum(parts.get(p, 0.0) for p in wanted) / 3, 3)
        r["composite_missing_parts_scored_zero"] = [p for p in wanted if p not in parts]
    elif all(p in parts for p in wanted):
        r["composite"] = round(sum(parts[p] for p in wanted) / 3, 3)
    for k in ("sentiment", "topics"):
        if k in r:
            r[k].pop("_raw", None)
    r["composite_definition"] = "mean(sentiment macro-F1, topic NMI, mean F1 of " + " and ".join(composite_signals) + ")"
    pii = pii_report(key, ans, ids)
    if pii:
        r["personal_data"] = pii
    return r


def load_keyed(path, id_fields=("id",)):
    """Load a file into {id: record}. Accepts a JSON dict (optionally under "labels"), a JSON list of records, or JSON lines."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if path.endswith(".jsonl"):
        rows = [json.loads(line) for line in text.splitlines() if line.strip()]
    else:
        rows = json.loads(text)
        if isinstance(rows, dict):
            if isinstance(rows.get("labels"), dict):
                return rows["labels"]
            return rows
    out = {}
    for rec in rows:
        for f in id_fields:
            if f in rec:
                out[rec[f]] = rec
                break
        else:
            raise ValueError("record without any of the id fields %s: %s" % (list(id_fields), str(rec)[:80]))
    return out


def load_jsonl(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]
