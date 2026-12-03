"""Typed schemas for the whole pipeline.

Everything that enters the system is converted into a `Submission` by an
adapter. Every check speaks in `Finding`s. The final artifact of a run is a
`RunResult`, which is also exactly what we persist to the audit log.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# --- The common submission --------------------------------------------------
# Every input type (form / csv / name / pdf) is normalised into this shape.
# Fields are Optional on purpose: a missing field is a normal, handled state
# (the completeness check turns it into a finding) rather than an error.

class Company(BaseModel):
    legal_name: Optional[str] = None
    trading_name: Optional[str] = None
    country: Optional[str] = None
    registration_number: Optional[str] = None
    address: Optional[str] = None


class Banking(BaseModel):
    account_holder_name: Optional[str] = None
    iban: Optional[str] = None
    bank_country: Optional[str] = None
    swift: Optional[str] = None


class Tax(BaseModel):
    tax_id: Optional[str] = None
    tax_country: Optional[str] = None
    vat_registered: Optional[bool] = None


class Contact(BaseModel):
    email: Optional[str] = None
    phone: Optional[str] = None


class Document(BaseModel):
    type: str
    # Fields we pulled out of the document (e.g. account holder off a bank
    # letter). The extractor also reports how confident it was.
    extracted_fields: Dict[str, Any] = Field(default_factory=dict)
    confidence: float = 1.0


class Submission(BaseModel):
    company: Company = Field(default_factory=Company)
    banking: Banking = Field(default_factory=Banking)
    tax: Tax = Field(default_factory=Tax)
    contact: Contact = Field(default_factory=Contact)
    documents: List[Document] = Field(default_factory=list)

    # Provenance so the UI/audit log can show where the data came from and
    # how much we trust each field (low confidence => prefer human review).
    source_type: str = "form"
    field_confidence: Dict[str, float] = Field(default_factory=dict)

    def vendor_name(self) -> Optional[str]:
        return self.company.legal_name or self.company.trading_name


# --- Findings & results -----------------------------------------------------

BLOCKER = "BLOCKER"
FIXABLE = "FIXABLE"
INFO = "INFO"


class Finding(BaseModel):
    code: str                       # machine code, drives logic + messaging
    severity: str                   # BLOCKER | FIXABLE | INFO
    field: Optional[str] = None     # which field it concerns
    message: str                    # short human explanation
    evidence: Dict[str, Any] = Field(default_factory=dict)  # raw values, for audit


class StageLog(BaseModel):
    name: str
    status: str                     # done | skipped
    findings: List[Finding] = Field(default_factory=list)
    detail: str = ""


class RunResult(BaseModel):
    run_id: str
    created_at: str
    source_type: str
    vendor_name: Optional[str] = None
    status: str                     # APPROVED | PENDING | REJECTED
    requires_human_review: bool = False
    findings: List[Finding] = Field(default_factory=list)
    vendor_message: str = ""
    submission: Dict[str, Any] = Field(default_factory=dict)  # redacted copy
    stages: List[StageLog] = Field(default_factory=list)
    overridden: bool = False
    override_note: Optional[str] = None
