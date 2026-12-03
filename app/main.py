"""FastAPI app: the doorways + the live stage stream + the dashboard API."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Dict, List

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import adapters, storage
from .models import Finding, StageLog, Submission
from .pipeline import build_result, iter_run, new_run_id, run_sync

app = FastAPI(title="Vendor Onboarding Engine")

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

# Prepared submissions awaiting a run, keyed by run_id (in-memory).
PENDING: Dict[str, Submission] = {}

# Live progress for in-flight runs: run_id -> {events, done, result}.
# The pipeline runs in a daemon thread and appends stage events here; the
# client polls /api/progress to render the live view. This avoids long-lived
# streaming connections (which buffer/stall under a single-worker server).
PROGRESS: Dict[str, dict] = {}

# Small delay between stages so the live view is watchable during a demo.
STAGE_DELAY = 0.55


# --- Intake: turn any input into one or more prepared submissions -----------

@app.post("/api/prepare")
async def prepare(
    source_type: str = Form(...),
    text: str = Form(default=""),
    file: UploadFile | None = File(default=None),
):
    """Parse an input of any type into prepared submission(s) and return the
    run_id(s). The actual pipeline runs during the stream / sync call."""
    items: List[dict] = []
    try:
        if source_type == "form":
            data = json.loads(text) if text.strip() else {}
            subs = [adapters.from_form(data)]
        elif source_type == "name":
            if not text.strip():
                raise ValueError("Please enter a prospect name.")
            subs = [adapters.from_name(text)]
        elif source_type == "pdf":
            if not file:
                raise ValueError("Please attach a PDF file.")
            subs = [adapters.from_pdf(await file.read())]
        elif source_type == "csv":
            if not file:
                raise ValueError("Please attach a CSV file.")
            subs = adapters.from_csv(await file.read())
            if not subs:
                raise ValueError("No data rows found in the CSV.")
        else:
            raise ValueError(f"Unknown source type: {source_type}")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:  # malformed JSON / unreadable PDF, etc.
        raise HTTPException(status_code=400, detail=f"Could not parse input: {e}")

    for sub in subs:
        rid = new_run_id()
        PENDING[rid] = sub
        items.append({
            "run_id": rid,
            "vendor_name": sub.vendor_name() or "(unnamed)",
            "source_type": sub.source_type,
        })
    return {"items": items}


# --- Live run: background worker + polling ----------------------------------

def _worker(run_id: str, sub: Submission):
    """Run the pipeline in a thread, recording stage events for polling."""
    prog = PROGRESS[run_id]
    stages: List[StageLog] = []
    all_findings: List[Finding] = []
    try:
        prog["events"].append({"type": "start",
                               "vendor_name": sub.vendor_name() or "(unnamed)",
                               "source_type": sub.source_type})
        for name, status, detail, findings in iter_run(sub):
            prog["events"].append({"type": "stage_running", "name": name, "detail": detail})
            time.sleep(STAGE_DELAY)
            stages.append(StageLog(name=name, status=status, findings=findings, detail=detail))
            all_findings.extend(findings)
            prog["events"].append({
                "type": "stage_done", "name": name, "detail": detail,
                "findings": [f.model_dump() for f in findings],
            })
            time.sleep(0.15)
        result = build_result(run_id, sub, stages, all_findings)
        storage.save_run(result)
        prog["result"] = result.model_dump()
    except Exception as e:  # surface failures to the client instead of hanging
        prog["error"] = str(e)
    finally:
        prog["done"] = True
        PENDING.pop(run_id, None)


@app.post("/api/start/{run_id}")
async def start(run_id: str):
    sub = PENDING.get(run_id)
    if sub is None:
        raise HTTPException(status_code=404, detail="Unknown or expired run id.")
    PROGRESS[run_id] = {"events": [], "done": False, "result": None, "error": None}
    threading.Thread(target=_worker, args=(run_id, sub), daemon=True).start()
    return {"ok": True, "run_id": run_id}


@app.get("/api/progress/{run_id}")
async def progress(run_id: str, cursor: int = 0):
    p = PROGRESS.get(run_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Unknown run id.")
    return {"events": p["events"][cursor:], "done": p["done"],
            "result": p["result"], "error": p["error"]}


# --- Synchronous run (used for CSV batch rows); runs in a threadpool --------

@app.post("/api/run-sync/{run_id}")
def run_sync_endpoint(run_id: str):
    sub = PENDING.pop(run_id, None)
    if sub is None:
        raise HTTPException(status_code=404, detail="Unknown or expired run id.")
    result = run_sync(sub, run_id=run_id, persist=True)
    return result.model_dump()


# --- Dashboard / history API ------------------------------------------------

@app.get("/api/runs")
async def list_runs():
    return {"runs": storage.load_runs(), "stats": storage.stats()}


@app.get("/api/runs/{run_id}")
async def run_detail(run_id: str):
    r = storage.get_run(run_id)
    if r is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    return r


@app.post("/api/runs/{run_id}/override")
async def override(run_id: str, status: str = Form(...), note: str = Form(default="")):
    if status not in ("APPROVED", "PENDING", "REJECTED"):
        raise HTTPException(status_code=400, detail="Invalid status.")
    r = storage.update_run(run_id, status=status, overridden=True,
                           override_note=note or "Manual override by analyst")
    if r is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    return r


@app.get("/api/stats")
async def get_stats():
    return storage.stats()


# --- Static UI --------------------------------------------------------------

@app.get("/")
async def index():
    return FileResponse(WEB_DIR / "index.html")


app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
