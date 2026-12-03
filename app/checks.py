"""The validation stages. Each takes a (normalised) submission and returns a
list of findings. Checks are independent and know nothing about each other —
the decision engine is the only thing that looks at all findings together.

Thresholds for fuzzy name matching:
    >= 0.90  treat as the same entity (trivial variation)
    0.60-0.90 suspicious -> ask to confirm (FIXABLE)
    <  0.60  genuinely different -> confirm (FIXABLE, stronger)
"""
from __future__ import annotations

import re
from typing import List, Optional

from .models import BLOCKER, FIXABLE, INFO, Finding, Submission
from .normalize import similarity
from .reference_data import (
    IBAN_COUNTRIES,
    IBAN_LENGTHS,
    REQUIRED_DOCUMENTS,
    REQUIRED_FIELDS,
    TAX_PATTERNS,
    country_name,
)

NAME_STRONG = 0.90
NAME_WEAK = 0.60
EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+\.[\w.-]+$")


def _get(sub: Submission, path: str):
    section, _, leaf = path.partition(".")
    return getattr(getattr(sub, section), leaf, None)


# --- Stage 1: completeness --------------------------------------------------

def check_completeness(sub: Submission) -> List[Finding]:
    findings: List[Finding] = []
    for path, label in REQUIRED_FIELDS:
        if not _get(sub, path):
            findings.append(Finding(
                code="MISSING_FIELD", severity=FIXABLE, field=path,
                message=f"{label} is missing.",
                evidence={"field": path},
            ))
    # VAT-registered vendors must actually supply a VAT id (already covered by
    # tax_id, but flag the inconsistency explicitly if claimed yet absent).
    if sub.tax.vat_registered and not sub.tax.tax_id:
        findings.append(Finding(
            code="VAT_CLAIMED_NO_ID", severity=FIXABLE, field="tax.tax_id",
            message="Marked VAT-registered but no VAT/tax ID was provided.",
        ))
    return findings


# --- Stage 2: format --------------------------------------------------------

def _iban_valid(iban: str) -> bool:
    """ISO 7064 mod-97 check. Returns True only if the checksum is 1."""
    if len(iban) < 15:
        return False
    rearranged = iban[4:] + iban[:4]
    digits = ""
    for ch in rearranged:
        if ch.isdigit():
            digits += ch
        elif ch.isalpha():
            digits += str(ord(ch) - 55)  # A=10 ... Z=35
        else:
            return False
    try:
        return int(digits) % 97 == 1
    except ValueError:
        return False


def check_format(sub: Submission) -> List[Finding]:
    findings: List[Finding] = []

    # Tax id vs the *claimed* country's pattern.
    tax_id, tax_country = sub.tax.tax_id, sub.tax.tax_country
    if tax_id and tax_country and tax_country in TAX_PATTERNS:
        pattern, desc = TAX_PATTERNS[tax_country]
        if not pattern.match(tax_id):
            findings.append(Finding(
                code="INVALID_TAX_ID_FORMAT", severity=FIXABLE, field="tax.tax_id",
                message=f"Tax ID '{tax_id}' is not valid for {country_name(tax_country)} ({desc}).",
                evidence={"tax_id": tax_id, "expected": desc, "country": tax_country},
            ))

    # IBAN checksum (for IBAN countries).
    iban, bank_country = sub.banking.iban, sub.banking.bank_country
    if iban and (bank_country in IBAN_COUNTRIES or iban[:2] in IBAN_COUNTRIES):
        expected_len = IBAN_LENGTHS.get(iban[:2])
        if expected_len and len(iban) != expected_len:
            findings.append(Finding(
                code="INVALID_IBAN_LENGTH", severity=FIXABLE, field="banking.iban",
                message=f"IBAN length is {len(iban)}, expected {expected_len} for {country_name(iban[:2])}.",
                evidence={"iban_country": iban[:2], "length": len(iban), "expected": expected_len},
            ))
        elif not _iban_valid(iban):
            findings.append(Finding(
                code="INVALID_IBAN_CHECKSUM", severity=FIXABLE, field="banking.iban",
                message="IBAN failed the mod-97 checksum — likely a typo.",
                evidence={"iban": iban},
            ))

    # Email shape.
    email = sub.contact.email
    if email and not EMAIL_RE.match(email):
        findings.append(Finding(
            code="INVALID_EMAIL", severity=FIXABLE, field="contact.email",
            message=f"Contact email '{email}' is not a valid address.",
            evidence={"email": email},
        ))
    return findings


# --- Stage 3: cross-field consistency --------------------------------------

def detect_tax_country(tax_id: str) -> Optional[str]:
    """Which country does this tax id *look* like it belongs to?"""
    for code, (pattern, _desc) in TAX_PATTERNS.items():
        if pattern.match(tax_id):
            return code
    return None


def check_cross_field(sub: Submission) -> List[Finding]:
    findings: List[Finding] = []

    # 3a. Legal name vs bank account holder.
    legal, holder = sub.company.legal_name, sub.banking.account_holder_name
    if legal and holder:
        score = similarity(legal, holder)
        if score < NAME_WEAK:
            findings.append(Finding(
                code="NAME_MISMATCH", severity=FIXABLE, field="banking.account_holder_name",
                message=(f"Account holder '{holder}' does not match company name "
                         f"'{legal}' (match {int(score*100)}%)."),
                evidence={"legal_name": legal, "account_holder": holder, "score": score},
            ))
        elif score < NAME_STRONG:
            findings.append(Finding(
                code="NAME_MISMATCH", severity=FIXABLE, field="banking.account_holder_name",
                message=(f"Account holder '{holder}' only loosely matches company name "
                         f"'{legal}' (match {int(score*100)}%) — please confirm."),
                evidence={"legal_name": legal, "account_holder": holder, "score": score},
            ))

    # 3b. Tax id's apparent country vs declared country.
    tax_id, declared = sub.tax.tax_id, sub.company.country
    if tax_id and declared:
        detected = detect_tax_country(tax_id)
        if detected and detected != declared:
            findings.append(Finding(
                code="TAX_ID_COUNTRY_MISMATCH", severity=FIXABLE, field="tax.tax_id",
                message=(f"Tax ID looks like a {country_name(detected)} number, but the "
                         f"declared country is {country_name(declared)}."),
                evidence={"declared": declared, "detected": detected, "tax_id": tax_id},
            ))

    # 3c. Jurisdiction triangulation: operating vs tax vs bank country.
    countries = {
        "operating": sub.company.country,
        "tax": sub.tax.tax_country,
        "bank": sub.banking.bank_country,
    }
    present = {k: v for k, v in countries.items() if v}
    if len(present) == 3 and len(set(present.values())) == 3:
        findings.append(Finding(
            code="JURISDICTION_INCONSISTENCY", severity=FIXABLE,
            field="company.country",
            message=("Operating, tax and bank countries are all different "
                     f"({country_name(present['operating'])} / {country_name(present['tax'])} / "
                     f"{country_name(present['bank'])}). Could be a legitimate multinational "
                     "or a laundering pattern — needs human review."),
            evidence={**present, "human_review": True},
        ))
    return findings


# --- Stage 4: documents -----------------------------------------------------

def check_documents(sub: Submission) -> List[Finding]:
    findings: List[Finding] = []
    present_types = {d.type for d in sub.documents}

    for doc_type, label in REQUIRED_DOCUMENTS:
        if doc_type not in present_types:
            findings.append(Finding(
                code="MISSING_DOCUMENT", severity=FIXABLE, field="documents",
                message=f"{label} not attached.",
                evidence={"required": doc_type},
            ))

    # Content agreement: does what we read off a document match the form?
    for doc in sub.documents:
        ef = doc.extracted_fields or {}
        doc_holder = ef.get("banking.account_holder_name")
        if doc_holder and sub.company.legal_name:
            score = similarity(doc_holder, sub.company.legal_name)
            if score < NAME_WEAK:
                sev = FIXABLE
                note = "" if doc.confidence >= 0.6 else " (low-confidence read — verify)"
                findings.append(Finding(
                    code="DOC_MISMATCH", severity=sev, field="documents",
                    message=(f"{doc.type}: account holder '{doc_holder}' does not match "
                             f"company '{sub.company.legal_name}'{note}."),
                    evidence={"document": doc.type, "doc_holder": doc_holder,
                              "legal_name": sub.company.legal_name, "score": score,
                              "confidence": doc.confidence,
                              "human_review": doc.confidence < 0.6},
                ))
    return findings
