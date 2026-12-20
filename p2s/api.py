"""HTTP API and static frontend for Protocol2Study."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import threading
import time
import uuid
from collections import defaultdict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import pdf
from .config import settings

SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{3,64}$")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings().extractions.mkdir(parents=True, exist_ok=True)
    settings().protocols.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="Protocol2Study", version="0.1.0", lifespan=lifespan)


def _path(study_id: str, kind: str) -> Path:
    if not SAFE_ID.match(study_id):
        raise HTTPException(400, "bad study id")
    s = settings()
    return (s.protocols / f"{study_id}.pdf") if kind == "pdf" else (s.extractions / f"{study_id}.json")


def _load(study_id: str) -> dict[str, Any]:
    p = _path(study_id, "json")
    if not p.is_file():
        raise HTTPException(404, "study not found")
    return json.loads(p.read_text())


@app.get("/api/studies")
def studies() -> list[dict[str, Any]]:
    out = []
    for p in sorted(settings().extractions.glob("*.json")):
        r = json.loads(p.read_text())
        if r.get("uploaded"):
            continue  # visitors' uploads stay private to whoever holds the link
        ov = r.get("overview", {})
        out.append(
            {
                "id": r["id"],
                "title": ov.get("title"),
                "sponsor": ov.get("sponsor"),
                "phase": ov.get("phase"),
                "indication": ov.get("indication"),
                "pages": r.get("pages"),
                "visits": len(r.get("soa", {}).get("visits", [])),
                "procedures": len(r.get("soa", {}).get("procedures", [])),
                "criteria": len(r.get("eligibility", {}).get("inclusion", [])) + len(r.get("eligibility", {}).get("exclusion", [])),
                "issues": len([i for i in r.get("issues", []) if i["level"] != "info"]),
                "registry": r.get("registry_url"),
            }
        )
    return out


@app.get("/api/studies/{study_id}")
def study(study_id: str) -> dict[str, Any]:
    return _load(study_id)


@app.put("/api/studies/{study_id}/review")
async def save_review(study_id: str, request: Request) -> dict[str, Any]:
    """Store the reviewer's decisions (accepted / edited values) next to the extraction."""
    r = _load(study_id)
    body = await request.json()
    if not isinstance(body, dict) or len(json.dumps(body)) > 200_000:
        raise HTTPException(400, "bad review")
    r["review"] = {**body, "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    _path(study_id, "json").write_text(json.dumps(r, indent=2))
    return {"saved": True}


@app.get("/api/studies/{study_id}/pages/{page}.png")
def page_image(study_id: str, page: int, q: str | None = None) -> Response:
    path = _path(study_id, "pdf")
    if not path.is_file():
        raise HTTPException(404, "pdf not found")
    r = _load(study_id)
    if not 1 <= page <= r["pages"]:
        raise HTTPException(404, "page out of range")
    png = pdf.render_png(path, page, zoom=1.5, quote=(q or "")[:400] or None)
    return Response(png, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})


@app.get("/api/studies/{study_id}/export.json")
def export_json(study_id: str) -> Response:
    r = _load(study_id)
    out = {k: r[k] for k in ("id", "overview", "eligibility", "soa", "issues", "review") if k in r}
    return Response(json.dumps(out, indent=2), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{study_id}-study-setup.json"'})


@app.get("/api/studies/{study_id}/registry")
def registry(study_id: str) -> dict[str, Any]:
    """Field-by-field agreement with the ClinicalTrials.gov record, when there is one."""
    from .evaluate import registry_check

    r = _load(study_id)
    path = settings().data_dir / "registry" / f"{study_id}.json"
    if r.get("uploaded") or not path.is_file():
        return {"available": False}
    return registry_check(r, json.loads(path.read_text()))


@app.get("/api/studies/{study_id}/usdm.json")
def export_usdm(study_id: str) -> Response:
    """The study setup as CDISC USDM v3.0 JSON (see usdm.py for what is and isn't covered)."""
    from .usdm import to_usdm

    body = json.dumps(to_usdm(_load(study_id)), indent=2)
    return Response(body, media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{study_id}-usdm.json"'})


@app.get("/api/studies/{study_id}/soa.csv")
def export_soa(study_id: str) -> Response:
    soa = _load(study_id)["soa"]
    buf = io.StringIO()
    w = csv.writer(buf)
    visits = soa["visits"]
    w.writerow(["Procedure", "Category", *[v["label"] for v in visits]])
    w.writerow(["Study day", "", *["" if v.get("day") is None else v["day"] for v in visits]])
    w.writerow(["Window (days)", "", *[f"-{v.get('window_minus_days') or 0}/+{v.get('window_plus_days') or 0}" for v in visits]])
    for p in soa["procedures"]:
        marks = set(p["visit_ids"])
        w.writerow([p["name"], p["category"], *["X" if v["id"] in marks else "" for v in visits]])
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{study_id}-schedule.csv"'})


# --- uploads -----------------------------------------------------------------------------
JOBS: dict[str, dict[str, Any]] = {}
_uploads: dict[str, list[float]] = defaultdict(list)
_lock = threading.Lock()


def _spent_today() -> float:
    total, cutoff = 0.0, time.time() - 86400
    for p in settings().extractions.glob("*.json"):
        if p.stat().st_mtime > cutoff:
            r = json.loads(p.read_text())
            if r.get("uploaded"):
                total += r.get("meta", {}).get("cost_usd", 0)
    return total


@app.get("/api/config")
def public_config() -> dict[str, Any]:
    s = settings()
    return {"uploads_enabled": s.uploads_enabled, "upload_max_mb": s.upload_max_mb, "upload_max_pages": s.upload_max_pages}


@app.post("/api/upload", status_code=202)
async def upload(file: UploadFile, request: Request) -> dict[str, str]:
    s = settings()
    if not s.uploads_enabled:
        raise HTTPException(403, "Uploads are turned off on this server.")
    ip = request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?")
    key = hashlib.sha256(ip.encode()).hexdigest()[:16]
    with _lock:
        recent = [t for t in _uploads[key] if t > time.time() - 86400]
        if len(recent) >= s.uploads_per_ip_per_day:
            raise HTTPException(429, f"You can extract {s.uploads_per_ip_per_day} protocols a day on this demo.")
        _uploads[key] = recent
    if _spent_today() >= s.daily_budget_usd:
        raise HTTPException(429, "The demo's daily budget is used up. The sample protocols still work.")
    data = await file.read(s.upload_max_mb * 1024 * 1024 + 1)
    if len(data) > s.upload_max_mb * 1024 * 1024:
        raise HTTPException(413, f"The PDF is over {s.upload_max_mb} MB.")
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, "That file isn't a PDF.")
    study_id = "u-" + uuid.uuid4().hex[:12]
    path = _path(study_id, "pdf")
    path.write_bytes(data)
    try:
        pages = pdf.load(path).page_count
    except Exception:
        path.unlink(missing_ok=True)
        raise HTTPException(400, "The PDF couldn't be read.")
    if pages > s.upload_max_pages:
        path.unlink(missing_ok=True)
        raise HTTPException(413, f"The PDF has {pages} pages; the limit is {s.upload_max_pages}.")
    with _lock:
        _uploads[key].append(time.time())
    JOBS[study_id] = {"status": "running", "steps": [f"Uploaded {file.filename}"], "error": None}
    threading.Thread(target=_run_job, args=(study_id, path, file.filename or "protocol.pdf"), daemon=True).start()
    return {"id": study_id}


def _run_job(study_id: str, path: Path, filename: str) -> None:
    from .extract import run

    job = JOBS[study_id]
    try:
        result = run(path, study_id, progress=lambda m: job["steps"].append(m))
        result["uploaded"] = True
        result["file"] = filename
        _path(study_id, "json").write_text(json.dumps(result, indent=2))
        job["status"] = "done"
    except Exception as exc:
        job["status"] = "failed"
        job["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"


@app.get("/api/jobs/{study_id}")
def job(study_id: str) -> dict[str, Any]:
    if study_id not in JOBS:
        if _path(study_id, "json").is_file():
            return {"status": "done", "steps": [], "error": None}
        raise HTTPException(404, "job not found")
    return JOBS[study_id]


@app.get("/api/eval")
def eval_summary() -> dict[str, Any]:
    p = settings().data_dir / "eval" / "summary.json"
    return {"available": True, **json.loads(p.read_text())} if p.is_file() else {"available": False}


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


web = settings().web_dir
if (web / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=web / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        candidate = (web / path).resolve()
        if path and candidate.is_file() and web.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(web / "index.html")
