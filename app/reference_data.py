"""Reference data that drives the rules.

Kept as *data*, not hardcoded in `if` statements, so adding a country or a
new required field is a one-line change rather than an edit to core logic.
"""
from __future__ import annotations

import re

# --- Country aliases -> ISO-2 ----------------------------------------------
COUNTRY_ALIASES = {
    "germany": "DE", "deutschland": "DE", "de": "DE",
    "united kingdom": "GB", "uk": "GB", "great britain": "GB",
    "england": "GB", "gb": "GB",
    "united states": "US", "usa": "US", "us": "US",
    "united states of america": "US", "america": "US",
    "india": "IN", "in": "IN",
    "france": "FR", "fr": "FR",
    "ireland": "IE", "ie": "IE",
    "netherlands": "NL", "the netherlands": "NL", "holland": "NL", "nl": "NL",
    "spain": "ES", "es": "ES",
    "italy": "IT", "it": "IT",
}

COUNTRY_NAMES = {
    "DE": "Germany", "GB": "United Kingdom", "US": "United States",
    "IN": "India", "FR": "France", "IE": "Ireland", "NL": "Netherlands",
    "ES": "Spain", "IT": "Italy",
}

# --- Tax ID patterns per country -------------------------------------------
# Each entry: compiled regex + human description. Used both to validate an id
# against a *claimed* country and to *detect* which country an id belongs to.
TAX_PATTERNS = {
    "DE": (re.compile(r"^DE\d{9}$"), "German VAT: 'DE' + 9 digits"),
    "GB": (re.compile(r"^GB\d{9}$"), "UK VAT: 'GB' + 9 digits"),
    "FR": (re.compile(r"^FR[A-Z0-9]{2}\d{9}$"), "French VAT: 'FR' + 2 chars + 9 digits"),
    "IE": (re.compile(r"^IE\d{7}[A-Z]{1,2}$"), "Irish VAT: 'IE' + 7 digits + 1-2 letters"),
    "NL": (re.compile(r"^NL\d{9}B\d{2}$"), "Dutch VAT: 'NL' + 9 digits + 'B' + 2 digits"),
    "ES": (re.compile(r"^ES[A-Z0-9]\d{7}[A-Z0-9]$"), "Spanish VAT"),
    "IT": (re.compile(r"^IT\d{11}$"), "Italian VAT: 'IT' + 11 digits"),
    "US": (re.compile(r"^\d{2}-?\d{7}$"), "US EIN: 9 digits (NN-NNNNNNN)"),
    "IN": (re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z]\d[Z][A-Z0-9]$"), "Indian GSTIN: 15 chars"),
}

# EU countries use IBANs; others (e.g. US) use local account numbers.
IBAN_COUNTRIES = {"DE", "GB", "FR", "IE", "NL", "ES", "IT"}

# IBAN length per country (for the subset we support).
IBAN_LENGTHS = {
    "DE": 22, "GB": 22, "FR": 27, "IE": 22, "NL": 18, "ES": 24, "IT": 27,
}

# --- Corporate suffixes stripped when comparing names ----------------------
CORPORATE_SUFFIXES = {
    "inc", "incorporated", "ltd", "limited", "llc", "llp", "gmbh", "corp",
    "corporation", "co", "company", "plc", "sa", "sas", "bv", "srl", "spa",
    "pvt", "private", "ag", "ug", "holdings", "group", "international",
}

# --- Required fields (base) -------------------------------------------------
REQUIRED_FIELDS = [
    ("company.legal_name", "Legal company name"),
    ("company.country", "Country of registration"),
    ("company.registration_number", "Company registration number"),
    ("banking.account_holder_name", "Bank account holder name"),
    ("banking.iban", "Bank account / IBAN"),
    ("banking.bank_country", "Bank country"),
    ("tax.tax_id", "Tax / VAT ID"),
    ("tax.tax_country", "Tax country"),
    ("contact.email", "Contact email"),
]

REQUIRED_DOCUMENTS = [
    ("tax_certificate", "Tax registration certificate"),
    ("bank_letter", "Bank confirmation letter"),
]

# --- Mock sanctions / denied-parties list ----------------------------------
# Stored as name-comparison forms (lowercase, no suffixes). Swapped for a real
# screening provider in production (see screening.py).
SANCTIONS_LIST = [
    "redstar logistics",
    "volkov trading",
    "north atlantic shipping",
    "crimson petro",
    "orion defense exports",
]


def resolve_country(value: str | None) -> str | None:
    """Map any spelling of a country to an ISO-2 code; passthrough if unknown."""
    if not value:
        return None
    key = value.strip().lower()
    if key in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[key]
    if value.strip().upper() in COUNTRY_NAMES:
        return value.strip().upper()
    return value.strip().upper()


def country_name(code: str | None) -> str:
    if not code:
        return "unknown"
    return COUNTRY_NAMES.get(code, code)
