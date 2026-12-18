"""Business signals (R9): churn_risk, outage_report, billing_dispute, escalation.

Bilingual rules on the accent-folded text. Business rule 7: a negated or past mention
is NOT a signal, so every signal has "cue" patterns and "trap" patterns; a sentence that
matches a trap never counts, whatever cue it also contains. Patterns are short stems so
that small typos in the stream ("contactign", "thidr") still match.

    detect("I am done, cancelling the service.")  ->  ["churn_risk"]
"""
import re

from tidemark_core.clean import fold

RIVALS = r"(northpeak|brightline|corvane|loonwave|halden)"

CUES = {
    "churn_risk": [
        r"cancel+(ing|ling)? (the|my) (service|contract)", r"will cancel", r"i am done",
        r"switch\w* to " + RIVALS, r"not to leave", r"\bleav\w* for " + RIVALS, r"my last month with",
        r"resilier", r"resili\w+ mon", r"annuler mon (contrat|abonnement)", r"dernier mois chez",
        r"(je )?passe chez " + RIVALS, r"changer de fournisseur", r"quitter skerrywick",
    ],
    "escalation": [
        r"ombuds", r"speak to a manager", r"\bsupervisor", r"escalat", r"complaint with the ccts",
        r"\bccts\b", r"formal complaint", r"plainte", r"cprst|pcrst", r"faites remonter",
        r"troisieme fois que je vous contacte", r"third time i am contact", r"responsable", r"superviseur",
        r"mediateur",
    ],
    "outage_report": [
        r"internet is down", r"connection is down", r"disconnects every", r"without service",
        r"whether \w+ is being \w+ in my area", r"bricked", r"stuck on boot", r"panne de service", r"is down again", r"\bdown again",
        r"keeps dropping", r"dropped again", r"stopped working", r"no service", r"no connection",
        r"not working", r"no internet", r"blinking red|flashing red", r"\ben panne", r"aucune connexion",
        r"connexion coupe", r"coupure", r"clignote en rouge", r"plus d'internet", r"ne fonctionne (plus|pas)",
        r"retablissement du service", r"restoration of service", r"service (is )?restored in my area",
    ],
    "billing_dispute": [
        r"charged twice", r"direct debit twice", r"debited twice", r"late fee", r"\bdispute", r"overcharg",
        r"much higher than la\w* mo\w*", r"wrong (amount|charge)", r"never agreed to", r"rental i never",
        r"n'ai jamais accepte", r"refund (the|my) ", r"money back",
        r"facture deux fois", r"factur\w* deux fois", r"frais de retard", r"je conteste",
        r"beaucoup plus elevee", r"preleve\w* deux fois", r"rembourse\w* (le|la|mon|ma)",
    ],
}
TRAPS = {
    "churn_risk": [
        r"no plans to cancel", r"not (planning|going) to (cancel|leave)", r"thinking of cancel+ing but",
        r"friend left for", r"\bi am staying", r"switch to paper", r"pas l'intention de (resilier|partir)",
        r"je reste", r"pensais (resilier|partir)",
    ],
    "escalation": [
        r"do not want a manager", r"don't want a manager", r"no need to escalate", r"last time i asked for a manager",
        r"pas besoin (de|d')", r"pas besoin d'un responsable",
    ],
    "outage_report": [
        r"was down .* (works|working) now", r"back up", r"restored quickly", r"no more disconnects",
        r"(est|a ete) retabli", r"fonctionne (a nouveau|maintenant)",
    ],
    "billing_dispute": [
        r"refund (was )?received", r"credit is on my account", r"merci pour le remboursement",
        r"thanks for the quick refund", r"le credit est sur mon compte",
    ],
}
SIGNALS = tuple(CUES)
_CUES = {s: [re.compile(p) for p in ps] for s, ps in CUES.items()}
_TRAPS = {s: [re.compile(p) for p in ps] for s, ps in TRAPS.items()}
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n")


def detect(text):
    found = []
    sentences = [s for s in _SENTENCE.split(fold(text or "")) if s.strip()]
    for signal in SIGNALS:
        for sentence in sentences:
            if any(t.search(sentence) for t in _TRAPS[signal]):
                continue
            if any(c.search(sentence) for c in _CUES[signal]):
                found.append(signal)
                break
    return found
