"""Canonical strategy intermediate representation for Text2Quant.

The language model may propose a strategy in a loose JSON shape.  This module
normalizes that proposal into a small, serializable contract before code
generation or backtesting.  It deliberately uses the standard library so the
workbench can keep working when optional quant packages are unavailable.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Mapping


SCHEMA_VERSION = "strategy-spec-1.0"
ALLOWED_FREQUENCIES = {"minute", "1m", "5m", "15m", "30m", "1h", "1d", "1wk", "1mo", "daily", "weekly", "monthly"}


@dataclass(frozen=True)
class SpecIssue:
    code: str
    severity: str
    message: str
    path: str = ""

    @property
    def blocking(self) -> bool:
        return self.severity == "error"

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "path": self.path,
            "blocking": self.blocking,
        }


@dataclass
class StrategySpec:
    """Canonical, JSON-safe representation consumed by all downstream agents."""

    strategy_name: str
    strategy_type: str
    objective: str
    normalized_strategy: str
    market: str
    universe: list[dict[str, Any]]
    data_frequency: str
    lookback: int
    signal_features: list[str]
    signal_logic: str
    portfolio_construction: str
    rebalance: str
    execution: dict[str, Any]
    risk_controls: list[str]
    benchmark: str | None
    data_requirements: list[str]
    validation_plan: str
    explainability_notes: str
    derived_parameters: dict[str, Any] = field(default_factory=dict)
    assumptions: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    backtest_period: dict[str, Any] = field(default_factory=dict)
    schema_version: str = SCHEMA_VERSION

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any], *, prompt: str = "") -> "StrategySpec":
        """Build a spec from an LLM payload without silently dropping fields."""
        def text(name: str, default: str = "") -> str:
            value = raw.get(name, default)
            return str(value) if value is not None else default

        def items(name: str) -> list[Any]:
            value = raw.get(name, [])
            return list(value) if isinstance(value, (list, tuple)) else []

        universe: list[dict[str, Any]] = []
        for item in items("universe"):
            if isinstance(item, Mapping):
                universe.append(dict(item))
            elif item is not None:
                universe.append({"symbol": str(item), "name": str(item)})
        execution = dict(raw.get("execution") or {}) if isinstance(raw.get("execution"), Mapping) else {}
        derived = dict(raw.get("derived_parameters") or {}) if isinstance(raw.get("derived_parameters"), Mapping) else {}
        period = dict(raw.get("backtest_period") or {}) if isinstance(raw.get("backtest_period"), Mapping) else {}
        try:
            lookback = int(raw.get("lookback", 0) or 0)
        except (TypeError, ValueError):
            lookback = 0
        return cls(
            strategy_name=text("strategy_name", "未命名策略"),
            strategy_type=text("strategy_type", text("strategy_family", "规则驱动")),
            objective=text("objective", prompt),
            normalized_strategy=text("normalized_strategy", prompt),
            market=text("market", "Multi-asset"),
            universe=universe,
            data_frequency=text("data_frequency", "1d"),
            lookback=lookback,
            signal_features=[str(x) for x in items("signal_features")],
            signal_logic=text("signal_logic"),
            portfolio_construction=text("portfolio_construction"),
            rebalance=text("rebalance"),
            execution=execution,
            risk_controls=[str(x) for x in items("risk_controls")],
            benchmark=text("benchmark") or None,
            data_requirements=[str(x) for x in items("data_requirements")],
            validation_plan=text("validation_plan"),
            explainability_notes=text("explainability_notes"),
            derived_parameters=derived,
            assumptions=[str(x) for x in items("assumptions")],
            open_questions=[str(x) for x in items("open_questions")],
            backtest_period=period,
            schema_version=text("schema_version", SCHEMA_VERSION),
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a stable JSON-safe mapping for prompts, manifests and APIs."""
        return {
            "schema_version": self.schema_version,
            "strategy_name": self.strategy_name,
            "strategy_type": self.strategy_type,
            "strategy_family": self.strategy_type,
            "objective": self.objective,
            "normalized_strategy": self.normalized_strategy,
            "market": self.market,
            "universe": self.universe,
            "data_frequency": self.data_frequency,
            "lookback": self.lookback,
            "signal_features": self.signal_features,
            "signal_logic": self.signal_logic,
            "portfolio_construction": self.portfolio_construction,
            "rebalance": self.rebalance,
            "execution": self.execution,
            "risk_controls": self.risk_controls,
            "benchmark": self.benchmark,
            "data_requirements": self.data_requirements,
            "validation_plan": self.validation_plan,
            "explainability_notes": self.explainability_notes,
            "derived_parameters": self.derived_parameters,
            "assumptions": self.assumptions,
            "open_questions": self.open_questions,
            "backtest_period": self.backtest_period,
        }

    def canonical_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def fingerprint(self) -> str:
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()[:16]


@dataclass
class ResearchCandidate:
    """Research hypothesis captured before it becomes executable code."""

    prompt: str
    hypothesis: str
    candidate_type: str
    signals: list[str] = field(default_factory=list)
    constraints: list[str] = field(default_factory=list)
    universe: list[dict[str, Any]] = field(default_factory=list)
    backtest_period: dict[str, Any] = field(default_factory=dict)
    confidence: float | None = None
    assumptions: list[str] = field(default_factory=list)

    @classmethod
    def from_spec(cls, spec: StrategySpec, prompt: str | None = None) -> "ResearchCandidate":
        return cls(
            prompt=prompt or spec.objective,
            hypothesis=spec.normalized_strategy,
            candidate_type=spec.strategy_type,
            signals=[spec.signal_logic] if spec.signal_logic else [],
            constraints=list(spec.risk_controls),
            universe=list(spec.universe),
            backtest_period=dict(spec.backtest_period),
            assumptions=list(spec.assumptions),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "research-candidate-1.0",
            "prompt": self.prompt,
            "hypothesis": self.hypothesis,
            "candidate_type": self.candidate_type,
            "signals": self.signals,
            "constraints": self.constraints,
            "universe": self.universe,
            "backtest_period": self.backtest_period,
            "confidence": self.confidence,
            "assumptions": self.assumptions,
        }


def validate_strategy_spec(spec: StrategySpec | Mapping[str, Any]) -> dict[str, Any]:
    """Run deterministic contract checks before code execution.

    Warnings describe missing research metadata. Errors indicate that generated
    code should not be executed until the contract is repaired.
    """
    normalized = spec if isinstance(spec, StrategySpec) else StrategySpec.from_dict(spec)
    issues: list[SpecIssue] = []

    required_text = {
        "strategy_name": normalized.strategy_name,
        "strategy_type": normalized.strategy_type,
        "signal_logic": normalized.signal_logic,
        "portfolio_construction": normalized.portfolio_construction,
        "validation_plan": normalized.validation_plan,
    }
    for field_name, value in required_text.items():
        if not str(value).strip():
            issues.append(SpecIssue("SPEC_REQUIRED", "error", f"缺少必填字段 {field_name}", field_name))

    if not normalized.universe:
        issues.append(SpecIssue("SPEC_UNIVERSE_EMPTY", "error", "候选标的池为空", "universe"))
    unresolved = [item for item in normalized.universe if str(item.get("symbol", "")).upper() in {"", "UNSPECIFIED", "待确认"} or str(item.get("symbol", "")).startswith("NAME:")]
    if unresolved:
        issues.append(SpecIssue("SPEC_UNIVERSE_UNRESOLVED", "error", "存在尚未映射到交易代码的标的", "universe"))

    if normalized.lookback <= 0:
        issues.append(SpecIssue("SPEC_LOOKBACK_INVALID", "error", "lookback 必须是正整数", "lookback"))
    if normalized.data_frequency.lower() not in ALLOWED_FREQUENCIES:
        issues.append(SpecIssue("SPEC_FREQUENCY_INVALID", "error", f"不支持的数据频率 {normalized.data_frequency}", "data_frequency"))

    execution = normalized.execution
    try:
        lot_size = float(execution.get("lot_size", 0))
    except (TypeError, ValueError):
        lot_size = 0
    if lot_size <= 0:
        issues.append(SpecIssue("SPEC_LOT_SIZE_INVALID", "error", "lot_size 必须是正数", "execution.lot_size"))
    try:
        slippage = float(execution.get("slippage", 0))
    except (TypeError, ValueError):
        slippage = -1
    if slippage < 0 or slippage >= 1:
        issues.append(SpecIssue("SPEC_SLIPPAGE_INVALID", "error", "slippage 必须在 0 到 1 之间", "execution.slippage"))
    if execution.get("signal_time") == "close" and execution.get("fill_time") in {None, "close", "same_bar"}:
        issues.append(SpecIssue("SPEC_SAME_BAR_FILL", "error", "收盘信号不能使用同一根 K 线成交", "execution.fill_time"))
    if "fees" not in execution:
        issues.append(SpecIssue("SPEC_COSTS_MISSING", "warning", "未声明佣金和税费参数", "execution.fees"))

    period = normalized.backtest_period
    start = period.get("start")
    end = period.get("end")
    if start and end:
        try:
            if date.fromisoformat(str(start)[:10]) > date.fromisoformat(str(end)[:10]):
                issues.append(SpecIssue("SPEC_PERIOD_REVERSED", "error", "回测起始日期晚于结束日期", "backtest_period"))
        except ValueError:
            issues.append(SpecIssue("SPEC_PERIOD_INVALID", "error", "回测日期必须使用 YYYY-MM-DD", "backtest_period"))
    else:
        issues.append(SpecIssue("SPEC_PERIOD_MISSING", "warning", "回测区间尚未完整指定", "backtest_period"))
    if not normalized.benchmark:
        issues.append(SpecIssue("SPEC_BENCHMARK_MISSING", "warning", "尚未指定比较基准", "benchmark"))
    if not normalized.validation_plan:
        issues.append(SpecIssue("SPEC_VALIDATION_PLAN_MISSING", "warning", "尚未声明样本外或稳健性验证计划", "validation_plan"))

    errors = [issue.as_dict() for issue in issues if issue.blocking]
    warnings = [issue.as_dict() for issue in issues if not issue.blocking]
    return {
        "schema_version": SCHEMA_VERSION,
        "valid": not errors,
        "overall": "BLOCK" if errors else ("WARN" if warnings else "PASS"),
        "errors": errors,
        "warnings": warnings,
        "issues": [issue.as_dict() for issue in issues],
        "fingerprint": normalized.fingerprint(),
    }


def canonicalize_strategy_spec(raw: Mapping[str, Any], *, prompt: str = "") -> tuple[StrategySpec, dict[str, Any]]:
    """Create a canonical spec and its validation report in one operation."""
    spec = StrategySpec.from_dict(raw, prompt=prompt)
    return spec, validate_strategy_spec(spec)

