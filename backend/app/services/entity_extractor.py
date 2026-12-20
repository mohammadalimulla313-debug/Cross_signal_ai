"""NLP Entity Extraction with character offsets, method tracking, and normalization."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from .entity_normalizer import ORG_ALIASES, normalize_entity

# Optional spaCy model loading (never fails if model isn't downloaded)
_SPACY_NLP = None
_SPACY_CHECKED = False


def _get_spacy_nlp():
    global _SPACY_NLP, _SPACY_CHECKED
    if _SPACY_CHECKED:
        return _SPACY_NLP
    _SPACY_CHECKED = True
    try:
        import spacy
        _SPACY_NLP = spacy.load("en_core_web_sm")
    except Exception:
        _SPACY_NLP = None
    return _SPACY_NLP


EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
URL_RE = re.compile(
    r"(?:https?://[^\s<>\"'\]\)]+)|"
    r"(?:\b(?:www\.)?[a-zA-Z0-9-]{2,}\.(?:com|net|org|info|xyz|top|click|link|club|icu|vip|online|site|shop|cc|tk|ml|ga|cf|gq|us|io|co|biz|ly|gd|gy|id)(?:/[^\s<>\"'\]\)]*)?)",
    re.IGNORECASE,
)
PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]?\d{3}[\s.-]?\d{4}(?!\w)"
)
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
    r"\b(?:(?P<label>ref(?:erence)?|file|incident|docket|"
    r"(?:application|payment|transaction|transfer|campaign|claim|case|ticket|booking)"
    r"[ \t]+(?:ref(?:erence)?|id|number|no|code))|"
    r"(?:quote|mention|use|cite|provide)(?!\s+(?:ref(?:erence)?|file|application|payment|case)\b))"
    r"\b\.?(?:[ \t]+(?:id|number|no\.?|is)\b)?[ \t]*[:#=]?[ \t]*#?[ \t]*"
    r"(?P<value>[a-z0-9]{2,24}(?:[ \t]*[-‐‑‒–—_][ \t]*[a-z0-9]{2,12}){0,2})"
    r"(?![\w@/‐‑‒–—-]|\.[a-z0-9])", re.I | re.ASCII)
_EXCLUDED_CONTEXT = re.compile(
    r"\b(?:otp|pin|verification|verify|one[- ]time|passcode|password|authentication|"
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
    """Extract technical entities and contextual references with source offsets."""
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

    # 1. Emails (extract before URLs/domains so email domains don't collide as bare URLs unless appropriate)
    email_spans: List[Tuple[int, int]] = []
    for m in EMAIL_RE.finditer(text):
        email_spans.append((m.start(), m.end()))
        add_hit("email", m.group(0), m.start(), m.end(), "regex_email", 0.98)
        # Also record sender/contact domain separately with clear provenance
        dom_part = m.group(0).split("@", 1)[1]
        dom_start = m.start() + m.group(0).index("@") + 1
        add_hit("domain", dom_part, dom_start, m.end(), "email_domain_derivation", 0.92)

    # 2. URLs + derived domains
    for m in URL_RE.finditer(text):
        s, e = m.start(), m.end()
        if any(es <= s and e <= ee for es, ee in email_spans):
            continue
        raw_url = m.group(0).rstrip(".,);!?'\"")
        add_hit("url", raw_url, s, s + len(raw_url), "regex_url", 0.96)
        url_for_parse = raw_url if re.match(r"^https?://", raw_url, re.I) else f"http://{raw_url}"
        host = urlparse(url_for_parse).netloc
        if host:
            add_hit("domain", host, s, s + len(raw_url), "url_host_derivation", 0.95)

    # 3. Phone numbers
    for m in PHONE_RE.finditer(text):
        add_hit("phone", m.group(0), m.start(), m.end(), "regex_phone", 0.93)

    # 4. Dates
    for m in DATE_RE.finditer(text):
        add_hit("date", m.group(0), m.start(), m.end(), "regex_date", 0.90)

    # 5. Monetary amounts
    for m in AMOUNT_RE.finditer(text):
        add_hit("amount", m.group(0), m.start(), m.end(), "regex_amount", 0.94)

    # 6. Organisations (lexicon + optional spaCy NER)
    for m in ORG_LEXICON_RE.finditer(text):
        add_hit("organisation", m.group(0), m.start(), m.end(), "lexicon_ner", 0.91)

    nlp = _get_spacy_nlp()
    if nlp is not None:
        doc = nlp(text[:25000])
        for ent in doc.ents:
            if ent.label_ == "ORG" and len(ent.text.strip()) >= 2:
                add_hit("organisation", ent.text, ent.start_char, ent.end_char, "spacy_ner", 0.82)
            elif ent.label_ == "MONEY":
                add_hit("amount", ent.text, ent.start_char, ent.end_char, "spacy_ner", 0.80)
            elif ent.label_ == "DATE":
                add_hit("date", ent.text, ent.start_char, ent.end_char, "spacy_ner", 0.78)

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

    found.sort(key=lambda item: (item["start_offset"], item["entity_type"]))
    return found
