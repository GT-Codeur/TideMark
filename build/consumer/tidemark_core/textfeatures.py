"""Text -> tokens for the models (R6 study). Pure Python: the Lambda and scikit-learn
use the very same functions, so exported models give identical predictions.

Settings compared in the R6 study:
  S1 words      lower-case, word unigrams (the naive baseline)
  S2 norm       + accent folding, placeholders removed, elongations reduced,
                  bilingual stop words removed, unigrams + bigrams
  S3 norm+map   S2 + bilingual term map (French business words -> one English term)
  S4 chars      S2 normalisation, character 3-5-grams inside word boundaries
  S5 map+chars  S3 word 1-2-grams + S4 character n-grams together
"""
import re

from tidemark_core.clean import fold

_PLACEHOLDER = re.compile(r"\[(EMAIL|PHONE|ACCOUNT|URL|NAME)\]")
_TOKEN = re.compile(r"[a-z0-9']+|[!?]+|[\U0001F300-\U0001FAFF\u2600-\u27BF]")
_ELONGATED = re.compile(r"(.)\1{2,}")
_CONTACT = re.compile(r"\b(reach me at|call me on|my number is|my account number is|contact|write to|"
                      r"regards|this is)\b", re.IGNORECASE)

STOP = set("""a an the and or of to in on at for from by with is are was were be been am i me my we our you
your it its this that these those there here as if so do does did have has had will would can could
just about re hello hi hey team good morning afternoon evening thanks thank please
le la les un une des du de et ou a au aux en dans par pour sur avec est sont etait je j me mon ma mes
nous vous votre vos il elle ce cette ces c qu que qui ne bonjour bonsoir salut allo merci svp equipe""".split())

# French business vocabulary -> the English term used for the same idea (topics, R8)
TERM_MAP = {
    "facture": "bill", "factures": "bill", "facturation": "billing", "facture'": "bill",
    "facturee": "charged", "facture2": "bill", "paiement": "payment", "frais": "fee", "prix": "price",
    "tarif": "price", "forfait": "plan", "abonnement": "subscription", "remboursement": "refund",
    "rembourse": "refund", "panne": "outage", "coupure": "outage", "connexion": "connection",
    "internet": "internet", "reseau": "network", "lent": "slow", "lente": "slow", "lenteur": "slow",
    "vitesse": "speed", "technicien": "technician", "rendez": "appointment", "routeur": "router",
    "modem": "router", "application": "app", "appli": "app", "compte": "account", "client": "customer",
    "service": "service", "annuler": "cancel", "resilier": "cancel", "resiliation": "cancel",
    "fournisseur": "provider", "plainte": "complaint", "responsable": "manager", "superviseur": "manager",
    "mois": "month", "encore": "again", "toujours": "still", "jamais": "never", "pas": "not",
    "aucun": "no", "rien": "nothing", "merveilleux": "great", "excellent": "great", "parfait": "great",
    "rapide": "fast", "probleme": "problem", "attente": "wait", "telephone": "phone", "courriel": "email",
    "promotion": "promotion", "augmentation": "increase", "hausse": "increase", "deux": "two", "fois": "times",
}

SETTINGS = ("S1", "S2", "S3", "S4", "S5")


def _base_tokens(text, setting):
    if setting == "S1":
        return re.findall(r"\w+", (text or "").lower())
    text = _CONTACT.sub(" ", _PLACEHOLDER.sub(" ", text or ""))
    text = _ELONGATED.sub(r"\1\1", fold(text))
    tokens = [t for t in _TOKEN.findall(text) if t not in STOP]
    if setting in ("S3", "S5"):
        tokens = [TERM_MAP.get(t, t) for t in tokens]
    return tokens


def _word_ngrams(tokens):
    return tokens + [a + " " + b for a, b in zip(tokens, tokens[1:])]


def _char_ngrams(tokens, low=3, high=5):
    grams = []
    for tok in tokens:
        padded = " " + tok + " "
        for n in range(low, high + 1):
            grams.extend(padded[i:i + n] for i in range(max(1, len(padded) - n + 1)))
    return grams


def analyze(text, setting):
    """The token list a model sees for one text under one R6 setting."""
    tokens = _base_tokens(text, setting)
    if setting == "S1":
        return tokens
    if setting in ("S2", "S3"):
        return _word_ngrams(tokens)
    if setting == "S4":
        return _char_ngrams(tokens)
    return _word_ngrams(tokens) + _char_ngrams(tokens)          # S5


# Topics describe WHAT the message is about. Greetings, subject-line boilerplate, signatures,
# hashtags and emotion words describe HOW it is written (emotion belongs to sentiment), so
# they are removed for topic modelling only.
TOPIC_STOP = set("""whom concern may regarding regardign reagrding about concernant sujet question re sent iphone
skerrywickcare skerrywick fail internet' really very frustrating unbelievable disappointed acceptable
expected better terrible awful scandaleuse inacceptable decu decue frustrant vraiment tres ok
afternoon bonne journee allo salut team equipe would like want need know""".split())


def topic_tokens(text):
    """Tokens for topic modelling: S3 unigrams (readable terms, both languages mapped),
    words only (no '?', no emoji), without TOPIC_STOP."""
    return [t for t in _base_tokens(text, "S3")
            if t not in TOPIC_STOP and (t.replace("'", "").isalpha() or t == "mbps") and len(t) > 1]
