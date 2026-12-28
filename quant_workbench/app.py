from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .orchestrator import Orchestrator


ROOT = Path(__file__).resolve().parent.parent
QUANTLAB = Path(os.getenv("QUANTLAB_ROOT", Path.home() / "Documents" / "Codex" / "QuantLab"))
app = FastAPI(title="QuantLab Text2Quant Workbench", version="0.1.0")
orchestrator = Orchestrator(ROOT, QUANTLAB)
app.mount("/static", StaticFiles(directory=ROOT / "quant_workbench" / "static"), name="static")


def main() -> None:
    """Start the local workbench when invoked through the package script."""
    import uvicorn

    uvicorn.run(
        "quant_workbench.app:app",
        host=os.getenv("QUANTLAB_HOST", "127.0.0.1"),
        port=int(os.getenv("QUANTLAB_PORT", "8765")),
        reload=False,
    )


class RunRequest(BaseModel):
    prompt: str = Field(min_length=5, max_length=8000)
    demo: bool = True
    execute: bool = False
    period_preset: str = "10y"
    period_start: date | None = None
    period_end: date | None = None


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(ROOT / "quant_workbench" / "static" / "index.html")


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {"ok": True, "product": "QuantLab Text2Quant", "codex": "local CLI adapter", "quantlab_root": str(QUANTLAB)}


@app.post("/api/jobs")
async def create_job(request: RunRequest) -> dict[str, Any]:
    job = await orchestrator.start(
        request.prompt,
        demo=request.demo,
        execute=request.execute,
        period_preset=request.period_preset,
        period_start=request.period_start.isoformat() if request.period_start else None,
        period_end=request.period_end.isoformat() if request.period_end else None,
    )
    return {"job_id": job.id, "status": job.status}


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str) -> dict[str, Any]:
    job = orchestrator.jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "研究任务不存在")
    return {"job_id": job.id, "prompt": job.prompt, "status": job.status, "created_at": job.created_at, "events": job.events, "data": job.data, "error": job.error, "demo": job.demo, "execute": job.execute, "period_preset": job.period_preset, "period_start": job.period_start, "period_end": job.period_end}


@app.get("/api/projects")
async def projects() -> dict[str, Any]:
    return {"projects": [{"name": "QuantLab", "path": str(QUANTLAB), "status": "local"}], "strategies": len(list((QUANTLAB / "strategies").rglob("*.py"))) if (QUANTLAB / "strategies").exists() else 0}


if __name__ == "__main__":
    main()

