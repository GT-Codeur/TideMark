"""Text normalisation shared by the Lambda and the analytics code.

normalize(text): the readable form kept in text_clean (before PII removal).
fold(text):      a lower-case, accent-free form used only by detectors and models.
"""
import re
import unicodedata

_CONTROL = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]")
_SPACES = re.compile(r"\s+")


def normalize(text):
    """Unicode NFC (é is one character), no control characters, single spaces."""
    text = unicodedata.normalize("NFC", text or "")
    text = _CONTROL.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


def fold(text):
    """Lower case and remove accents: 'Facturé' -> 'facture'. Never published."""
    decomposed = unicodedata.normalize("NFD", (text or "").lower())
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
