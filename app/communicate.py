"""Turn findings into a clear, vendor-facing message.

Template-driven: each finding code maps to a plain-English instruction. This
is the layer that replaces the manual 'track down the vendor and explain
what's needed' step. Swap these templates for an LLM to make them warmer; the
structure stays the same.
"""
from __future__ import annotations

from typing import List

from .decision import APPROVED, PENDING, REJECTED
from .models import Finding

INTRO = {
    APPROVED: "Your vendor details have been verified and approved. No further action is needed.",
    PENDING: "We're almost there — we need a few things resolved before we can approve your account:",
    REJECTED: "We're unable to approve this vendor account at this time.",
}

CLOSING = {
    APPROVED: "Welcome aboard.",
    PENDING: "Please reply with the corrected details and we'll continue the review.",
    REJECTED: "If you believe this is an error, please contact our procurement team.",
}


def build_message(status: str, findings: List[Finding], requires_human_review: bool) -> str:
    lines = [INTRO.get(status, "")]

    actionable = [f for f in findings if f.severity in ("BLOCKER", "FIXABLE")]
    if actionable:
        lines.append("")
        for i, f in enumerate(actionable, 1):
            lines.append(f"{i}. {f.message}")

    if status == PENDING and requires_human_review:
        lines.append("")
        lines.append("Note: one or more items need a manual review by our team; "
                     "we'll be in touch shortly.")

    lines.append("")
    lines.append(CLOSING.get(status, ""))
    return "\n".join(l for l in lines if l is not None).strip()
