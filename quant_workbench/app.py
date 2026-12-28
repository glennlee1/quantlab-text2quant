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
app = FastAPI(title="QuantLab Text2Quant Workbench", version="0.4.0")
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
    confirmations: list[str] = Field(default_factory=list, max_length=20)
    config_overrides: dict[str, Any] = Field(default_factory=dict)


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
        confirmations=request.confirmations,
        config_overrides=request.config_overrides,
    )
    return {"job_id": job.id, "status": job.status}


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str) -> dict[str, Any]:
    job = orchestrator.jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "研究任务不存在")
    return {"job_id": job.id, "prompt": job.prompt, "status": job.status, "created_at": job.created_at, "events": job.events, "data": job.data, "error": job.error, "demo": job.demo, "execute": job.execute, "period_preset": job.period_preset, "period_start": job.period_start, "period_end": job.period_end, "confirmations": job.confirmations, "config_overrides": job.config_overrides}


@app.get("/api/projects")
async def projects() -> dict[str, Any]:
    return {
        "projects": [{"name": "QuantLab", "path": str(QUANTLAB), "status": "local"}],
        "strategies": len(list((QUANTLAB / "strategies").rglob("*.py"))) if (QUANTLAB / "strategies").exists() else 0,
        "runs": len(orchestrator.list_run_summaries()),
    }


@app.get("/api/runs")
async def runs(limit: int = 50) -> dict[str, Any]:
    return {"runs": orchestrator.list_run_summaries(limit)}


@app.get("/api/runs/{run_id}")
async def run_detail(run_id: str) -> dict[str, Any]:
    detail = orchestrator.get_run_detail(run_id)
    if detail is None:
        raise HTTPException(404, "运行记录不存在")
    return detail


@app.get("/api/strategies")
async def strategies(limit: int = 100) -> dict[str, Any]:
    return {"strategies": orchestrator.list_strategies(limit)}


@app.get("/api/capabilities")
async def capabilities() -> dict[str, Any]:
    return {
        "workflow": ["plan", "ground", "code", "validate", "backtest", "report"],
        "agents": [
            {"id": "strategist", "name": "策略设计 Agent", "role": "自然语言到 StrategySpec"},
            {"id": "grounding", "name": "数据契约 Agent", "role": "数据来源、点时口径和交易规则"},
            {"id": "coder", "name": "代码 Agent", "role": "StrategySpec 到可审阅 Python"},
            {"id": "reviewer", "name": "可靠性审查 Agent", "role": "未来函数、交易规则、数据和产物审查"},
            {"id": "validator", "name": "稳健性验证 Agent", "role": "walk-forward、基准、容量和反过拟合计划"},
            {"id": "backtester", "name": "模拟回测 Agent", "role": "本地数据、订单和权益曲线"},
        ],
        "strategy_families": ["趋势/均线", "动量", "均值回归", "网格交易", "配对/统计套利", "多因子", "风险配置", "规则驱动"],
        "review_gates": ["lookahead_bias", "survivorship_bias", "corporate_actions", "limit_up_down", "suspension", "settlement_t1", "transaction_costs", "financial_explainability", "validation", "artifact_integrity"],
        "execution": {"default": "local_only", "requires_confirmation": True, "broker_orders": False},
    }


if __name__ == "__main__":
    main()

