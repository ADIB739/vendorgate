"""Normalisation + matching helpers.

Runs before any check so the checks compare *meaning* not *typography*. We
always keep the original value for display; normalised forms are only used for
comparison, never shown as if they were the vendor's data.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from .reference_data import CORPORATE_SUFFIXES, resolve_country


def clean_text(value: str | None) -> str | None:
    """Trim and collapse internal whitespace."""
    if value is None:
        return None
    value = re.sub(r"\s+", " ", str(value)).strip()
    return value or None


def clean_id(value: str | None) -> str | None:
    """Strip spaces/punctuation from ids like IBANs and tax numbers; upper-case."""
    if value is None:
        return None
    return re.sub(r"[\s\-\.]", "", str(value)).upper() or None


def name_compare_form(value: str | None) -> str:
    """Lowercase, drop punctuation, strip corporate suffixes.

    'Acme Inc.' and 'ACME Incorporated' both reduce to 'acme'.
    """
    if not value:
        return ""
    text = re.sub(r"[^a-z0-9\s]", " ", value.lower())
    tokens = [t for t in text.split() if t and t not in CORPORATE_SUFFIXES]
    return " ".join(tokens).strip()


def similarity(a: str | None, b: str | None) -> float:
    """0.0-1.0 similarity between two names, compared on their reduced forms."""
    ca, cb = name_compare_form(a), name_compare_form(b)
    if not ca or not cb:
        return 0.0
    return round(SequenceMatcher(None, ca, cb).ratio(), 3)


def normalize_submission(sub):
    """Return a *new* normalised copy of a submission (originals preserved in
    the returned object's display fields, ids/countries canonicalised)."""
    s = sub.model_copy(deep=True)

    s.company.legal_name = clean_text(s.company.legal_name)
    s.company.trading_name = clean_text(s.company.trading_name)
    s.company.registration_number = clean_text(s.company.registration_number)
    s.company.address = clean_text(s.company.address)
    s.company.country = resolve_country(clean_text(s.company.country))

    s.banking.account_holder_name = clean_text(s.banking.account_holder_name)
    s.banking.iban = clean_id(s.banking.iban)
    s.banking.bank_country = resolve_country(clean_text(s.banking.bank_country))
    s.banking.swift = clean_id(s.banking.swift)

    s.tax.tax_id = clean_id(s.tax.tax_id)
    s.tax.tax_country = resolve_country(clean_text(s.tax.tax_country))

    s.contact.email = clean_text(s.contact.email)
    s.contact.phone = clean_text(s.contact.phone)
    return s
