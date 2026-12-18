import pytest

from tidemark_core.language import detect


@pytest.mark.parametrize("text, lang", [
    ("J'ai été facturé deux fois pour mars et personne ne sait pourquoi.", "fr"),
    ("Le technicien ne s'est pas présenté au rendez-vous. Reach me at [PHONE].", "fr"),
    ("bonsoir, peut-on voir sa facture dans l'application?", "fr"),
    ("Internet is down again, third time this week. Write to [EMAIL].", "en"),
    ("HI, WHY WAS THE PROMOTIONAL RATE REMOVED?", "en"),
])
def test_detect(text, lang):
    assert detect(text) == lang
