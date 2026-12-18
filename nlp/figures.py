"""Figures for the report (R6 and R7): eval/figures/*.png

  python3 nlp/figures.py
"""
import json
import pathlib
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

r6 = json.load(open(ROOT / "eval" / "r6_study.json"))["results"]
names = [r["setting"] for r in r6]
fig, axes = plt.subplots(1, 3, figsize=(12, 3.6))
for ax, key, title in zip(axes, ("sentiment_macro_f1_mean", "topic_npmi", "language_separation"),
                          ("Sentiment macro-F1 (5-fold CV)", "Topic coherence (NPMI, K=8)",
                           "Language separation (lower = better)")):
    ax.bar(names, [r[key] for r in r6], color="#4C78A8",
           yerr=[r["sentiment_macro_f1_std"] for r in r6] if key.startswith("sentiment") else None, capsize=3)
    ax.set_title(title, fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
axes[0].set_ylim(0.8, 1.0)
fig.suptitle("R6 text-processing study (S1 words, S2 normalised, S3 +bilingual map, S4 characters, S5 S3+S4)",
             fontsize=10)
fig.tight_layout()
fig.savefig(OUT / "r6_study.png", dpi=150)

s = json.load(open(ROOT / "eval" / "sentiment.json"))["holdout"]
fig, ax = plt.subplots(figsize=(7, 3.6))
groups = ["overall"] + [f"src:{g}" for g in s[1]["by_source"]] + [f"lang:{g}" for g in s[1]["by_language"]]
for k, res in enumerate(s):
    vals = [res["macro_f1"]] + [v["macro_f1"] for v in res["by_source"].values()] + \
           [v["macro_f1"] for v in res["by_language"].values()]
    ax.bar([i + k * 0.4 for i in range(len(groups))], vals, width=0.4, label=res["model"])
ax.set_xticks([i + 0.2 for i in range(len(groups))], groups, rotation=30, ha="right", fontsize=8)
ax.set_ylabel("macro-F1 (hold-out, 200 events)")
ax.set_ylim(0, 1.05)
ax.set_title("Sentiment on the hold-out", fontsize=10, pad=24)
ax.legend(fontsize=8, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(OUT / "sentiment_holdout.png", dpi=150)
k = ROOT / "eval" / "topics_k.json"
if k.exists():
    rows = json.load(open(k))["rows"]
    ks = [r["k"] for r in rows]
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.4))
    for ax, key, title in zip(axes, ("npmi", "stability", "reconstruction_error"),
                              ("Coherence (NPMI), higher = better", "Stability (Jaccard, 5 bootstraps)",
                               "Reconstruction error")):
        ax.plot(ks, [r[key] for r in rows], marker="o", color="#4C78A8")
        ax.axvline(10, color="#E45756", linestyle="--", linewidth=1)
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("K")
        ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle("Choosing K for NMF on dev days 1-7 (chosen K = 10, dashed)", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "topics_k.png", dpi=150)
print("saved", *sorted(p.name for p in OUT.glob("*.png")), file=sys.stdout)
