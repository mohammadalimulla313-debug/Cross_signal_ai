"""NLP Entity Extraction with character offsets, method tracking, and normalization."""

from __future__ import annotations

import re
from bisect import bisect_left
from pathlib import Path
from threading import Lock
from ..config import get_settings
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from .entity_normalizer import ORG_ALIASES, PHONE_PATTERN, normalize_entity

# Optional spaCy model loading (never fails if model isn't downloaded)
_NER_LOCK = Lock()
_SPACY_NLP = None
_SPACY_CHECKED = False


def _get_spacy_nlp():
    global _SPACY_NLP, _SPACY_CHECKED
    with _NER_LOCK:
        if not _SPACY_CHECKED:
            try:
                import spacy
                local = get_settings().spacy_model_path
                _SPACY_NLP = spacy.load(Path(local) if local else "en_core_web_sm",
                                        exclude=["parser", "tagger", "lemmatizer", "attribute_ruler"])
            except Exception:
                _SPACY_NLP = None
            _SPACY_CHECKED = True
        return _SPACY_NLP


EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
URL_RE = re.compile(
    r"(?<![\w@.-])(?:https?://[^\s<>\"'“”‘’]+|"
    r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}"
    r"(?::\d{1,5})?(?![\w@-]|\.[\w-]|:\d)(?:[/?#][^\s<>\"'“”‘’]*)?)",
    re.I | re.ASCII,
)
UPI_RE = re.compile(r"(?<![\w.+-])[\w-]+(?:\.[\w-]+)*@[a-z][a-z0-9-]{1,30}(?![\w-]|\.\w)", re.I | re.ASCII)
PAYMENT_CUE = re.compile(
    r"\b(?:upi|vpa|pay(?:ment)?|transfer|remit|send money|beneficiary|payee|deposit|"
    r"merchant|collect request|bhejo|bhejna|bhejiye|bhugtaa?n|jamaa?|paying|paid|transferred)\b|"
    r"(?:यूपीआई|भुगतान|जमा|भेजें|भेजो|भेजना|पैसे|राशि|शुल्क)", re.I)
PHONE_RE = re.compile(r"(?<![\w+])" + PHONE_PATTERN + r"(?!\w)")
_NON_PHONE = (
    r"(?:otp|pin|passcode|password|authentication|verification|security|one[- ]time|"
    r"account|acct|a/c|transaction|txn|utr|reference|ref|campaign|application|order|"
    r"invoice|tracking|postal|postcode|zip|date|timestamp|amount|balance|rs|inr|usd|eur|gbp|rupees)"
)
_ID_BEFORE = re.compile(
    r"(?:\b" + _NON_PHONE + r"\b(?:[ \t]+(?:code|id|no|number|ref|is)){0,3}[.:#= \t-]*|"
    r"[₹$€£][ \t]*|(?:\b[0-9]+|\+)[ \t.-]+)$", re.I)
_ID_AFTER = re.compile(
    r"^(?:[ \t.-]+[0-9]|[ \t]*(?:is[ \t]+)?(?:your[ \t]+)?" + _NON_PHONE + r"\b)", re.I)
DATE_RE = re.compile(
    r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4}|"
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
    r"Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},?\s+\d{4})\b",
    re.IGNORECASE,
)
AMOUNT_RE = re.compile(
    r"(?:[$€£₹]\s?\d[\d,]*(?:\.\d{1,2})?|\b\d[\d,]*(?:\.\d{1,2})?\s?(?:USD|EUR|GBP|INR|BTC|ETH)\b)",
    re.IGNORECASE,
)

# Curated brand/org lexicon (conservative matching with word boundaries)
ORG_LEXICON_RE = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in sorted(ORG_ALIASES.keys(), key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)


def _excerpt(text: str, start: int, end: int, radius: int = 45) -> str:
    lo = max(0, start - radius)
    hi = min(len(text), end + radius)
    snippet = text[lo:hi].replace("\n", " ").strip()
    if lo > 0:
        snippet = "..." + snippet
    if hi < len(text):
        snippet = snippet + "..."
    return snippet


_REFERENCE = re.compile(
    r"(?<![a-z0-9_\u0900-\u0963])(?:(?P<label>ref(?:erence)?|file|incident|docket|consignment|manifest|slip|document|"
    r"संदर्भ|रेफरेंस|आवेदन संख्या|शिकायत संख्या|भुगतान संदर्भ|"
    r"(?:complaint|shipment|tracking|registration|enrolment|enrollment|clearance|dispatch)"
    r"[ \t]+(?:ref(?:erence)?|id|number|no|code)|"
    r"(?:application|payment|transaction|transfer|campaign|claim|case|ticket|booking)"
    r"[ \t]+(?:ref(?:erence)?|id|number|no|code))|"
    r"(?:quote|mention|use|cite|provide)(?!\s+(?:ref(?:erence)?|file|application|payment|case)\b))"
    r"(?![a-z0-9_])\.?(?:[ \t]+(?:ref(?:erence)?|id|number|no|is|marked)\b\.?)?[ \t]*[:#=]?[ \t]*#?[ \t]*"
    r"(?P<value>[a-z0-9]{2,24}(?:[ \t]*[-‐‑‒–—_/][ \t]*[a-z0-9]{2,12}){1,2}|"
    r"[a-z]{2,6}[ \t]+[0-9][a-z0-9]{1,9}(?:[ \t]+(?-i:[A-Z]{2,3})\b)?|[a-z0-9]{2,24})"
    r"(?![\w@/‐‑‒–—-]|\.[a-z0-9])", re.I | re.ASCII)
_EXCLUDED_CONTEXT = re.compile(
    r"\b(?:otp|pin|verification|verify|one[- ]time|passcode|password|authentication|auth|token|"
    r"postal|postcode|zip|branch|department|employee|form|tax|routing|sort|swift)"
    r"(?:\s+(?:code|id|number))?\s*[:#-]?\s*$", re.I)
_AUTH_SUFFIX = re.compile(
    r"\s+(?:(?:is|as)\s+)?(?:your\s+)?(?:otp|pin|passcode|verification code|one[- ]time code)\b", re.I)


def _valid_reference(raw: str) -> bool:
    value, _ = normalize_entity("campaign_reference", raw)
    compact = value.replace("-", "")
    if not 6 <= len(compact) <= 24 or len(set(compact)) < 4:
        return False
    if re.fullmatch(r"(?:[A-Z]{1,4}\d+|\d+[A-Z]{1,3}|[A-Z]\d[A-Z]\d[A-Z]\d|"
                    r"[A-Z]{1,2}\d[A-Z\d]?\d[A-Z]{2}|\d{8}T\d{6}Z?)", compact):
        return False
    if re.match(r"^(?:REF|CASE|FILE|FORM|TEST|CODE|TEMP|DEPT|OTP|PIN|ISO|USD|EUR|GBP|INR)\d", compact):
        return False
    if compact.isalpha():
        # Alphabetic identifiers need a short consonant acronym component.
        return any(re.fullmatch(r"[B-DF-HJ-NP-TV-Z]{2,4}", part) for part in value.split("-"))
    return sum(c.isalpha() for c in compact) >= 2 and not re.search(r"\d{7}", compact)


def extract_entities_from_text(text: str) -> List[Dict[str, Any]]:
    """Extract contacts, infrastructure, payment handles and references with offsets."""
    if not text:
        return []

    found: List[Dict[str, Any]] = []
    seen_keys: set[Tuple[str, str, int]] = set()

    def add_hit(
        entity_type: str,
        original: str,
        start: int,
        end: int,
        method: str,
        confidence: Optional[float],
    ) -> None:
        orig_clean = original.strip()
        if not orig_clean:
            return
        norm_val, is_common = normalize_entity(entity_type, orig_clean)
        if not norm_val:
            return
        key = (entity_type, norm_val, start)
        if key in seen_keys:
            return
        seen_keys.add(key)
        found.append({
            "entity_type": entity_type,
            "original_value": orig_clean,
            "normalized_value": norm_val,
            "is_common_indicator": is_common,
            "start_offset": start,
            "end_offset": end,
            "extraction_method": method,
            "confidence": confidence,
            "supporting_excerpt": _excerpt(text, start, end),
        })

    # Explicit URLs own their query/path, even when a value resembles a mailbox.
    addresses = sorted([*EMAIL_RE.finditer(text), *UPI_RE.finditer(text)], key=lambda m: m.start())
    address_spans = [m.span() for m in addresses]
    contacts = []

    def overlaps(spans, start, end):
        index = bisect_left(spans, (end,))
        return index > 0 and spans[index - 1][1] > start

    for m in URL_RE.finditer(text):
        s = m.start()
        scheme = re.match(r"https?://", m.group(), re.I)
        if not scheme and overlaps(address_spans, s, s+1):
            continue
        raw_url = m.group().rstrip(".,;:!?]}।")
        if raw_url.count(")") > raw_url.count("("):
            raw_url = raw_url.removesuffix(")")
        url_for_parse = raw_url if scheme else f"http://{raw_url}"
        try:
            parsed = urlparse(url_for_parse)
            if not parsed.hostname or parsed.port == 0:
                continue
        except ValueError:
            continue
        end = s + len(raw_url)
        contacts.append((s, end))
        add_hit("url", raw_url, s, end, "regex_url", 0.96)
        start = s + (scheme.end() if scheme else 0)
        start += parsed.netloc.rfind("@") + 1
        if raw_url[start-s:].startswith("["):
            start += 1
        host = raw_url[start-s:start-s+len(parsed.hostname)]
        add_hit("domain", host, start, start + len(host), "url_host_derivation", 0.95)

    url_spans = contacts.copy()
    for m in addresses:
        if overlaps(url_spans, *m.span()):
            continue
        contacts.append(m.span())
        if m.re is UPI_RE:
            context = re.split(r"[.!?;\n]", text[max(0, m.start()-64):m.start()])[-1]
            if (PAYMENT_CUE.search(context) and not re.search(r"\b(?:email|mail)\s*:?\s*$", context, re.I)
                    or re.match(r"\s*\(?(?:(?:UPI|VPA)\b|पर\s+(?:पैसे|भेज|जमा|भुगतान)|par\s+(?:bhej|pay|jama))", text[m.end():m.end()+26], re.I)):
                add_hit("upi", m.group(), m.start(), m.end(), "context_upi", None)
            continue
        add_hit("email", m.group(), m.start(), m.end(), "regex_email", 0.98)
        dom_part = m.group().split("@", 1)[1]
        add_hit("domain", dom_part, m.end()-len(dom_part), m.end(), "email_domain_derivation", 0.92)

    # Contact-like digits embedded in another identifier are not independent evidence.
    occupied_contacts = sorted(contacts)
    cursor = 0
    for m in PHONE_RE.finditer(text):
        while cursor < len(occupied_contacts) and occupied_contacts[cursor][1] <= m.start():
            cursor += 1
        if (_ID_BEFORE.search(text[max(0, m.start()-64):m.start()])
                or _ID_AFTER.match(text[m.end():m.end()+48])
                or (cursor < len(occupied_contacts) and occupied_contacts[cursor][0] < m.end())):
            continue
        add_hit("phone", m.group(0), m.start(), m.end(), "regex_phone", 0.93)

    # 4. Dates
    for m in DATE_RE.finditer(text):
        if not overlaps(occupied_contacts, *m.span()):
            add_hit("date", m.group(0), m.start(), m.end(), "regex_date", 0.90)

    # 5. Monetary amounts
    for m in AMOUNT_RE.finditer(text):
        if not overlaps(occupied_contacts, *m.span()):
            add_hit("amount", m.group(0), m.start(), m.end(), "regex_amount", 0.94)

    # 6. Organisations (lexicon + optional spaCy NER)
    for m in ORG_LEXICON_RE.finditer(text):
        if overlaps(occupied_contacts, *m.span()):
            continue
        add_hit("organisation", m.group(0), m.start(), m.end(), "lexicon_ner", 0.91)

    occupied = sorted((hit["start_offset"], hit["end_offset"]) for hit in found)
    cursor = 0
    for match in _REFERENCE.finditer(text):
        start, end = match.span("value")
        raw = match["value"]
        if _EXCLUDED_CONTEXT.search(text[max(0, match.start()-40):match.start()]):
            continue
        if _AUTH_SUFFIX.match(text, end) or not _valid_reference(raw):
            continue
        while cursor < len(occupied) and occupied[cursor][1] <= start:
            cursor += 1
        if cursor < len(occupied) and occupied[cursor][0] < end:
            continue
        method = "reference_label" if match["label"] else "reference_instruction"
        add_hit("campaign_reference", raw, start, end, method, None)

    nlp = _get_spacy_nlp()
    if nlp is not None and re.search(r"[A-Za-z]{3}", text):
        doc = nlp(text[:25000])
        spans = sorted((hit["start_offset"], hit["end_offset"]) for hit in found)
        cursor = 0
        for ent in doc.ents:
            while cursor < len(spans) and spans[cursor][1] <= ent.start_char:
                cursor += 1
            if cursor < len(spans) and spans[cursor][0] < ent.end_char:
                continue
            if ent.label_ in {"PERSON", "GPE", "LOC"}:
                # English display evidence only. Never a direct campaign key.
                if (ent.label_ != "PERSON" or len(ent) >= 2) and all(
                        token.is_alpha and token.is_title for token in ent):
                    kind = "person" if ent.label_ == "PERSON" else "location"
                    add_hit(kind, ent.text, ent.start_char, ent.end_char, "spacy_ner", None)
            elif ent.label_ == "ORG" and re.fullmatch(r"[A-Za-z][A-Za-z &.]{2,80}", ent.text):
                add_hit("organisation", ent.text, ent.start_char, ent.end_char, "spacy_ner", 0.82)
            elif ent.label_ == "MONEY":
                add_hit("amount", ent.text, ent.start_char, ent.end_char, "spacy_ner", 0.80)
            elif ent.label_ == "DATE":
                add_hit("date", ent.text, ent.start_char, ent.end_char, "spacy_ner", 0.78)

    found.sort(key=lambda item: (item["start_offset"], item["entity_type"]))
    return found
