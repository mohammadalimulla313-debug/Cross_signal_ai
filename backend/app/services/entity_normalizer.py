"""Type-specific entity normalization and common-indicator classification."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Optional, Tuple
from urllib.parse import urlparse

from ..config import get_settings

URL_SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "t.ly", "is.gd", "rb.gy", "ow.ly",
    "cutt.ly", "shorturl.at", "wa.me", "rebrand.ly", "lnkd.in", "s.id",
    "unusa.id", "risu.io", "9qr.de", "app.link", "onelink.to",
}

COMMON_PUBLIC_BRANDS = {
    "usps", "irs", "amazon", "bank of america", "paypal", "netflix", "apple",
    "microsoft", "google", "fedex", "ups", "dhl", "chase", "wells fargo",
    "citibank", "citi", "walmart", "costco", "t-mobile", "at&t", "verizon",
    "whatsapp",
}

ORG_ALIASES = {
    "bofa": "Bank of America",
    "bank of america": "Bank of America",
    "u.s. postal service": "USPS",
    "united states postal service": "USPS",
    "usps": "USPS",
    "internal revenue service": "IRS",
    "irs": "IRS",
    "amazon.com": "Amazon",
    "amazon": "Amazon",
    "paypal": "PayPal",
    "wells fargo": "Wells Fargo",
    "citibank": "Citibank",
    "citi": "Citibank",
    "fedex": "FedEx",
    "ups": "UPS",
    "dhl": "DHL",
    "netflix": "Netflix",
    "apple": "Apple",
    "microsoft": "Microsoft",
    "google": "Google",
    "chase": "Chase",
    "jpmorgan chase": "Chase",
    "t-mobile": "T-Mobile",
    "walmart": "Walmart",
    "costco": "Costco",
    "whatsapp": "WhatsApp",
}

CURRENCY_SYMBOLS = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "₹": "INR",
}


def normalize_domain(raw_domain: str) -> Tuple[str, bool]:
    """Lowercase hostname and strip www. prefix. Returns (normalized, is_common_indicator)."""
    dom = (raw_domain or "").strip().lower().rstrip(".")
    dom = dom.replace("http://", "").replace("https://", "")
    dom = dom.split("/")[0].split("?")[0].split("#")[0]
    if ":" in dom and not re.match(r"^\d{1,3}(?:\.\d{1,3}){3}:\d+$", dom):
        dom = dom.split(":")[0]
    if dom.startswith("www."):
        dom = dom[4:]
    is_common = dom in URL_SHORTENERS
    return dom, is_common


def normalize_url(raw_url: str) -> Tuple[str, bool]:
    """Standardize URL scheme/host while preserving meaningful path & query."""
    cleaned = (raw_url or "").strip().rstrip(".,);!?'\"")
    if not cleaned:
        return "", False
    if not re.match(r"^https?://", cleaned, re.IGNORECASE):
        cleaned = f"http://{cleaned}"
    parsed = urlparse(cleaned)
    host, is_common = normalize_domain(parsed.hostname or "")
    try:
        port = parsed.port
    except ValueError:
        return "", False
    if port is not None:
        host += f":{port}"
    path = parsed.path
    if path == "/":
        path = ""
    norm = f"{parsed.scheme.lower()}://{host}{path}"
    if parsed.params:
        norm += f";{parsed.params}"
    if parsed.query:
        norm += f"?{parsed.query}"
    return norm, is_common


def normalize_email(raw_email: str) -> Tuple[str, bool]:
    cleaned = (raw_email or "").strip().lower().rstrip(".,);!?'\"")
    return cleaned, False


TOLL_FREE = ("800", "888", "877", "866", "855", "844", "833")
PHONE_PATTERN = (
    r"(?:(?:\+[1-9][0-9]{0,2}|\(\+?[1-9][0-9]?\)|0)[ \t.-]?|(?:91|1)[ \t-])?"
    r"(?:[0-9]{5}[ \t-][0-9]{5}|(?:\([0-9]{3}\)|[0-9]{3})[ \t.-]?[0-9]{3}[ \t.-]?[0-9]{4})"
)


def normalize_phone(raw_phone: str) -> Tuple[str, bool]:
    """Validate structure only. No inference of subscriber ownership or allocation."""
    raw = (raw_phone or "").strip()
    local_key = raw.startswith("local:")
    if local_key:
        raw = raw[6:]
    if not re.fullmatch(PHONE_PATTERN, raw):
        return "", False
    digits = re.sub(r"\D", "", raw)
    national = digits[-10:]
    prefix = digits[:-10]
    if len(set(national)) == 1 or national.startswith("00"):
        return "", False
    if prefix and prefix != "0":
        # Do not reinterpret an extra subscriber digit as part of a known code.
        if local_key or any(digits.startswith(cc) and prefix != cc for cc in ("91", "1")):
            return "", False
        if prefix == "91" and national[0] not in "6789":
            return "", False
        return "+" + digits, prefix == "1" and national.startswith(TOLL_FREE)
    if not local_key and get_settings().default_phone_region.strip().upper() == "IN":
        if national[0] not in "6789":
            return "", False
        return "+91" + national, False
    return "local:" + digits, national.startswith(TOLL_FREE)


def normalize_organisation(raw_org: str) -> Tuple[str, bool]:
    cleaned = re.sub(r"\s+", " ", (raw_org or "").strip())
    low = cleaned.lower()
    canonical = ORG_ALIASES.get(low, cleaned)
    is_common = canonical.lower() in COMMON_PUBLIC_BRANDS or low in COMMON_PUBLIC_BRANDS
    return canonical, is_common


def normalize_date(raw_date: str) -> Tuple[str, bool]:
    """Parse unambiguous dates to ISO YYYY-MM-DD; keep original text if ambiguous."""
    cleaned = re.sub(r"\s+", " ", (raw_date or "").strip())
    for fmt in (
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%d/%m/%Y",
        "%B %d, %Y",
        "%b %d, %Y",
        "%d %B %Y",
        "%d %b %Y",
    ):
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.strftime("%Y-%m-%d"), False
        except ValueError:
            continue
    return cleaned.lower(), False


def normalize_amount(raw_amount: str) -> Tuple[str, bool]:
    cleaned = re.sub(r"\s+", " ", (raw_amount or "").strip())
    currency = "USD"
    for sym, code in CURRENCY_SYMBOLS.items():
        if sym in cleaned:
            currency = code
            break
    for code in ("USD", "EUR", "GBP", "INR", "BTC", "ETH"):
        if code in cleaned.upper():
            currency = code
            break
    num_match = re.search(r"\d[\d,]*(?:\.\d{1,2})?", cleaned)
    if num_match:
        num = num_match.group(0).replace(",", "")
        return f"{currency} {num}", False
    return cleaned.upper(), False


def normalize_entity(entity_type: str, raw_value: str) -> Tuple[str, bool]:
    """Dispatch normalization strictly by entity_type (never merging distinct types)."""
    et = entity_type.lower()
    if et == "upi":
        return raw_value.strip().casefold(), False
    if et == "campaign_reference":
        return re.sub(r"\s*[-‐‑‒–—_/]\s*|\s+", "-", raw_value.strip()).upper(), False
    if et == "url":
        return normalize_url(raw_value)
    if et == "domain":
        return normalize_domain(raw_value)
    if et == "email":
        return normalize_email(raw_value)
    if et == "phone":
        return normalize_phone(raw_value)
    if et == "organisation":
        return normalize_organisation(raw_value)
    if et == "date":
        return normalize_date(raw_value)
    if et == "amount":
        return normalize_amount(raw_value)
    return raw_value.strip(), False


def parse_timestamp_safe(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    s = value.strip()
    for fmt in (
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
        "%m/%d/%Y, %H:%M:%S",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y",
    ):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
