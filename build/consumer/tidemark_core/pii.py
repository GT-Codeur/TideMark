"""Business rule 6: remove personal data before anything is published.

redact(text) -> (text_clean, found)   found = sorted list of the kinds removed
Kinds: EMAIL, URL, ACCOUNT, PHONE, NAME. Order matters: e-mails first (they hold
names and digits), then URLs, account numbers, phone numbers, and names last.
"""
import re

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
ACCOUNT_RE = re.compile(r"\bSB[-\s]?\d{7}\b", re.IGNORECASE)
PHONE_RES = (
    # 416-628-7971, (647) 660 9168, +1 905.257.2966, 4166287971
    re.compile(r"(?<![\d+])(?:\+?\d{1,2}[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)"),
    # international forms such as +44 20 7946 0958
    re.compile(r"(?<![\d+])\+\d{1,3}[\s.-]?\d{2,4}[\s.-]?\d{3,4}[\s.-]?\d{3,4}(?!\d)"),
)
NAME = r"([A-Z][A-Za-zÀ-ÿ'’-]+)"
# phrases after which the text gives a first and last name
SIGNATURE_RES = (
    re.compile(r"(?i:This is|My name is|C'est|Ici|Je m'appelle|Regards,|Best,|Thanks,|Thank you,|"
               r"Merci,|Cordialement,|Sincerely,|Cheers,)\s+" + NAME + r"\s+" + NAME),
    re.compile(r"(?:^|\s)[-–—]\s*" + NAME + r"\s+" + NAME),
)
_PLACEHOLDER_RUN = re.compile(r"\[NAME\](?:\s+\[NAME\])+")


def _names_from_email(address):
    local = address.split("@", 1)[0]
    return [p for p in re.split(r"[._+\-\d]+", local) if len(p) >= 2 and p.isalpha()]


def redact(text):
    found = set()
    names = set()
    for address in EMAIL_RE.findall(text):
        names.update(_names_from_email(address))
    for rx in SIGNATURE_RES:
        for first, last in rx.findall(text):
            # real names are Title Case; "THIS IS NOT FIXED" must not make "NOT" a name
            names.update(n for n in (first, last) if not n.isupper())

    def sub(rx, label, s):
        new, n = rx.subn(label, s)
        if n:
            found.add(label.strip("[]"))
        return new

    text = sub(EMAIL_RE, "[EMAIL]", text)
    text = sub(URL_RE, "[URL]", text)
    text = sub(ACCOUNT_RE, "[ACCOUNT]", text)
    for rx in PHONE_RES:
        text = sub(rx, "[PHONE]", text)
    for name in sorted(names, key=len, reverse=True):
        text = sub(re.compile(r"(?<![\w\[])" + re.escape(name) + r"(?![\w\]])", re.IGNORECASE), "[NAME]", text)
    text = _PLACEHOLDER_RUN.sub("[NAME]", text)
    return text, sorted(found)
