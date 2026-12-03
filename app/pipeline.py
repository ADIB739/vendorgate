"""Orchestrator: runs the stages in order and assembles a RunResult.

Exposes the run as a sequence of stage steps so the same logic powers both the
synchronous path (CSV batch) and the live SSE stream (one event per stage).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Iterator, List, Tuple

from . import storage
from .checks import (
    check_completeness,
    check_cross_field,
    check_documents,
    check_format,
)
from .communicate import build_message
from .decision import decide
from .models import Finding, RunResult, StageLog, Submission
from .normalize import normalize_submission
from .screening import MockScreeningProvider

_screener = MockScreeningProvider()


def _stage_defs(normalized: Submission):
    """Return the ordered list of (name, detail, fn) stages that emit findings."""
    existing = storage.approved_vendors()
    return [
        ("Completeness", "Checking all required fields are present",
         lambda s: check_completeness(s)),
        ("Format validation", "Validating tax IDs, IBAN checksum, email",
         lambda s: check_format(s)),
        ("Cross-field consistency", "Cross-referencing name, country, tax & bank",
         lambda s: check_cross_field(s)),
        ("Document verification", "Checking attached documents & their contents",
         lambda s: check_documents(s)),
        ("Screening", "Sanctions / watchlist & duplicate-vendor check",
         lambda s: _screener.screen(s, existing)),
    ]


def iter_run(sub: Submission) -> Iterator[Tuple[str, str, str, List[Finding]]]:
    """Yield (stage_name, status, detail, findings) for each stage, in order.

    The first yielded step is always normalisation (no findings). The caller
    accumulates findings and, at the end, builds the RunResult.
    """
    normalized = normalize_submission(sub)
    yield ("Intake & normalise",
           "done",
           f"Parsed {sub.source_type} input and canonicalised fields",
           [])

    for name, detail, fn in _stage_defs(normalized):
        findings = fn(normalized)
        yield (name, "done", detail, findings)


def build_result(run_id: str, sub: Submission,
                 stages: List[StageLog], all_findings: List[Finding]) -> RunResult:
    status, human = decide(all_findings)
    message = build_message(status, all_findings, human)
    return RunResult(
        run_id=run_id,
        created_at=datetime.now(timezone.utc).isoformat(),
        source_type=sub.source_type,
        vendor_name=sub.vendor_name(),
        status=status,
        requires_human_review=human,
        findings=all_findings,
        vendor_message=message,
        submission=sub.model_dump(),
        stages=stages,
    )


def run_sync(sub: Submission, run_id: str | None = None, persist: bool = True) -> RunResult:
    """Run the whole pipeline at once (used for CSV rows and the API)."""
    run_id = run_id or uuid.uuid4().hex[:12]
    stages: List[StageLog] = []
    all_findings: List[Finding] = []
    for name, status, detail, findings in iter_run(sub):
        stages.append(StageLog(name=name, status=status, findings=findings, detail=detail))
        all_findings.extend(findings)
    result = build_result(run_id, sub, stages, all_findings)
    if persist:
        storage.save_run(result)
    return result


def new_run_id() -> str:
    return uuid.uuid4().hex[:12]
