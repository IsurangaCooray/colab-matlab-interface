"""FastAPI server for the lightweight Colab MATLAB web interface."""

from __future__ import annotations

import os
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.matlab_runner import MatlabRunner

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
PLOTS_DIR = STATIC_DIR / "plots"
WORKSPACE_DIR = Path(
    os.environ.get("MATLAB_WORKSPACE_DIR", str(BASE_DIR.parent / "workspace"))
).resolve()

runner = MatlabRunner(workspace_dir=WORKSPACE_DIR, plots_dir=PLOTS_DIR)
executor = ThreadPoolExecutor(max_workers=1)
jobs: dict[str, Future[Any]] = {}

app = FastAPI(title="Colab MATLAB Lightweight Interface", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class RunRequest(BaseModel):
    code: str


class FileSaveRequest(BaseModel):
    path: str
    content: str


def _safe_path(rel_path: str) -> Path:
    """Resolve a relative path safely inside WORKSPACE_DIR."""
    clean = rel_path.lstrip("/\\")
    target = (WORKSPACE_DIR / clean).resolve()
    if not target.is_relative_to(WORKSPACE_DIR):
        raise HTTPException(status_code=400, detail="Invalid file path")
    return target


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/status")
def status() -> dict[str, Any]:
    return runner.get_status()


@app.post("/api/run")
def run_code(req: RunRequest) -> dict[str, Any]:
    job_id = uuid.uuid4().hex[:12]
    jobs[job_id] = executor.submit(runner.run_code, req.code)
    return {"job_id": job_id, "status": "running"}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    fut = jobs.get(job_id)
    if fut is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if not fut.done():
        return {"job_id": job_id, "status": "running"}

    result = fut.result()
    jobs.pop(job_id, None)
    return {
        "job_id": job_id,
        "status": "done",
        "success": result.success,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "elapsed_ms": result.elapsed_ms,
        "plots": result.plots,
        "workspace": result.workspace,
        "mode": result.mode,
    }


@app.get("/api/workspace")
def get_workspace() -> dict[str, Any]:
    return {"variables": runner.get_workspace()}


@app.post("/api/workspace/clear")
def clear_workspace() -> dict[str, str]:
    runner.clear_workspace()
    return {"status": "cleared"}


@app.get("/api/files")
def list_files() -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    for item in sorted(WORKSPACE_DIR.iterdir(), key=lambda p: (p.is_file(), p.name.lower())):
        if item.name.startswith("."):
            continue
        files.append(
            {
                "name": item.name,
                "is_dir": item.is_dir(),
                "size": item.stat().st_size if item.is_file() else 0,
            }
        )
    return {"workspace_dir": str(WORKSPACE_DIR), "files": files}


@app.get("/api/files/read")
def read_file(path: str) -> dict[str, str]:
    target = _safe_path(path)
    if not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    try:
        content = target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="Binary file cannot be opened in text editor")
    return {"path": target.name, "content": content}


@app.post("/api/files/save")
def save_file(req: FileSaveRequest) -> dict[str, str]:
    target = _safe_path(req.path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(req.content, encoding="utf-8")
    return {"status": "saved", "path": target.name}


@app.delete("/api/files")
def delete_file(path: str) -> dict[str, str]:
    target = _safe_path(path)
    if not target.exists():
        raise HTTPException(status_code=404, detail="File not found")
    if target.is_dir():
        raise HTTPException(status_code=400, detail="Cannot delete directories from UI")
    target.unlink()
    return {"status": "deleted", "path": target.name}


@app.post("/api/files/upload")
async def upload_file(file: UploadFile) -> dict[str, str]:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename")
    target = _safe_path(file.filename)
    data = await file.read()
    target.write_bytes(data)
    return {"status": "uploaded", "path": target.name}
