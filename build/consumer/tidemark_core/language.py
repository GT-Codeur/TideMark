"""Flag the language of a message: 'fr' or 'en' (the bilingual twist).

A light stop-word vote, no library, so it runs in the Lambda. Call it on text
whose personal data is already removed: French messages often end with an
English contact tail ("Reach me at [PHONE]") that would otherwise tip the vote.
"""
import re

from tidemark_core.clean import fold

# contact phrases the pack writes in English even in French messages
_CONTACT_TAIL = re.compile(
    r"(reach me at|call me on|my number is|contact|write to|account|this is|regards|"
    r"my account number is)\s*(\[[A-Z]+\]\.?\s*)+", re.IGNORECASE)
_PLACEHOLDER = re.compile(r"\[[A-Z]+\]")
_TOKEN = re.compile(r"[a-z']+")

FR = {"je", "j", "mon", "ma", "mes", "le", "la", "les", "un", "une", "des", "du", "de", "est", "pas",
      "pour", "avec", "sur", "depuis", "et", "que", "qui", "il", "elle", "nous", "vous", "votre",
      "vos", "ne", "plus", "tres", "bonjour", "merci", "allo", "facture", "forfait", "panne",
      "connexion", "frais", "concernant", "au", "aux", "sujet", "ce", "cette", "c'est", "j'ai",
      "suis", "rendez", "technicien", "prix", "mois", "encore", "toujours", "personne", "fois",
      "bonsoir", "dans", "sa", "son", "ses", "peut", "on", "une", "mais", "rien", "aucun"}
EN = {"i", "my", "me", "the", "a", "an", "is", "are", "was", "not", "no", "for", "with", "on", "since",
      "and", "that", "it", "this", "you", "your", "we", "to", "of", "in", "have", "has", "bill",
      "plan", "outage", "internet", "hello", "hi", "thanks", "thank", "please", "again", "why",
      "what", "when", "can", "service", "price", "charged", "down", "working", "app"}


def detect(text):
    body = _PLACEHOLDER.sub(" ", _CONTACT_TAIL.sub(" ", text or ""))
    tokens = _TOKEN.findall(fold(body))
    fr = sum(t in FR for t in tokens) + 2 * len(re.findall(r"[éèêàçùâîôû]", body.lower()))
    en = sum(t in EN for t in tokens)
    return "fr" if fr > en else "en"
