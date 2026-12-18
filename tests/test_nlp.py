import json
import pathlib

import pytest

from tidemark_core import sentiment_lexicon
from tidemark_core.sentiment_linear import load_model, predict
from tidemark_core.textfeatures import analyze

MODEL = pathlib.Path("tidemark_core/models/sentiment_v1.json")


def test_settings_tokenise_as_documented():
    text = "J'ai été facturé deux fois!!! Reach me at [PHONE]."
    assert "facturé" in analyze(text, "S1")                       # S1 keeps accents and placeholders
    assert "facture" in analyze(text, "S2") and "phone" not in analyze(text, "S2")
    assert "bill" in analyze(text, "S3")                           # bilingual map
    assert " fa" in analyze(text, "S4")                            # character n-grams


@pytest.mark.parametrize("text, rating, expected", [
    ("Whatever the text says", 1, "negative"),
    ("Whatever the text says", 3, "neutral"),
    ("Whatever the text says", 5, "positive"),
    ("Internet is down again, terrible service.", None, "negative"),
    ("Le technicien était rapide, tout fonctionne, merci.", None, "positive"),
    ("It is not slow anymore.", None, "positive"),                # negation flips 'slow'
    ("When does my promotional rate end?", None, "neutral"),
])
def test_lexicon_baseline(text, rating, expected):
    assert sentiment_lexicon.predict(text, rating) == expected


@pytest.mark.skipif(not MODEL.exists(), reason="run nlp/sentiment.py first")
def test_exported_model_predicts_obvious_cases():
    model = load_model(MODEL)
    assert model["version"] == "sentiment_v1" and model["classes"] == ["negative", "neutral", "positive"]
    assert predict(model, "My internet is down again, third time this week. Unacceptable.") == "negative"
    assert predict(model, "Installation went smoothly and everything works, thanks!") == "positive"


DATA = pathlib.Path("data")


@pytest.mark.skipif(not (DATA / "dev_checks.json").exists(), reason="data pack not in data/")
def test_ledger_reproduces_dev_checks():
    from tidemark_core.ledger import Ledger
    led = Ledger.from_file(DATA / "stream" / "events_dev.jsonl")
    expected = json.load(open(DATA / "dev_checks.json"))
    assert {k: v for k, v in led.quality.items()} == {k: expected[k] for k in led.quality}
