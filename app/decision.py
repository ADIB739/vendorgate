"""The decision engine: findings -> status.

Pure function of the findings, so re-running the same submission always gives
the same verdict. Severity maps directly to 'what to do next':
    BLOCKER  -> stop (REJECTED)
    FIXABLE  -> here's the vendor's to-do list (PENDING)
    none     -> APPROVED
Any finding that flags `human_review` routes the run to a person even when the
status is PENDING.
"""
from __future__ import annotations

from typing import List, Tuple

from .models import BLOCKER, FIXABLE, Finding

APPROVED = "APPROVED"
PENDING = "PENDING"
REJECTED = "REJECTED"


def decide(findings: List[Finding]) -> Tuple[str, bool]:
    requires_human_review = any(
        f.evidence.get("human_review") for f in findings
    )
    if any(f.severity == BLOCKER for f in findings):
        return REJECTED, True  # blockers always warrant a human record
    if any(f.severity == FIXABLE for f in findings):
        return PENDING, requires_human_review
    return APPROVED, requires_human_review
