"""Safe .eml parser using Python's email standard library and BeautifulSoup."""

from __future__ import annotations

from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from typing import Any, Dict

from bs4 import BeautifulSoup


def parse_eml_bytes(raw_bytes: bytes) -> Dict[str, Any]:
    """Parse an .eml file safely without executing scripts or fetching remote assets."""
    msg = BytesParser(policy=policy.default).parsebytes(raw_bytes)
    sender = str(msg.get("From", "") or "").strip()
    recipient = str(msg.get("To", "") or "").strip()
    subject = str(msg.get("Subject", "") or "").strip()
    date_header = str(msg.get("Date", "") or "").strip()

    parsed_dt = None
    if date_header:
        try:
            parsed_dt = parsedate_to_datetime(date_header)
        except (ValueError, TypeError):
            parsed_dt = None

    plain_parts = []
    html_parts = []

    if msg.is_multipart():
        for part in msg.walk():
            disp = str(part.get_content_disposition() or "").lower()
            if disp == "attachment":
                continue
            ctype = part.get_content_type()
            try:
                payload = part.get_content()
            except Exception:
                raw_payload = part.get_payload(decode=True) or b""
                payload = raw_payload.decode("utf-8", errors="replace")
            if not isinstance(payload, str):
                continue
            if ctype == "text/plain":
                plain_parts.append(payload)
            elif ctype == "text/html":
                html_parts.append(payload)
    else:
        ctype = msg.get_content_type()
        try:
            payload = msg.get_content()
        except Exception:
            raw_payload = msg.get_payload(decode=True) or b""
            payload = raw_payload.decode("utf-8", errors="replace")
        if isinstance(payload, str):
            if ctype == "text/html":
                html_parts.append(payload)
            else:
                plain_parts.append(payload)

    body_text = "\n".join(p.strip() for p in plain_parts if p.strip())
    if not body_text and html_parts:
        soup = BeautifulSoup("\n".join(html_parts), "lxml")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        body_text = soup.get_text(separator="\n")
        body_text = "\n".join(line.strip() for line in body_text.splitlines() if line.strip())

    header_block = []
    if sender:
        header_block.append(f"From: {sender}")
    if recipient:
        header_block.append(f"To: {recipient}")
    if subject:
        header_block.append(f"Subject: {subject}")
    if date_header:
        header_block.append(f"Date: {date_header}")

    combined = "\n".join(header_block) + ("\n\n" + body_text if body_text else "")
    return {
        "text": combined.strip() or raw_bytes.decode("utf-8", errors="replace"),
        "metadata": {
            "sender": sender,
            "recipient": recipient,
            "subject": subject,
            "date_header": date_header,
            "has_html": bool(html_parts),
        },
        "report_timestamp": parsed_dt,
    }
