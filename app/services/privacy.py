import re
import unicodedata

LINK = re.compile(r"(?:\b[a-z][a-z0-9+.-]{1,15}://|\bwww\.)[^\s<>]+", re.I)
ADDRESS = re.compile(r"[\w.+%/-]+@[\w.-]+", re.UNICODE)
PHONE_OR_NUMBER = re.compile(r"(?<!\w)(?:\+?\d[\d .()/-]{5,24}\d|\d{3,})(?!\w)")
SECRET = re.compile(
    r"\b((?:bank\s+)?password|passcode|(?:upi\s*)?pin|otp|cvv|verification\s+code)"
    r"\s*(?:is\s+|[:=]\s*|\s+)([\w!@#$%&*+.-]{3,})",
    re.I,
)
BARE_DOMAIN = re.compile(r"\b(?:[\w-]+\.)+[a-z]{2,}(?:[^\s<>]*)", re.I)
NONDISPLAY = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def normalized(text):
    text = unicodedata.normalize("NFKC", text)
    return NONDISPLAY.sub(" ", "".join(char for char in text if unicodedata.category(char) != "Cf"))


def sanitize(text):
    """Mask common credentials, contact information and identifiers."""
    text = normalized(text)
    text = SECRET.sub(r"\1 [redacted]", text)
    text = LINK.sub("[link]", text)
    text = ADDRESS.sub("[address]", text)
    text = BARE_DOMAIN.sub("[domain]", text)
    return PHONE_OR_NUMBER.sub("[number]", text)


def model_text(text):
    text = sanitize(text).casefold()
    return " ".join(text.split())
