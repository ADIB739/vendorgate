"""Stage 5: screening against the outside world.

Isolated behind an interface so the rest of the system treats screening as
real. Swap `MockScreeningProvider` for a live sanctions / bank-verification
provider in production without touching any pipeline code.

This is the only stage that can emit a BLOCKER: a sanctions hit is a legal red
line with no 'fix and resubmit' path.
"""
from __future__ import annotations

from typing import List, Protocol

from .models import BLOCKER, FIXABLE, Finding, Submission
from .normalize import name_compare_form, similarity
from .reference_data import SANCTIONS_LIST


class ScreeningProvider(Protocol):
    def screen(self, sub: Submission, existing_vendors: List[dict]) -> List[Finding]:
        ...


class MockScreeningProvider:
    """Deterministic stand-in for a real denied-parties / dedupe service."""

    def __init__(self, sanctions=None):
        self.sanctions = sanctions if sanctions is not None else SANCTIONS_LIST

    def screen(self, sub: Submission, existing_vendors: List[dict]) -> List[Finding]:
        findings: List[Finding] = []
        name = sub.company.legal_name or ""

        # Sanctions / watchlist — fuzzy match the company name.
        for listed in self.sanctions:
            score = similarity(name, listed)
            if score >= 0.85:
                findings.append(Finding(
                    code="SANCTIONS_HIT", severity=BLOCKER, field="company.legal_name",
                    message=(f"'{name}' matches a denied-parties / sanctions entry "
                             f"('{listed}', {int(score*100)}%). Payment is prohibited; "
                             "escalate to compliance."),
                    evidence={"matched": listed, "score": score, "human_review": True},
                ))
                break

        # Duplicate vendor — same name or tax id as an already-approved vendor.
        cmp = name_compare_form(name)
        for v in existing_vendors:
            same_name = cmp and name_compare_form(v.get("vendor_name") or "") == cmp
            same_tax = sub.tax.tax_id and sub.tax.tax_id == v.get("tax_id")
            if same_name or same_tax:
                findings.append(Finding(
                    code="POSSIBLE_DUPLICATE", severity=FIXABLE, field="company.legal_name",
                    message=(f"Looks like an already-onboarded vendor (run {v.get('run_id')}). "
                             "Confirm this is not a duplicate before paying."),
                    evidence={"existing_run": v.get("run_id"),
                              "matched_on": "name" if same_name else "tax_id",
                              "human_review": True},
                ))
                break
        return findings
