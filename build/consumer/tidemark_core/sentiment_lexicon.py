"""Sentiment baseline (R7): bilingual word lists + negation + rating rule. No training.

Rule order: (1) a star rating, when present, decides (1-2 negative, 3 neutral,
4-5 positive); (2) otherwise count positive and negative words on the accent-folded
text, flipping a word that follows a negation within 3 tokens; (3) no clear signal or
a plain question -> neutral.
"""
import re

from tidemark_core.clean import fold

POSITIVE = set("""great good excellent love amazing perfect fast stable smooth smoothly happy thanks thank
works working fixed resolved solved easy clean helpful quick quickly appreciate awesome best
merci parfait excellent rapide stable fonctionne marche regle resolu facile content contente
satisfait satisfaite super genial bravo efficace""".split())
NEGATIVE = set("""down outage slow worst terrible awful bad horrible useless unacceptable ridiculous angry
furious frustrated disappointed crash crashes crashing broken fail fails failed failing never
overcharged charged twice wrong error drops dropping lag lagging unstable cancel leave leaving
waste nobody again still complaint refund problem issue stopped
panne lent lente lenteur inacceptable nul nulle decu decue frustre fache plainte probleme
coupure coupe instable plante bug erreur jamais toujours encore annuler resilier personne""".split())
NEGATORS = {"not", "no", "never", "dont", "don't", "isn't", "wasn't", "pas", "plus", "jamais", "aucun", "sans"}
_TOKEN = re.compile(r"[a-z']+")


def predict(text, rating=None):
    if isinstance(rating, int) and 1 <= rating <= 5:
        return "negative" if rating <= 2 else "neutral" if rating == 3 else "positive"
    tokens = _TOKEN.findall(fold(re.sub(r"\[[A-Z]+\]", " ", text or "")))
    score, flip_until = 0, -1
    for i, tok in enumerate(tokens):
        if tok in NEGATORS:
            flip_until = i + 3
            continue
        polarity = (tok in POSITIVE) - (tok in NEGATIVE)
        score += -polarity if i <= flip_until else polarity
    if score > 0:
        return "positive"
    if score < 0:
        return "negative"
    return "neutral"
