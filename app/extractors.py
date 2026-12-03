"""Turn free text (from a PDF) into structured fields.

Two layers:
  * deterministic patterns  -> reliably grab well-shaped things (IBAN, email,
    tax ids, 'Label: value' lines) for free.
  * `extract_fields_from_text` is the single seam where an LLM would slot in
    for messy, unlabelled documents. It is deterministic here so the whole
    system runs live with no API key; swap the body for a Claude call and the
    rest of the pipeline is unchanged.
"""
from __future__ import annotations

import re
from typing import Dict, Tuple

IBAN_RE = re.compile(r"\b([A-Z]{2}\d{2}[A-Z0-9 ]{10,34})\b")
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
# Any of our tax-id shapes appearing anywhere in the text.
TAXID_RE = re.compile(r"\b((?:DE|GB|FR|IE|NL|ES|IT)[A-Z0-9]{7,13}|\d{2}-?\d{7}|\d{2}[A-Z]{5}\d{4}[A-Z]\d[Z][A-Z0-9])\b")

# Label keywords -> canonical field path. Matched case-insensitively against
# the left-hand side of 'Label: value' lines.
LABELS: Dict[str, Tuple[str, ...]] = {
    "company.legal_name": ("legal name", "company name", "company", "vendor name", "beneficiary name", "name of company"),
    "company.trading_name": ("trading name", "trading as", "dba"),
    "company.country": ("country", "country of registration", "registered in"),
    "company.registration_number": ("registration number", "company number", "reg no", "registration no", "company reg"),
    "company.address": ("address", "registered address"),
    "banking.account_holder_name": ("account holder", "account name", "beneficiary", "name on account", "account holder name"),
    "banking.iban": ("iban", "account number", "acct no", "account no"),
    "banking.bank_country": ("bank country", "bank location"),
    "banking.swift": ("swift", "bic", "swift/bic"),
    "tax.tax_id": ("tax id", "vat", "vat id", "vat number", "tax reference", "tax number", "ein", "gstin"),
    "tax.tax_country": ("tax country",),
    "contact.email": ("email", "e-mail", "contact email"),
    "contact.phone": ("phone", "telephone", "tel", "contact number"),
}


def _match_label(left: str) -> str | None:
    left = left.strip().lower().rstrip(":")
    # Prefer the most specific (longest) matching key so e.g. "bank country"
    # maps to banking.bank_country rather than the shorter "country".
    best_path, best_len = None, -1
    for path, keys in LABELS.items():
        for k in keys:
            exact = left == k or left == k.replace(" ", "")
            boundary = left.endswith(" " + k) or left.startswith(k + " ")
            contains = k in left
            if (exact or boundary or contains) and len(k) > best_len:
                best_path, best_len = path, len(k)
    return best_path


def extract_fields_from_text(text: str) -> Tuple[Dict[str, str], float]:
    """Return (field_path -> value, overall_confidence).

    Confidence drops when the text is sparse (e.g. a poor scan), so downstream
    checks can prefer human review over trusting a shaky read.
    """
    fields: Dict[str, str] = {}

    # 1) Label: value lines (most reliable).
    for raw in text.splitlines():
        if ":" not in raw:
            continue
        left, _, right = raw.partition(":")
        right = right.strip()
        if not right:
            continue
        path = _match_label(left)
        if path and path not in fields:
            fields[path] = right

    # 2) Pattern grabs anywhere, filling only gaps.
    if "banking.iban" not in fields:
        m = IBAN_RE.search(text)
        if m:
            fields["banking.iban"] = m.group(1).strip()
    if "contact.email" not in fields:
        m = EMAIL_RE.search(text)
        if m:
            fields["contact.email"] = m.group(0)
    if "tax.tax_id" not in fields:
        m = TAXID_RE.search(text)
        if m:
            fields["tax.tax_id"] = m.group(1)

    # Confidence: more signal => more confidence. Short/empty text => low.
    words = len(text.split())
    if words < 5:
        confidence = 0.3
    elif len(fields) <= 1:
        confidence = 0.55
    else:
        confidence = min(0.95, 0.6 + 0.07 * len(fields))

    return fields, round(confidence, 2)
