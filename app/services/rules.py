import re

from .privacy import LINK
from .url_features import lexical_features

# Weights are review-priority points. Patterns use English wording.
COMMON = (
    (
        "Credential request",
        r"\b(?:share|enter|submit|send|provide|confirm|verify)\b.{0,38}\b(?:otp|password|upi pin|cvv|passcode)\b",
        46,
        "The message appears to request a secret code or credential.",
    ),
    (
        "Time pressure",
        r"\b(?:urgent|immediately|last chance|final notice|within \d+ hours?|act now|today only)\b",
        18,
        "A deadline can make it harder to verify the request before responding.",
    ),
    (
        "Service threat",
        r"\b(?:suspended|blocked|deactivated|disconnect(?:ed|ion)?|locked|suspension)\b",
        24,
        "The message describes loss of an account or service.",
    ),
    (
        "Guaranteed reward",
        r"\b(?:guaranteed returns?|won a prize|claim your (?:prize|reward)|double your money)\b",
        31,
        "A guaranteed return or unsolicited reward is described.",
    ),
)
BY_SCANNER = {
    "job": (
        (
            "Recruitment fee",
            r"\b(?:registration|training|placement|recruitment|onboarding|interview|processing|refundable)\s+(?:fee|deposit|charge)\b",
            56,
            "A fee or deposit appears to be tied to the recruitment process.",
        ),
        (
            "Unusual hiring process",
            r"\b(?:no interview|no screening|instant hiring|guaranteed job|direct joining)\b",
            27,
            "The message describes an unusually abbreviated or guaranteed hiring process.",
        ),
        (
            "Early identity request",
            r"\b(?:send|share|upload)\b.{0,38}\b(?:aadhaar|aadhar|pan card|passport|bank details)\b",
            38,
            "Identity or bank documents appear to be requested.",
        ),
        (
            "Pay promise",
            r"\b(?:guaranteed daily (?:pay|payout)|easy money|earn .{0,22}(?:per hour|per day).{0,40}no experience)\b",
            29,
            "Unusually strong earnings promises warrant independent verification.",
        ),
    ),
    "upi": (
        (
            "Payment to receive money",
            r"\b(?:refund|cashback|receive|credit|reward)\b.{0,65}\b(?:upi pin|scan (?:the |this )?qr|approve|collect request)\b|\b(?:scan (?:the |this )?qr|approve)\b.{0,65}\b(?:refund|cashback|receive|credit|reward)\b",
            63,
            "The message links incoming funds to an action that could authorize an outgoing payment.",
        ),
        (
            "Collect request",
            r"\b(?:collect request|request to pay|payment request|approve payment)\b",
            28,
            "Review the payment direction and recipient inside your UPI app.",
        ),
        (
            "Advance payment",
            r"\b(?:advance payment|pay first|verification fee|refundable deposit)\b",
            40,
            "The message describes an upfront payment.",
        ),
        (
            "Screenshot as confirmation",
            r"\b(?:payment screenshot|proof of payment|transaction screenshot)\b",
            27,
            "Check your own payment app or account before relying on a screenshot.",
        ),
        (
            "Unverified support",
            r"\b(?:customer care|helpline|support number)\b",
            13,
            "Verify support details using the provider’s official app or website.",
        ),
    ),
    "email": (
        (
            "Login instruction",
            r"\b(?:sign in|log in|verify (?:your )?account|reset (?:your )?password)\b",
            28,
            "An account action is requested. Navigate to the service independently.",
        ),
        (
            "Requested payment",
            r"\b(?:wire transfer|revised bank details|pay this invoice|payment instructions)\b",
            32,
            "Confirm payment instructions through a known channel.",
        ),
    ),
}
CATEGORIES = {
    "Recruitment fraud": r"\b(?:interview|job offer|recruitment|hiring|onboarding|placement)\b",
    "Banking fraud": r"\b(?:kyc|bank account|netbanking|debit card)\b",
    "UPI fraud": r"\b(?:upi|cashback|collect request|qr code|refund)\b",
    "Phishing": r"\b(?:password|verify your account|login details|sign in)\b",
    "Investment fraud": r"\b(?:investment|guaranteed return|trading|stock tip|crypto)\b",
    "Lottery fraud": r"\b(?:lottery|jackpot|prize|sweepstakes)\b",
    "Courier fraud": r"\b(?:parcel|courier|redelivery|customs fee|shipment|postal)\b",
    "Shopping fraud": r"\b(?:order confirmation|online shop|seller|marketplace|purchase)\b",
    "Government impersonation": r"\b(?:police|income tax|government authority|arrest warrant)\b",
    "Utility impersonation": r"\b(?:electricity|power bill|utility bill)\b",
    "Loan fraud": r"\b(?:loans?|pre.approved credit|processing fee for credit)\b",
    "Customer support impersonation": r"\b(?:customer support|customer care|helpline)\b",
    "Account suspension": r"\b(?:account suspended|account locked|account blocked)\b",
}

ADVICE = {
    "job": "Find the role on the employer’s own careers page and confirm it through official HR.",
    "message": "Contact the organization through a number or app you already trust.",
    "email": "Verify the sender and any payment instructions through an independently known channel.",
    "upi": "Open your payment app directly and review the request. Keep your UPI PIN and OTP private.",
    "url": "Open the organization’s known official website directly or use its official app.",
    "auto": "Verify the request through an independent channel. Try a dedicated scanner for more context.",
}


def indicator(name, points, detail):
    return {"name": name, "points": points, "detail": detail}


def url_indicators(value):
    features = lexical_features(value)
    checks = (
        ("IP address as host", 1, 31, "The URL uses a numeric address in place of a domain name."),
        (
            "Punycode or Unicode host",
            1,
            26,
            "The domain uses an encoded international name. Check for lookalike characters.",
        ),
        (
            "User information before host",
            1,
            42,
            "Text before the @ character can disguise the actual destination.",
        ),
        (
            "Hostname levels above base",
            3,
            20,
            "Several subdomain levels can obscure the destination domain.",
        ),
        ("Credential-related words", 2, 25, "Several credential-related words appear in the URL."),
        ("Encoded characters", 3, 19, "Several percent-encoded characters make the URL harder to read."),
        ("URL length", 140, 14, "A long URL may hide the relevant destination or path."),
        ("Custom port", 1, 14, "The URL specifies a nonstandard web port."),
    )
    return [
        indicator(name, points, detail)
        for name, limit, points, detail in checks
        if features[name] >= limit
    ]


def text_indicators(kind, text, fields):
    patterns = COMMON + BY_SCANNER.get(kind, ())
    hits = [
        indicator(name, points, detail)
        for name, pattern, points, detail in patterns
        if re.search(pattern, text, re.I | re.S)
    ]
    if LINK.search(text):
        hits.append(
            indicator(
                "Embedded link", 11, "Verify the destination using an independently known address."
            )
        )
    if kind == "job":
        if not fields.get("company"):
            hits.append(
                indicator(
                    "Company missing", 8, "No company name was supplied for independent verification."
                )
            )
        sender = fields.get("recruitment_email", "")
        if sender.lower().endswith(("@gmail.com", "@outlook.com", "@yahoo.com")):
            hits.append(
                indicator(
                    "Consumer email provider",
                    12,
                    "Verify whether the recruiter is authorized by the employer.",
                )
            )
    if kind == "email":
        sender = fields.get("sender", "")
        reply = fields.get("reply_to", "")
        if (
            sender
            and reply
            and sender.rpartition("@")[2].casefold() != reply.rpartition("@")[2].casefold()
        ):
            hits.append(
                indicator(
                    "Sender and reply-to differ", 24, "Replies go to a different domain from the sender."
                )
            )
        header = fields.get("headers", "")
        if re.search(r"\b(?:spf|dkim|dmarc)\s*=\s*(?:fail|softfail)\b", header, re.I):
            hits.append(
                indicator(
                    "Authentication failure in supplied headers",
                    24,
                    "The supplied header text records a failed email authentication check.",
                )
            )
        display_name = sender.split("<", 1)[0] if "<" in sender else ""
        if display_name and re.search(r"\b(?:bank|support|security|government)\b", display_name, re.I):
            hits.append(
                indicator(
                    "Authority in display name",
                    11,
                    "A display name can be chosen by the sender. Verify the underlying address.",
                )
            )
    return hits


def category(text, kind, score, spam=False):
    if score < 30 and not spam:
        return "Unknown / uncertain"
    matched = [name for name, pattern in CATEGORIES.items() if re.search(pattern, text, re.I)]
    preferred = {"job": "Recruitment fraud", "upi": "UPI fraud", "email": "Phishing", "url": "Phishing"}
    if kind in preferred and score >= 50:
        return preferred[kind]
    if len(matched) == 1:
        return matched[0]
    if spam and not matched:
        return "Possible spam"
    return "Unknown / uncertain" if len(matched) > 1 else "Other suspicious message"
