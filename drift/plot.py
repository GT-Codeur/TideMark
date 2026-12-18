"""Plot drift statistics with thresholds and the planted dev events (R10 evidence).

  python3 drift/plot.py --out out/ --events data/labels/dev_drift_events.json
Reads out/drift_metrics.json and drift/thresholds.json -> eval/figures/drift_*.png
"""
import argparse
import json
import pathlib
import sys
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
PANELS = [("new_vocabulary", ""), ("sentiment_shift", "source:app_review"), ("topic_shift", ""),
          ("volume", ""), ("quality", ""), ("schema", "")]


def ts(s):
    return datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--events", required=True)
    a = ap.parse_args()
    metrics = json.load(open(pathlib.Path(a.out) / "drift_metrics.json"))
    thresholds = json.load(open(ROOT / "drift" / "thresholds.json"))
    planted = json.load(open(a.events))
    fig, axes = plt.subplots(len(PANELS), 1, figsize=(11, 2.0 * len(PANELS)), sharex=True)
    for ax, (kind, dim) in zip(axes, PANELS):
        pts = [(ts(m["window_end"]), m["value"]) for m in metrics if m["kind"] == kind and m["dimension"] == dim]
        if not pts:
            continue
        ax.plot([p[0] for p in pts], [p[1] for p in pts], lw=0.9, color="#4C78A8")
        thr = thresholds.get(f"{kind}:{dim.split(':')[0]}" if dim else kind)
        ax.axhline(thr, color="#E45756", ls="--", lw=1)
        if kind in ("volume", "sentiment_shift"):
            ax.axhline(-thr, color="#E45756", ls="--", lw=1)
        for e in planted:
            ax.axvspan(ts(e["start"]), ts(e["end"]), color="#F58518", alpha=0.18)
        ax.set_title(f"{kind} {dim}".strip() + f"   (threshold {thr})", fontsize=9, loc="left")
        ax.spines[["top", "right"]].set_visible(False)
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    fig.suptitle("Drift statistics, 12 h windows stepped hourly (orange = planted dev events, red = thresholds)",
                 fontsize=10)
    fig.tight_layout()
    out = ROOT / "eval" / "figures"
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / "drift_statistics.png", dpi=140)
    print("saved", out / "drift_statistics.png", file=sys.stdout)


if __name__ == "__main__":
    main()
