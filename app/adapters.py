"""Adapters: convert every input type into one common `Submission`.

After an adapter runs, the rest of the pipeline is identical regardless of
whether the data came from a form, a CSV row, a bare name, or a PDF.
"""
from __future__ import annotations

import csv
import io
from typing import Any, Dict, List

from pypdf import PdfReader

from .extractors import extract_fields_from_text
from .models import Document, Submission

# Flat keys (from forms/CSVs) -> canonical nested path. Lets vendors name
# fields however they like.
FIELD_ALIASES = {
    "legal_name": "company.legal_name", "company_name": "company.legal_name",
    "company": "company.legal_name", "name": "company.legal_name",
    "trading_name": "company.trading_name", "trading_as": "company.trading_name",
    "country": "company.country", "country_of_registration": "company.country",
    "registration_number": "company.registration_number",
    "company_number": "company.registration_number", "reg_no": "company.registration_number",
    "address": "company.address",
    "account_holder": "banking.account_holder_name",
    "account_holder_name": "banking.account_holder_name",
    "account_name": "banking.account_holder_name", "beneficiary": "banking.account_holder_name",
    "iban": "banking.iban", "account_number": "banking.iban",
    "bank_country": "banking.bank_country",
    "swift": "banking.swift", "bic": "banking.swift",
    "tax_id": "tax.tax_id", "vat": "tax.tax_id", "vat_id": "tax.tax_id",
    "vat_number": "tax.tax_id", "tax_number": "tax.tax_id",
    "tax_country": "tax.tax_country",
    "vat_registered": "tax.vat_registered",
    "email": "contact.email", "contact_email": "contact.email",
    "phone": "contact.phone", "telephone": "contact.phone",
    "documents": "documents",
}


def _set_path(data: Dict[str, Any], path: str, value: Any) -> None:
    section, _, leaf = path.partition(".")
    data.setdefault(section, {})[leaf] = value


def _coerce_bool(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        v = value.strip().lower()
        if v in ("true", "yes", "y", "1"):
            return True
        if v in ("false", "no", "n", "0"):
            return False
    return value


def _normalise_key(key: str) -> str:
    return key.strip().lower().replace(" ", "_").replace("-", "_")


def _build_from_flat(flat: Dict[str, Any], source_type: str) -> Submission:
    nested: Dict[str, Any] = {}
    docs: List[Dict[str, Any]] = []
    for raw_key, value in flat.items():
        if value in (None, ""):
            continue
        key = _normalise_key(raw_key)
        path = FIELD_ALIASES.get(key)
        if not path:
            continue
        if path == "documents":
            # comma-separated list of doc types, or already a list
            items = value if isinstance(value, list) else str(value).split(",")
            for d in items:
                d = d.strip() if isinstance(d, str) else d
                if d:
                    docs.append({"type": d, "confidence": 1.0, "extracted_fields": {}})
            continue
        if path == "tax.vat_registered":
            value = _coerce_bool(value)
        _set_path(nested, path, value)
    nested["documents"] = docs
    nested["source_type"] = source_type
    return Submission(**nested)


# --- Form (JSON) ------------------------------------------------------------

def from_form(data: Dict[str, Any]) -> Submission:
    """Accept either an already-nested submission or a flat key/value form."""
    if any(k in data for k in ("company", "banking", "tax", "contact")):
        data = {**data, "source_type": data.get("source_type", "form")}
        return Submission(**data)
    return _build_from_flat(data, "form")


# --- Prospect name only -----------------------------------------------------

def from_name(name: str) -> Submission:
    sub = Submission(source_type="name")
    sub.company.legal_name = name.strip()
    return sub


# --- CSV (one submission per row) ------------------------------------------

def from_csv(file_bytes: bytes) -> List[Submission]:
    text = file_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    subs: List[Submission] = []
    for row in reader:
        if not any((v or "").strip() for v in row.values()):
            continue
        subs.append(_build_from_flat(row, "csv"))
    return subs


# --- PDF --------------------------------------------------------------------

def pdf_to_text(file_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(file_bytes))
    chunks = []
    for page in reader.pages:
        chunks.append(page.extract_text() or "")
    return "\n".join(chunks)


def from_pdf(file_bytes: bytes, doc_type: str = "bank_letter") -> Submission:
    """Extract text from a (digital) PDF, pull out fields, and record the PDF
    as an attached document whose extracted fields feed the document check."""
    text = pdf_to_text(file_bytes)
    fields, confidence = extract_fields_from_text(text)

    nested: Dict[str, Any] = {"source_type": "pdf", "field_confidence": {}}
    for path, value in fields.items():
        _set_path(nested, path, value)
        nested["field_confidence"][path] = confidence

    sub = Submission(**nested)
    # The PDF itself is an attached document; its extracted fields let the
    # document check compare form-vs-document even when the PDF *is* the form.
    sub.documents.append(
        Document(type=doc_type, extracted_fields=fields, confidence=confidence)
    )
    return sub
