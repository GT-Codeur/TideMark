import pathlib

import pytest

from tidemark_core.signals import detect
from tidemark_core.topics import RESIDUAL, assign, load_topics


@pytest.mark.parametrize("text, expected", [
    ("I am done, cancelling the service.", ["churn_risk"]),
    ("Give me one good reason not to leave for NorthPeak Telecom.", ["churn_risk"]),
    ("C'est mon dernier mois chez Skerrywick.", ["churn_risk"]),
    ("No plans to cancel, I just want it fixed.", []),                                   # negated
    ("I was thinking of cancelling but the credit sorted it out.", []),                  # past + resolved
    ("A friend left for NorthPeak Telecom but I am staying.", []),
    ("How do I switch to paper-free billing?", []),
    ("I will take this to the ombudsman.", ["escalation"]),
    ("C'est la troisième fois que je vous contacte, faites remonter le dossier.", ["escalation"]),
    ("No need to escalate, the agent handled it.", []),
    ("I do not want a manager, just an answer.", []),
    ("Internet is down again, third time this week.", ["outage_report"]),               # not escalation
    ("Aucune connexion depuis hier soir et le routeur clignote en rouge.", ["outage_report"]),
    ("I was charged twice for March and nobody can explain why.", ["billing_dispute"]),
    ("Je conteste les frais de retard, mon paiement est arrivé à temps.", ["billing_dispute"]),
    ("My bill is much higher than last month with no explanation.", ["billing_dispute"]),  # not churn
    ("Thanks for the quick refund, the credit is on my account.", []),
])
def test_signal_rules(text, expected):
    assert detect(text) == expected


MODEL = pathlib.Path("tidemark_core/models/topics_v1.json")


@pytest.mark.skipif(not MODEL.exists(), reason="run nlp/topics.py --export first")
def test_topic_assignment_and_residual():
    model = load_topics(MODEL)
    assert len(model["topics"]) == 10 and model["names"][0] == "outage_reports"
    assert model["names"][assign(model, "The technician did not show up for the installation window")[0]] \
        == "technician_and_installation"
    assert model["names"][assign(model, "Le technicien ne s'est pas présenté au rendez-vous d'installation")[0]] \
        == "technician_and_installation"                                     # same topic in French
    assert assign(model, "ok")[0] == RESIDUAL
