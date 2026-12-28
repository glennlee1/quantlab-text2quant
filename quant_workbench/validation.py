"""Deterministic validation planning for Text2Quant research runs.

This module does not execute a strategy or claim that a backtest is robust.
It makes the validation contract explicit before execution so a user can see
which evidence is still missing.  The checks are deliberately independent of
LLM output and optional data packages.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Mapping


SCHEMA_VERSION = "validation-report-1.0"


@dataclass(frozen=True)
class ValidationFinding:
    code: str
    category: str
    status: str
    severity: str
    message: str
    recommendation: str
    evidence: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "category": self.category,
            "status": self.status,
            "severity": self.severity,
            "message": self.message,
            "recommendation": self.recommendation,
            "evidence": self.evidence or {},
        }


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).lower()


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _path(mapping: Mapping[str, Any], path: str, default: Any = None) -> Any:
    current: Any = mapping
    for part in path.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return default
        current = current[part]
    return current


def build_walk_forward_windows(
    start: Any,
    end: Any,
    *,
    train_fraction: float = 0.7,
    folds: int = 3,
) -> list[dict[str, str]]:
    """Return calendar windows for a research plan.

    The windows are planning metadata.  The backtest engine must execute each
    window separately before its metrics are treated as out-of-sample results.
    """
    first, last = _date(start), _date(end)
    if first is None or last is None or last <= first:
        return []
    total_days = (last - first).days + 1
    train_days = max(30, int(total_days * train_fraction))
    test_days = max(14, (total_days - train_days) // max(1, folds))
    windows: list[dict[str, str]] = []
    for fold in range(max(1, folds)):
        # Expanding-window walk-forward.  Each fold keeps the same origin and
        # advances the test interval, which yields multiple windows even when
        # the requested training fraction is large.
        train_end = first + timedelta(days=train_days + fold * test_days - 1)
        test_start = train_end + timedelta(days=1)
        test_end = min(last, test_start + timedelta(days=test_days - 1))
        if test_start > last:
            break
        windows.append(
            {
                    "train_start": first.isoformat(),
                "train_end": train_end.isoformat(),
                "test_start": test_start.isoformat(),
                "test_end": test_end.isoformat(),
            }
        )
        if test_end >= last:
            break
    return windows


def _add(findings: list[ValidationFinding], *args: Any, **kwargs: Any) -> None:
    findings.append(ValidationFinding(*args, **kwargs))


def build_validation_report(spec: Mapping[str, Any], manifest: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Build a deterministic pre-flight validation and anti-overfit report."""
    manifest = manifest if isinstance(manifest, Mapping) else {}
    findings: list[ValidationFinding] = []
    period = spec.get("backtest_period") if isinstance(spec.get("backtest_period"), Mapping) else {}
    period = period or (_path(manifest, "backtest_period", {}) if isinstance(_path(manifest, "backtest_period", {}), Mapping) else {})
    start = period.get("start")
    end = period.get("end")
    plan = _text(spec.get("validation_plan") or _path(manifest, "validation.plan", ""))
    method = _text(_path(manifest, "validation.method", ""))
    benchmark = spec.get("benchmark") or _path(manifest, "validation.benchmark")
    validation_text = f"{plan} {method}"
    walk_forward = any(token in validation_text for token in ("walk", "rolling", "样本外", "out_of_sample", "holdout"))
    windows = build_walk_forward_windows(start, end)

    if not walk_forward:
        _add(findings, "VAL-WF-001", "walk_forward", "WARN", "high", "没有明确的样本外或 walk-forward 验证方法", "指定冻结的样本外区间或滚动 walk-forward 方法")
    elif not windows:
        _add(findings, "VAL-WF-002", "walk_forward", "WARN", "high", "验证方法已声明，但回测日期不足以生成窗口", "补充有效的起止日期并单独执行每个测试窗口")
    else:
        _add(findings, "VAL-WF-000", "walk_forward", "PASS", "info", f"已生成 {len(windows)} 个 walk-forward 计划窗口", "回测引擎需要保存每个窗口的独立指标", {"windows": windows})

    benchmark_text = _text(benchmark).strip()
    if benchmark and benchmark_text not in {"待确认基准", "待确认", "unspecified", "tbd"}:
        _add(findings, "VAL-BM-000", "benchmark", "PASS", "info", f"已声明基准 {benchmark}", "保存基准的同口径数据快照并计算超额收益", {"benchmark": benchmark})
    else:
        _add(findings, "VAL-BM-001", "benchmark", "WARN", "medium", "没有声明比较基准", "指定市场基准、组合基准或现金收益基准")

    execution = spec.get("execution") if isinstance(spec.get("execution"), Mapping) else {}
    fees = execution.get("fees") if isinstance(execution.get("fees"), Mapping) else {}
    cost_values = [fees.get(key) for key in ("commission_rate", "stamp_tax_rate", "transfer_fee_rate", "min_commission")]
    slippage = execution.get("slippage")
    if fees and any(value not in (None, 0, "0", "0.0") for value in cost_values) and slippage not in (None, 0, "0", "0.0"):
        _add(findings, "VAL-COST-000", "cost_model", "PASS", "info", "交易成本和滑点已提供", "按市场和有效日期保存成本模型", {"fees": dict(fees), "slippage": slippage})
    else:
        _add(findings, "VAL-COST-001", "cost_model", "WARN", "high", "交易成本模型不完整或为零", "显式填写佣金、税费、滑点和最低佣金，并进行无成本对照")

    construction = _text(spec.get("portfolio_construction"))
    controls = _text(spec.get("risk_controls"))
    if any(token in f"{construction} {controls}" for token in ("capacity", "流动性", "turnover", "换手", "participation", "成交额", "volume")):
        _add(findings, "VAL-CAP-000", "capacity", "PASS", "info", "已声明容量或流动性约束", "保存成交量、参与率和拒单统计")
    else:
        _add(findings, "VAL-CAP-001", "capacity", "WARN", "medium", "没有看到容量或流动性约束", "增加成交量参与率、最小成交额和容量压力测试")

    derived = spec.get("derived_parameters") if isinstance(spec.get("derived_parameters"), Mapping) else {}
    trial_count = derived.get("trial_count", derived.get("optimization_trials", derived.get("n_trials", 1)))
    try:
        trial_count = int(trial_count or 1)
    except (TypeError, ValueError):
        trial_count = 1
    anti_overfit_text = _text(spec.get("validation_plan")) + " " + _text(spec.get("assumptions"))
    has_multiple_trials = trial_count > 1 or any(token in anti_overfit_text for token in ("grid", "参数搜索", "优化", "parameter"))
    has_statistical_controls = any(token in anti_overfit_text for token in ("dsr", "deflated", "pbo", "fdr", "newey", "多重检验"))
    if has_multiple_trials and not has_statistical_controls:
        _add(findings, "VAL-OA-001", "anti_overfit", "WARN", "high", "存在参数搜索或多次试验，但没有声明多重检验", "记录 trial_count，并加入 DSR、PBO、FDR 或等价的试验次数校正")
    else:
        _add(findings, "VAL-OA-000", "anti_overfit", "PASS", "info", "暂未发现未声明的多次试验风险", "记录每次试验和失败原因，避免只保留最优结果", {"trial_count": trial_count})

    parameter_grid = derived.get("parameter_grid") or derived.get("grid")
    if parameter_grid or has_multiple_trials:
        _add(findings, "VAL-PN-000", "parameter_neighborhood", "PASS", "info", "已声明参数搜索或参数邻域信息", "比较邻近参数的收益、回撤和换手稳定性")
    else:
        _add(findings, "VAL-PN-001", "parameter_neighborhood", "WARN", "medium", "没有参数邻域稳定性计划", "至少测试主参数上下 20% 的邻域并记录结果")

    data_text = " ".join(str(value) for value in (spec.get("data_requirements") or [])) + " " + _text(manifest)
    if any(token in data_text.lower() for token in ("point-in-time", "point in time", "as_of", "历史成分", "时点")):
        _add(findings, "VAL-PIT-000", "point_in_time", "PASS", "info", "已声明点时数据或历史成分要求", "保留数据快照和成分变更记录")
    else:
        _add(findings, "VAL-PIT-001", "point_in_time", "WARN", "high", "没有看到点时数据声明", "确认数据没有使用未来复权、未来成分或事后修订值")

    strategy_type = _text(spec.get("strategy_type", spec.get("strategy_family")))
    if strategy_type and any(token in strategy_type for token in ("factor", "多因子", "模型", "machine", "ml")):
        _add(findings, "VAL-MODEL-000", "model_risk", "WARN", "medium", "策略包含因子或模型成分", "增加特征版本、训练窗口、冻结模型和样本外推理记录")

    counts = {status: sum(1 for finding in findings if finding.status == status) for status in ("PASS", "WARN", "BLOCK")}
    score = max(0, min(100, 100 - counts["WARN"] * 8 - counts["BLOCK"] * 30))
    overall = "BLOCK" if counts["BLOCK"] else ("WARN" if counts["WARN"] else "PASS")
    return {
        "schema_version": SCHEMA_VERSION,
        "overall": overall,
        "score": score,
        "summary": {"pass": counts["PASS"], "warn": counts["WARN"], "block": counts["BLOCK"]},
        "checks": [finding.as_dict() for finding in findings],
        "walk_forward_windows": windows,
        "assumptions": [
            "本报告只生成验证计划和静态证据，不执行策略，也不替代实际样本外回测",
            "缺少数据级证据时保留 WARN 状态",
        ],
    }
