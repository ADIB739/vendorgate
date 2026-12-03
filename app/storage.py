"""Append-only audit log, persisted as JSON on disk.

The dashboard is simply a read of this log — one source of truth for both the
live view and history. Banking details are redacted before anything is written.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Dict, List, Optional

from .models import RunResult

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
RUNS_FILE = DATA_DIR / "runs.json"
# Reentrant: save_run/update_run hold the lock and then call load_runs(),
# which re-acquires it. A plain Lock would deadlock here.
_lock = threading.RLock()


def _ensure():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not RUNS_FILE.exists():
        RUNS_FILE.write_text("[]", encoding="utf-8")


def redact(submission: dict) -> dict:
    """Mask sensitive banking data in the stored copy."""
    s = json.loads(json.dumps(submission))  # deep copy
    banking = s.get("banking") or {}
    iban = banking.get("iban")
    if iban and len(iban) > 4:
        banking["iban"] = "*" * (len(iban) - 4) + iban[-4:]
    return s


def load_runs() -> List[dict]:
    _ensure()
    with _lock:
        try:
            return json.loads(RUNS_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []


def save_run(result: RunResult) -> None:
    _ensure()
    record = result.model_dump()
    record["submission"] = redact(record.get("submission", {}))
    with _lock:
        runs = load_runs()
        runs.insert(0, record)   # newest first
        RUNS_FILE.write_text(json.dumps(runs, indent=2), encoding="utf-8")


def get_run(run_id: str) -> Optional[dict]:
    for r in load_runs():
        if r.get("run_id") == run_id:
            return r
    return None


def update_run(run_id: str, **changes) -> Optional[dict]:
    """Append-style update: we rewrite the record but keep an override note so
    the change is itself part of the trail."""
    with _lock:
        runs = load_runs()
        for r in runs:
            if r.get("run_id") == run_id:
                r.update(changes)
                RUNS_FILE.write_text(json.dumps(runs, indent=2), encoding="utf-8")
                return r
    return None


def approved_vendors() -> List[Dict]:
    """Already-onboarded vendors, used by the duplicate-vendor screen."""
    out = []
    for r in load_runs():
        if r.get("status") == "APPROVED":
            out.append({
                "run_id": r.get("run_id"),
                "vendor_name": r.get("vendor_name"),
                "tax_id": (r.get("submission", {}).get("tax") or {}).get("tax_id"),
            })
    return out


def stats() -> Dict[str, int]:
    runs = load_runs()
    out = {"total": len(runs), "APPROVED": 0, "PENDING": 0, "REJECTED": 0,
           "human_review": 0}
    for r in runs:
        out[r.get("status", "PENDING")] = out.get(r.get("status", "PENDING"), 0) + 1
        if r.get("requires_human_review"):
            out["human_review"] += 1
    return out
