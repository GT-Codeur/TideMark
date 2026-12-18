"""Score one cleaned message: sentiment, topic, signals. Pure Python, models loaded once.

Used by the consumer Lambda (process_event) and by analyze_stream.py, so the scores in
the lakehouse and in results.json come from the same code and the same model files.
"""
import pathlib

from tidemark_core import sentiment_linear, signals, topics

MODELS = pathlib.Path(__file__).resolve().parent / "models"
_cache = {}


def models(directory=MODELS):
    key = str(directory)
    if key not in _cache:
        d = pathlib.Path(directory)
        _cache[key] = (sentiment_linear.load_model(d / "sentiment_v1.json"), topics.load_topics(d / "topics_v1.json"))
    return _cache[key]


def model_version(directory=MODELS):
    sent, top = models(directory)
    return f"{sent['version']}+{top['version']}+signals_v1"


def score(text_clean, rating=None, directory=MODELS):
    sent, top = models(directory)
    topic, similarity = topics.assign(top, text_clean)
    return {"sentiment": sentiment_linear.predict(sent, text_clean, rating),
            "topic": topic,
            "topic_name": top["names"][topic] if topic >= 0 else "residual",
            "topic_similarity": similarity,
            "signals": signals.detect(text_clean),
            "model_version": model_version(directory)}
