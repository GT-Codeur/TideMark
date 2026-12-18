"""Shared helpers for the NLP study: labelled data, the frozen split, TF-IDF per setting."""
import json
import pathlib

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import train_test_split

from tidemark_core.ledger import Ledger
from tidemark_core.textfeatures import analyze

ROOT = pathlib.Path(__file__).resolve().parents[1]
SEED = 42
CLASSES = ["negative", "neutral", "positive"]
SIGNALS = ["churn_risk", "outage_report", "billing_dispute", "escalation"]


def data_paths(data_dir):
    d = pathlib.Path(data_dir)
    return d / "stream" / "events_dev.jsonl", d / "labels" / "dev_labels.json"


def labelled_examples(data_dir):
    """One row per labelled event, with the LATEST cleaned text (labels describe it)."""
    stream, labels_path = data_paths(data_dir)
    events = Ledger.from_file(stream).events()
    labels = json.load(open(labels_path, encoding="utf-8"))
    rows = []
    for event_id, lab in sorted(labels.items()):
        ev = events[event_id]
        rows.append({"event_id": event_id, "text": ev["text_clean"], "source": ev["source"],
                     "language": ev["language"], "rating": ev.get("rating"),
                     "sentiment": lab["sentiment"], "signals": lab["signals"], "edited": ev["edited"]})
    return rows, events


def frozen_split(rows, path=ROOT / "eval" / "split.json"):
    """75 % train / 25 % hold-out, stratified by sentiment, seed 42. Saved once, reused always."""
    path = pathlib.Path(path)
    if path.exists():
        split = json.load(open(path))
    else:
        ids = [r["event_id"] for r in rows]
        y = [r["sentiment"] for r in rows]
        train, test = train_test_split(ids, test_size=0.25, stratify=y, random_state=SEED)
        split = {"seed": SEED, "train": sorted(train), "holdout": sorted(test)}
        path.parent.mkdir(exist_ok=True)
        json.dump(split, open(path, "w"), indent=1)
    by_id = {r["event_id"]: r for r in rows}
    return [by_id[i] for i in split["train"]], [by_id[i] for i in split["holdout"]]


def vectorizer(setting, **kw):
    return TfidfVectorizer(analyzer=lambda t: analyze(t, setting), sublinear_tf=True,
                           min_df=kw.pop("min_df", 2), **kw)
