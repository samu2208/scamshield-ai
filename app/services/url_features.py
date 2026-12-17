import ipaddress
import re
from urllib.parse import urlsplit

HOST = re.compile(
    r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$"
)
TOKENS = re.compile(
    r"(?<![a-z])(?:login|verify|account|password|secure|update|wallet|kyc)(?![a-z])", re.I
)
MULTIPART = {
    "co.in",
    "org.in",
    "net.in",
    "gov.in",
    "ac.in",
    "co.uk",
    "org.uk",
    "ac.uk",
    "com.au",
    "net.au",
    "com.br",
    "co.nz",
    "co.za",
    "co.jp",
    "com.sg",
    "com.cn",
}


def parse_url(value):
    if len(value) > 2048 or re.search(r"[\s\\\x00-\x1f\x7f]", value):
        raise ValueError("Enter an HTTP or HTTPS URL without spaces or backslashes.")
    if value.startswith("//"):
        value = "https:" + value
    elif "://" not in value:
        value = "https://" + value
    try:
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise ValueError
        if parts.port == 0:
            raise ValueError
        raw_host = parts.hostname.rstrip(".")
        try:
            ip = ipaddress.ip_address(raw_host)
        except ValueError:
            ip = None
        host = raw_host.encode("idna").decode("ascii").lower()
        if ip is None and not HOST.fullmatch(host):
            raise ValueError
    except (ValueError, UnicodeError):
        raise ValueError("Enter a valid HTTP or HTTPS URL with a hostname.") from None
    return parts, host, ip is not None


def group_domain(host):
    labels = host.split(".")
    suffix = ".".join(labels[-2:])
    return ".".join(labels[-3:]) if suffix in MULTIPART else suffix


def lexical_features(value):
    parts, host, is_ip = parse_url(value)
    return {
        "URL length": len(value),
        "Hostname length": len(host),
        "Hostname levels above base": 0 if is_ip else host.count(".") - group_domain(host).count("."),
        "IP address as host": int(is_ip),
        "Punycode or Unicode host": int(any(label.startswith("xn--") for label in host.split("."))),
        "Encoded characters": len(re.findall(r"%[\da-fA-F]{2}", value)),
        "Digit fraction": sum(char.isdigit() for char in value) / max(len(value), 1),
        "Hyphens in host": host.count("-"),
        "Path depth": len([part for part in parts.path.split("/") if part]),
        "Query separators": parts.query.count("&") + int(bool(parts.query)),
        "Credential-related words": len(TOKENS.findall(value)),
        "Unusual separators": sum(value.count(char) for char in "@!$+_,;"),
        "User information before host": int(parts.username is not None),
        "Custom port": int(parts.port not in {None, 80, 443}),
    }


def model_url_features(value):
    """Use hostname-only features so collection-specific URL formatting cannot dominate."""
    _, host, is_ip = parse_url(value)
    host = host.removeprefix("www.")
    return {
        "Hostname length": len(host),
        "Hostname levels above base": 0 if is_ip else host.count(".") - group_domain(host).count("."),
        "IP address as host": int(is_ip),
        "Punycode or Unicode host": int(any(label.startswith("xn--") for label in host.split("."))),
        "Hostname digit fraction": sum(char.isdigit() for char in host) / len(host),
        "Hyphens in host": host.count("-"),
        "Credential-related words in host": len(TOKENS.findall(host)),
        "Hostname longest label": max(map(len, host.split("."))),
    }
