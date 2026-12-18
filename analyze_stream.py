"""R12: analyse a stream file end to end and write results.json (+ drift_report.json).

  python3 analyze_stream.py --events data/stream/events_dev.jsonl --dev-labels data/labels/dev_labels.json --out out/
  python3 analyze_stream.py --events data/stream/events_dev.jsonl --dev-labels data/labels/dev_labels.json \
                            --apply data/stream/hidden_stream.jsonl --out out_hidden/

1. Business rules 1-5 on the dev stream (tidemark_core.ledger: same code as the Lambda).
2. Fit the models on DEV only: sentiment on the dev labels (latest text), topics on dev days 1-7.
   Nothing is ever fitted on the --apply file.
3. Score every non-erased event of the target stream (the --apply file if given, else --events)
   with the pure-Python scorers the Lambda uses -> results.json (events + quality report).
4. Drift detection over the target stream with dev days 1-7 as reference -> drift_report.json.
"""
import argparse
import json
import pathlib
import sys
import time
import warnings

warnings.filterwarnings("ignore", category=FutureWarning, module="sklearn")
ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from tidemark_core.ledger import Ledger  # noqa: E402
from tidemark_core.scoring import score  # noqa: E402

SENTIMENT_SETTING, SENTIMENT_C, TOPIC_K, SEED = "S2", 2.0, 10, 42
REFERENCE_END = "2026-03-08"            # dev days 1-7


def fit_models(dev_events, labels, models_dir):
    from sklearn.decomposition import NMF
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    from nlp.topics import NAMES_K10
    from tidemark_core.sentiment_linear import export_model, model_text
    from tidemark_core.textfeatures import analyze, topic_tokens
    from tidemark_core.topics import export_topics

    models_dir.mkdir(parents=True, exist_ok=True)
    rows = [(dev_events[i], lab["sentiment"]) for i, lab in sorted(labels.items()) if i in dev_events]
    pipe = Pipeline([("tfidf", TfidfVectorizer(analyzer=lambda t: analyze(t, SENTIMENT_SETTING),
                                               sublinear_tf=True, min_df=2)),
                     ("lr", LogisticRegression(class_weight="balanced", max_iter=3000, C=SENTIMENT_C))])
    pipe.fit([model_text(e["text_clean"], e.get("rating")) for e, _ in rows], [y for _, y in rows])
    export_model(pipe, SENTIMENT_SETTING, models_dir / "sentiment_v1.json", version="sentiment_v1")

    docs = [e["text_clean"] for e in dev_events.values() if e["event_time"] < REFERENCE_END]
    vec = TfidfVectorizer(analyzer=topic_tokens, sublinear_tf=True, min_df=5, max_df=0.4)
    nmf = NMF(n_components=TOPIC_K, init="nndsvda", random_state=SEED, max_iter=600).fit(vec.fit_transform(docs))
    export_topics(vec, nmf, models_dir / "topics_v1.json", version="topics_v1", docs=docs, names=NAMES_K10)
    return len(rows), len(docs)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--events", required=True, help="dev stream (used to fit, and scored if no --apply)")
    ap.add_argument("--dev-labels", required=True)
    ap.add_argument("--apply", help="stream to score with models fitted on dev (e.g. the hidden stream)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--late-labels", help="optional late_labels.jsonl for the concept-drift monitor (dev only)")
    a = ap.parse_args()
    started = time.time()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    dev = Ledger.from_file(a.events)
    dev_events = dev.events()
    labels = json.load(open(a.dev_labels, encoding="utf-8"))
    n_lab, n_ref = fit_models(dev_events, labels, out / "models")
    print(f"fitted on dev: sentiment on {n_lab} labels, topics on {n_ref} day 1-7 events -> {out / 'models'}")

    target = Ledger.from_file(a.apply) if a.apply else dev
    events = target.events()
    results = {}
    for event_id, ev in sorted(events.items()):
        s = score(ev["text_clean"], ev.get("rating"), directory=out / "models")
        results[event_id] = {"text_clean": ev["text_clean"], "sentiment": s["sentiment"], "topic": s["topic"],
                             "topic_name": s["topic_name"], "signals": s["signals"], "language": ev["language"],
                             "source": ev["source"], "event_time": ev["event_time"], "late": ev["is_late"],
                             "edited": ev["edited"], "model_version": s["model_version"]}
    quality = target.quality
    with open(out / "results.json", "w", encoding="utf-8") as fh:
        json.dump({"events": results, "quality": quality}, fh, ensure_ascii=False)
    print(f"scored {len(results)} events of {a.apply or a.events} -> {out / 'results.json'}")
    print("quality:", json.dumps(quality))

    from drift.detect import run_drift
    if a.apply:
        dev_results = {i: score(e["text_clean"], e.get("rating"), directory=out / "models") for i, e in dev_events.items()}
    else:
        dev_results = results
    report, all_series = run_drift(dev, target, dev_results, results)
    if a.late_labels:
        from drift.concept import concept_drift
        report["concept_drift"] = concept_drift(a.late_labels, {i: r["sentiment"] for i, r in dev_results.items()})
    with open(out / "drift_report.json", "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1, ensure_ascii=False)
    metrics = [{"window_end": h.strftime("%Y-%m-%dT%H:%M:%SZ"), "kind": k, "dimension": d, "value": round(v, 4)}
               for (k, d), pts in sorted(all_series.items()) for h, v, _ in pts]
    with open(out / "drift_metrics.json", "w", encoding="utf-8") as fh:
        json.dump(metrics, fh)
    for al in report["alerts"]:
        print(f"  ALERT {al['kind']:15s} {al.get('dimension', ''):20s} {al['detected_at']}  "
              f"value {al['value']} > {al['threshold']}")
    print(f"{len(report['alerts'])} drift alerts -> {out / 'drift_report.json'} (+ {len(metrics)} metric points)"
          f"   ({time.time() - started:.1f} s)")


if __name__ == "__main__":
    main()
