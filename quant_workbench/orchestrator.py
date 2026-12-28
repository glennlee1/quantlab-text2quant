from __future__ import annotations

import asyncio
import csv
import hashlib
import importlib.util
import json
import math
import os
import re
import sys
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .agent_prompts import backtester_prompt, coder_prompt, reviewer_prompt, strategist_prompt
from .codex_gateway import CodexGateway
from .rules import review_strategy
from .strategy_spec import ResearchCandidate, StrategySpec, validate_strategy_spec
from .validation import build_validation_report


_PACKAGE_RELIABILITY_REVIEW_PATH = Path(__file__).resolve().parent / "reliability_review.py"
_LEGACY_RELIABILITY_REVIEW_PATH = Path(__file__).resolve().parent.parent / "work" / "agents_review" / "reliability_review.py"


def _load_reliability_reviewer() -> Any | None:
    """Load the static reliability reviewer without making it a package dependency."""
    try:
        review_path = next(
            (path for path in (_PACKAGE_RELIABILITY_REVIEW_PATH, _LEGACY_RELIABILITY_REVIEW_PATH) if path.is_file()),
            None,
        )
        if review_path is None:
            return None
        module_name = "text2quant_reliability_review"
        module_spec = importlib.util.spec_from_file_location(module_name, review_path)
        if module_spec is None or module_spec.loader is None:
            return None
        module = importlib.util.module_from_spec(module_spec)
        # Dataclasses and a few standard-library helpers resolve the module
        # through sys.modules while the class body is being evaluated.
        # Register it before exec_module so dynamic loading behaves like a
        # regular import.
        sys.modules[module_name] = module
        module_spec.loader.exec_module(module)
        return module
    except Exception:
        # A missing optional reviewer must not stop strategy generation or the
        # legacy deterministic checks.
        return None


def _fallback_reliability_review(message: str, source_path: str) -> dict[str, Any]:
    """Return a review-shaped warning when the optional reviewer is unavailable."""
    finding = {
        "rule_id": "REVIEWER001",
        "category": "data_provenance",
        "severity": "medium",
        "status": "warn",
        "title": "Reliability reviewer unavailable",
        "message": message,
        "remediation": "Install or restore work/agents_review/reliability_review.py and rerun the static review.",
        "confidence": 1.0,
        "evidence": [{"kind": "source", "path": source_path}],
    }
    return {
        "schema_version": "1.0",
        "engine": {"name": "text2quant-financial-reliability-review", "execution": "static_only"},
        "input": {"strategy_path": source_path},
        "summary": {
            "overall_status": "warn",
            "severity_counts": {"medium": 1},
            "status_counts": {"pass": 0, "warn": 1, "fail": 0, "not_checked": 0},
            "by_category": {"data_provenance": {"pass": 0, "warn": 1, "fail": 0, "not_checked": 0}},
        },
        "findings": [finding],
        "assumptions": ["Reliability reviewer could not be loaded."],
    }


def _run_reliability_review(source: str, manifest: Any, source_path: str) -> dict[str, Any]:
    """Run the optional static reviewer, tolerating absent or invalid manifests."""
    reviewer = _load_reliability_reviewer()
    if reviewer is None:
        return _fallback_reliability_review("Static reliability reviewer could not be loaded.", source_path)
    safe_manifest = manifest if isinstance(manifest, Mapping) else {}
    try:
        result = reviewer.review_strategy(source, safe_manifest, source_path)
        if isinstance(result, dict):
            return result
        return _fallback_reliability_review("Static reliability reviewer returned an invalid result.", source_path)
    except Exception as exc:
        return _fallback_reliability_review(
            f"Static reliability reviewer failed safely: {type(exc).__name__}: {exc}", source_path
        )


def _reliability_findings_as_legacy(review: Mapping[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Map richer findings to the legacy checks, blocking issues, and warnings."""
    checks: list[dict[str, Any]] = []
    blocking: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    findings = review.get("findings", [])
    if not isinstance(findings, list):
        findings = []
    for finding in findings:
        if not isinstance(finding, Mapping):
            continue
        status = str(finding.get("status", "not_checked")).lower()
        if status not in {"pass", "warn", "fail", "not_checked"}:
            status = "not_checked"
        item = {
            "name": f"{finding.get('rule_id', 'reliability')}: {finding.get('title', 'Static reliability finding')}",
            "status": {"pass": "PASS", "warn": "WARN", "fail": "BLOCK", "not_checked": "NOT_CHECKED"}[status],
            "evidence": str(finding.get("message", "")),
            "recommendation": str(finding.get("remediation", "")),
            "category": str(finding.get("category", "")),
            "severity": str(finding.get("severity", "")),
            "confidence": finding.get("confidence"),
            "source": "reliability_review",
        }
        checks.append(item)
        if status == "fail":
            blocking.append(item)
        elif status == "warn":
            warnings.append(item)
    return checks, blocking, warnings


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _is_verified_etf_demo_request(prompt: str, period_preset: str = "10y") -> bool:
    """Return true only for the bundled ETF rotation example.

    Demo metrics are a verified artifact for that specific strategy. The same
    daily equity file can be sliced to the selected period. Showing it for an
    unrelated natural-language request would be misleading.
    """
    text = prompt.lower()
    tickers = ("510300", "518880", "513100", "159915", "512890")
    aliases = tickers + ("黄金", "纳指", "沪深300", "创业板", "红利低波")
    return "动量" in text and sum(alias in text for alias in aliases) >= 3


def _infer_frequency(request: str) -> tuple[str, str]:
    text = request.lower()
    if re.search(r"分钟|min|intraday|盘中|日内", text):
        return "minute", "按分钟数据生成信号，下一根可交易 bar 成交"
    if re.search(r"每月|月度|月末|monthly|month", text):
        return "1mo", "每月最后一个交易日收盘生成信号，下一交易日开盘调仓"
    if re.search(r"每周|周度|周末|weekly|week", text):
        return "1wk", "每周最后一个交易日收盘生成信号，下一交易日开盘调仓"
    if re.search(r"每个交易日|每日|日频|daily|day", text):
        return "1d", "每个交易日收盘生成信号，下一交易日开盘调仓"
    return "1d", "默认使用日线数据，收盘生成信号，下一交易日开盘调仓"


def _infer_lookback(request: str, frequency: str) -> tuple[int, bool]:
    text = request.lower()
    match = re.search(r"(?:过去|近|回看|lookback|window)\s*(\d+)\s*(?:个)?(交易日|日|天|周|月|年|day|days|week|weeks|month|months|year|years)?", text)
    if not match:
        # Also understand common shorthand such as 20日均线, 60日动量 and
        # 15分钟网格, where the window appears before the strategy keyword.
        match = re.search(r"(?<!\d)(\d+)\s*(交易日|日|天|周|月|年|分钟|min|day|days|week|weeks|month|months|year|years)", text)
    if not match:
        return (60 if frequency in {"1d", "1wk", "1mo"} else 20), False
    value = int(match.group(1))
    unit = (match.group(2) or "日").lower()
    if "分钟" in unit or unit == "min":
        return max(1, value), True
    if "周" in unit or "week" in unit:
        return max(1, value * 5), True
    if "月" in unit or "month" in unit:
        return max(1, value * 21), True
    if "年" in unit or "year" in unit:
        return max(1, value * 252), True
    return max(1, value), True


def _infer_parameters(request: str) -> dict[str, Any]:
    text = request.lower()
    parameters: dict[str, Any] = {}
    count = re.search(r"(?:前|top|持有|选取|选择)\s*(\d+)\s*(?:只|个|项|assets?|symbols?)?", text)
    if count:
        parameters["selection_count"] = int(count.group(1))
    for label, keys in (("stop_loss_pct", ("止损", "stop loss")), ("take_profit_pct", ("止盈", "take profit")), ("threshold_pct", ("阈值", "threshold"))):
        for key in keys:
            match = re.search(re.escape(key) + r"[^\d]{0,8}(\d+(?:\.\d+)?)\s*%?", text)
            if match:
                parameters[label] = float(match.group(1)) / 100
                break
    return parameters


def _infer_strategy_family(request: str) -> tuple[str, str]:
    text = request.lower()
    families = [
        (("网格", "grid"), "网格交易", "在预设价格区间按网格间距分批买入和卖出"),
        (("配对", "pairs", "统计套利", "statistical arbitrage"), "配对/统计套利", "比较相关资产的价差或协整残差，偏离阈值时建仓，回归时平仓"),
        (("均值回归", "mean reversion", "超跌", "反转"), "均值回归", "当价格或标准化因子偏离历史均值达到阈值时反向交易"),
        (("风险平价", "risk parity", "最小方差", "minimum variance"), "风险配置", "根据波动率和相关性计算目标权重并定期再平衡"),
        (("因子", "factor", "价值", "质量", "低波", "value", "quality"), "多因子", "计算因子暴露，标准化后按综合得分选取或加权持仓"),
        (("均线", "移动平均", "ma", "moving average", "趋势", "trend"), "趋势/均线", "使用短长周期均线或趋势过滤判断方向，信号与成交错开"),
        (("动量", "momentum", "强势", "涨幅", "相对强弱", "relative strength"), "动量", "计算过去窗口收益或相对强弱，买入排名靠前的资产并定期轮动"),
    ]
    for keywords, name, logic in families:
        if any(keyword in text for keyword in keywords):
            return name, logic
    return "规则驱动", "将用户描述转化为可计算的入场、持有、退出和再平衡条件，缺失部分交由用户确认"


def _extract_universe(request: str) -> tuple[list[dict[str, str]], str]:
    # Keep symbols supplied by the user.  Six-digit CN tickers and common
    # US/crypto tickers are handled without inventing a fixed ETF universe.
    found: list[str] = []
    for raw in re.findall(r"(?<!\d)(\d{6})(?:\.(SH|SZ|BJ))?\b", request, re.I):
        code, suffix = raw
        found.append(f"{code}.{(suffix or ('SH' if code.startswith(('5', '6')) else 'SZ')).upper()}")
    for raw in re.findall(r"(?<![A-Za-z0-9])([A-Z]{1,5}(?:[-/][A-Z]{2,5})?)(?![A-Za-z0-9])", request):
        if raw not in {"ETF", "MA", "RSI", "MACD", "ATR", "VWAP", "OOS", "CN", "USD"}:
            found.extend(raw.split("/") if "/" in raw else [raw])
    # Chinese names are retained as descriptive placeholders when no ticker is
    # supplied.  The planner must ask for a precise instrument list later.
    named = []
    for label in ("沪深300", "创业板", "黄金", "纳指", "红利", "白银", "原油", "债券", "可转债", "比特币", "以太坊"):
        if label in request:
            named.append({"symbol": f"NAME:{label}", "name": label})
    universe = []
    seen: set[str] = set()
    for symbol in found:
        if symbol not in seen:
            universe.append({"symbol": symbol, "name": symbol})
            seen.add(symbol)
    for item in named:
        if item["symbol"] not in seen:
            universe.append(item)
            seen.add(item["symbol"])
    if universe:
        return universe, "用户提供的标的将作为候选池，需在数据阶段映射到具体代码"
    return [{"symbol": "UNSPECIFIED", "name": "待用户确认的标的池"}], "输入未包含明确代码，策略设计 Agent 需要补充标的池"


def fallback_spec(request: str) -> dict[str, Any]:
    frequency, rebalance = _infer_frequency(request)
    lookback, explicit_window = _infer_lookback(request, frequency)
    family, family_logic = _infer_strategy_family(request)
    universe, universe_note = _extract_universe(request)
    derived_parameters = _infer_parameters(request)
    text = request.lower()
    if any(k in text for k in ("crypto", "加密", "比特币", "以太坊", "btc", "eth")):
        market = "Crypto"
        t_plus_one = False
        lot_size = 1
    elif any(k in text for k in ("美股", "纳斯达克", "标普", "us stock", "nyse", "nasdaq")) or any(item["symbol"] in {"AAPL", "MSFT", "SPY", "QQQ"} for item in universe):
        market = "US Equity"
        t_plus_one = False
        lot_size = 1
    elif any(k in text for k in ("a股", "沪深", "创业板", "上证", "深证", "股票")) or any("." in item["symbol"] for item in universe):
        market = "CN Equity/ETF"
        t_plus_one = True
        lot_size = 100
    else:
        market = "Multi-asset"
        t_plus_one = False
        lot_size = 1
    if family == "动量":
        signal_logic = f"{family_logic}，回看 {lookback} 个交易日，按得分排序后选择目标持仓"
    else:
        signal_logic = f"{family_logic}，默认回看 {lookback} 个交易日，形成可审计的数值信号"
    open_questions = ["请确认完整的标的代码、交易所和数据源"] if universe[0]["symbol"] == "UNSPECIFIED" else []
    if not explicit_window:
        open_questions.append("请确认信号窗口或参数是否需要网格搜索")
    open_questions.extend(["请确认目标持仓数量或权重约束", "请确认样本外区间、基准和是否允许空仓"])
    normalized = f"在{market}候选池上使用{family}规则，基于{lookback}个交易日窗口生成信号，按{rebalance}执行，并在回测中显式计入费用、滑点和交易限制。"
    signal_features = [f"{family}信号窗口 {lookback} 个交易日", "只使用当前及历史可获得数据", "记录每次信号、目标权重和成交原因"]
    return {
        "strategy_name": f"{market} {family}策略",
        "strategy_type": family,
        "strategy_family": family,
        "objective": request,
        "normalized_strategy": normalized,
        "market": market,
        "universe": universe,
        "data_frequency": frequency,
        "lookback": lookback,
        "signal_features": signal_features,
        "signal_logic": signal_logic,
        "portfolio_construction": f"默认等权配置目标持仓，目标数量为 {derived_parameters.get('selection_count', '待确认')}，现金保留并允许因交易限制无法成交",
        "rebalance": rebalance,
        "execution": {"signal_time": "close", "fill_time": "next_open", "lot_size": lot_size, "t_plus_one": t_plus_one, "fees": {"commission_rate": 0.0003 if market != "CN Equity/ETF" else 0.0002, "min_commission": 5 if market == "CN Equity/ETF" else 0, "stamp_tax_rate": 0.0005 if market == "CN Equity/ETF" else 0}, "slippage": 0.0005},
        "risk_controls": ["单标的权重和组合总杠杆需要显式约束", "停牌、涨跌停、流动性不足时不成交", "回测中保留现金并记录所有拒单原因"],
        "benchmark": universe[0]["symbol"] if universe[0]["symbol"] != "UNSPECIFIED" else "待确认基准",
        "data_requirements": ["OHLCV 行情和交易日历", "复权因子、分红和拆分事件", "停牌、涨跌停和可交易状态"],
        "validation_plan": "保留样本外区间，和指定基准比较，并进行成本、滑点和参数扰动压力测试",
        "explainability_notes": "结果应记录信号值、入选原因、目标权重、成交价格和拒单原因",
        "derived_parameters": derived_parameters | {"lookback_bars": lookback, "rebalance_frequency": frequency, "default_max_position_weight": 0.5},
        "assumptions": [universe_note, "信号只使用当时及以前的数据", "成交价格使用下一交易日可获得的价格，费用和滑点显式计入"],
        "open_questions": open_questions,
    }


def fallback_code(spec: dict[str, Any]) -> str:
    symbols = [item.get("symbol", "UNSPECIFIED") for item in spec.get("universe", []) if isinstance(item, Mapping)] or ["UNSPECIFIED"]
    lookback = int(spec.get("lookback", 60) or 60)
    family = str(spec.get("strategy_family", "规则驱动"))
    derived = spec.get("derived_parameters") if isinstance(spec.get("derived_parameters"), Mapping) else {}
    top_k = int(derived.get("top_k", derived.get("max_positions", 2)) or 2)
    max_position_weight = float(derived.get("default_max_position_weight", 1.0 / max(top_k, 1)) or (1.0 / max(top_k, 1)))
    execution = spec.get("execution") if isinstance(spec.get("execution"), Mapping) else {}
    fees = execution.get("fees") if isinstance(execution.get("fees"), Mapping) else {}
    symbols_literal = repr(symbols)
    family_literal = repr(family)
    t_plus_one_literal = repr(bool(execution.get("t_plus_one", False)))
    lot_size_literal = repr(int(execution.get("lot_size", 1) or 1))
    commission_literal = repr(float(fees.get("commission_rate", 0.0) or 0.0))
    slippage_literal = repr(float(execution.get("slippage", 0.0) or 0.0))
    top_k_literal = repr(max(1, min(top_k, len(symbols))))
    max_position_literal = repr(max(0.0, min(max_position_weight, 1.0)))
    return f'''from akquant import Bar, Strategy
from math import isfinite


class Text2QuantStrategy(Strategy):
    """Auditable {family} strategy generated from a StrategySpec.

    The signal is calculated from the current bar and historical bars only.
    The engine executes target weights using the configured next-open fill rule.
    No future bars, forward fills, network calls, or file writes are used here.
    """

    symbols = {symbols_literal}
    lookback = {lookback}
    strategy_family = {family_literal}
    top_k = {top_k_literal}
    max_position_weight = {max_position_literal}

    def on_start(self):
        self.history = {{symbol: [] for symbol in self.symbols}}
        self.volumes = {{symbol: [] for symbol in self.symbols}}
        self.last_rebalance = None
        self._timestamp_symbols = set()
        self._timestamp = None
        self.signal_log = []
        self.rejected_orders = []
        self.commission_rate = {commission_literal}
        self.slippage = {slippage_literal}
        self.t_plus_one = {t_plus_one_literal}
        self.lot_size = {lot_size_literal}

    @staticmethod
    def _number(value):
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
        return value if isfinite(value) else None

    def _score(self, values):
        """Return one point-in-time score. None means insufficient history."""
        if len(values) < self.lookback:
            return None
        window = values[-self.lookback:]
        recent = window[-1]
        anchor = window[0]
        if anchor is None or recent is None or anchor == 0:
            return None
        if self.strategy_family == "均值回归":
            average = sum(window) / len(window)
            return (average - recent) / average if average else None
        if self.strategy_family in ("趋势/均线", "趋势", "均线"):
            short = max(2, self.lookback // 3)
            fast = sum(values[-short:]) / short
            slow = sum(window) / len(window)
            return fast / slow - 1.0 if slow else None
        return recent / anchor - 1.0

    def _tradeable(self, bar):
        """Apply available venue flags without assuming optional Bar fields."""
        if getattr(bar, "suspended", False) or getattr(bar, "is_tradable", True) is False:
            return False
        volume = self._number(getattr(bar, "volume", None))
        return volume is None or volume > 0

    def _rebalance_due(self, timestamp, symbol):
        # AKQuant may deliver one Bar per symbol. Wait until the current
        # timestamp has supplied every configured symbol so ranking does not
        # accidentally use a mixture of current and stale closes.
        if timestamp != self._timestamp:
            self._timestamp = timestamp
            self._timestamp_symbols = set()
        self._timestamp_symbols.add(symbol)
        if len(self._timestamp_symbols) < len(self.symbols):
            return False
        if timestamp == self.last_rebalance or not self.is_rebalance_day(timestamp):
            return False
        self.last_rebalance = timestamp
        return True

    def _rank(self):
        scores = {{symbol: self._score(values) for symbol, values in self.history.items()}}
        ranked = sorted(
            ((symbol, score) for symbol, score in scores.items() if score is not None),
            key=lambda item: item[1], reverse=True,
        )
        return scores, ranked[:self.top_k]

    def _target_weights(self, leaders):
        if not leaders:
            return {{symbol: 0.0 for symbol in self.symbols}}
        equal_weight = min(1.0 / len(leaders), self.max_position_weight)
        return {{symbol: (equal_weight if symbol in leaders else 0.0) for symbol in self.symbols}}

    def on_bar(self, bar: Bar):
        if bar.symbol not in self.history:
            return
        close = self._number(getattr(bar, "close", None))
        if close is None or not self._tradeable(bar):
            self.rejected_orders.append({{"symbol": bar.symbol, "timestamp": bar.timestamp, "reason": "untradeable_bar"}})
            return
        self.history[bar.symbol].append(close)
        self.volumes[bar.symbol].append(self._number(getattr(bar, "volume", None)))
        if not self._rebalance_due(bar.timestamp, bar.symbol):
            return
        scores, ranked = self._rank()
        leaders = [symbol for symbol, _score in ranked]
        weights = self._target_weights(leaders)
        self.signal_log.append({{
            "timestamp": bar.timestamp,
            "scores": scores,
            "selected": leaders,
            "target_weights": weights,
        }})
        # Signals are generated on this bar. The configured engine fill rule
        # controls when these target orders become positions.
        for symbol in self.symbols:
            self.order_target_percent(target_percent=weights[symbol], symbol=symbol)
'''


def apply_config_overrides(spec: Mapping[str, Any], overrides: Mapping[str, Any] | None) -> dict[str, Any]:
    """Apply explicit workbench edits to the canonical planner payload.

    The editable config is intentionally narrow. Only fields that have a clear
    StrategySpec meaning are accepted, and nested execution/cost values are
    copied instead of replacing the planner's remaining defaults.
    """
    result = dict(spec)
    if not isinstance(overrides, Mapping):
        return result

    if isinstance(overrides.get("universe"), list):
        universe: list[dict[str, Any]] = []
        for item in overrides["universe"]:
            if isinstance(item, Mapping):
                symbol = str(item.get("symbol") or item.get("name") or "").strip()
                name = str(item.get("name") or symbol).strip()
            else:
                symbol = str(item).strip()
                name = symbol
            if symbol:
                universe.append({"symbol": symbol, "name": name})
        if universe:
            result["universe"] = universe

    if overrides.get("lookback") is not None:
        try:
            result["lookback"] = max(1, min(int(overrides["lookback"]), 10000))
        except (TypeError, ValueError):
            pass
    if isinstance(overrides.get("data_frequency"), str) and overrides["data_frequency"].strip():
        result["data_frequency"] = overrides["data_frequency"].strip()
    if isinstance(overrides.get("benchmark"), str):
        result["benchmark"] = overrides["benchmark"].strip() or None

    derived = dict(result.get("derived_parameters") or {}) if isinstance(result.get("derived_parameters"), Mapping) else {}
    if result.get("lookback") is not None:
        derived["lookback_bars"] = result["lookback"]
    if isinstance(overrides.get("rebalance_frequency"), str) and overrides["rebalance_frequency"].strip():
        frequency = overrides["rebalance_frequency"].strip()
        derived["rebalance_frequency"] = frequency
        labels = {"1d": "每日", "1wk": "每周", "1mo": "每月"}
        result["rebalance"] = f"{labels.get(frequency, frequency)}调仓，信号与成交时点分离"
    if overrides.get("max_position_weight") is not None:
        try:
            max_weight = max(0.0, min(float(overrides["max_position_weight"]), 1.0))
            derived["default_max_position_weight"] = max_weight
            result["portfolio_construction"] = f"按策略信号建仓，单标的最大权重 {max_weight:.2%}"
        except (TypeError, ValueError):
            pass
    result["derived_parameters"] = derived

    if overrides.get("allow_cash") is not None:
        risk_controls = [item for item in result.get("risk_controls", []) if isinstance(item, str)]
        risk_controls = [item for item in risk_controls if "空仓" not in item]
        risk_controls.append("允许空仓，未满足信号时保留现金" if bool(overrides["allow_cash"]) else "必须保持目标仓位，禁止因无信号主动空仓")
        result["risk_controls"] = risk_controls

    execution = dict(result.get("execution") or {}) if isinstance(result.get("execution"), Mapping) else {}
    for key in ("signal_time", "fill_time", "t_plus_one", "lot_size", "slippage"):
        if key in overrides and overrides[key] is not None:
            execution[key] = overrides[key]
    if isinstance(overrides.get("execution"), Mapping):
        for key in ("signal_time", "fill_time", "t_plus_one", "lot_size", "slippage"):
            if key in overrides["execution"] and overrides["execution"][key] is not None:
                execution[key] = overrides["execution"][key]
        if isinstance(overrides["execution"].get("fees"), Mapping):
            fees = dict(execution.get("fees") or {}) if isinstance(execution.get("fees"), Mapping) else {}
            for key in ("commission_rate", "stamp_tax_rate", "transfer_fee_rate", "min_commission"):
                if key in overrides["execution"]["fees"] and overrides["execution"]["fees"][key] is not None:
                    fees[key] = overrides["execution"]["fees"][key]
            execution["fees"] = fees
    result["execution"] = execution

    if isinstance(overrides.get("backtest_period"), Mapping):
        result["backtest_period"] = dict(overrides["backtest_period"])
    return result


def _strategy_code_is_complete(code: str) -> bool:
    """Reject empty or placeholder agent output before it reaches the editor."""
    normalized = str(code or "").lower()
    required = (
        "class text2quantstrategy",
        "def on_start",
        "def on_bar",
        "def _score",
        "order_target_percent",
        "target_weights",
    )
    placeholders = ("todo", "pass  #", "skeleton", "not implemented")
    return len(code.strip()) >= 1800 and all(item in normalized for item in required) and not any(item in normalized for item in placeholders)


def enrich_spec(spec: dict[str, Any], request: str) -> dict[str, Any]:
    """Add missing quant-language fields without replacing the model's intent."""
    defaults = fallback_spec(request)
    enriched = dict(spec)
    for key, value in defaults.items():
        if key not in enriched or enriched[key] is None:
            enriched[key] = value
    return enriched


@dataclass
class Job:
    id: str
    prompt: str
    demo: bool
    execute: bool
    period_start: str | None = None
    period_end: str | None = None
    period_preset: str = "10y"
    confirmations: list[str] = field(default_factory=list)
    config_overrides: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=_now)
    status: str = "queued"
    events: list[dict[str, Any]] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    def event(self, stage: str, status: str, message: str, **extra: Any) -> None:
        item = {"time": _now(), "stage": stage, "status": status, "message": message}
        item.update(extra)
        self.events.append(item)


class Orchestrator:
    def __init__(self, workbench_root: Path, quantlab_root: Path):
        self.workbench_root = Path(workbench_root).resolve()
        self.quantlab_root = Path(quantlab_root).resolve()
        self.jobs: dict[str, Job] = {}
        self.gateway = CodexGateway(self.quantlab_root)

    async def start(
        self,
        prompt: str,
        *,
        demo: bool = True,
        execute: bool = False,
        period_start: str | None = None,
        period_end: str | None = None,
        period_preset: str = "10y",
        confirmations: list[str] | None = None,
        config_overrides: Mapping[str, Any] | None = None,
    ) -> Job:
        job = Job(
            uuid.uuid4().hex[:12],
            prompt.strip(),
            demo,
            execute,
            period_start,
            period_end,
            period_preset,
            list(confirmations or []),
            dict(config_overrides or {}),
        )
        self.jobs[job.id] = job
        asyncio.create_task(self.run(job))
        return job

    async def run(self, job: Job) -> None:
        run_dir = self.workbench_root / "runs" / job.id
        run_dir.mkdir(parents=True, exist_ok=True)
        try:
            job.status = "running"
            job.event("orchestrator", "running", "已创建独立研究任务")

            strategy_request = job.prompt
            if job.confirmations:
                strategy_request += "\n\n用户已确认以下研究口径，请将其写入策略规格并据此继续\n" + "\n".join(f"- {item}" for item in job.confirmations)

            job.event("strategist", "running", "策略设计 Agent 正在拆解自然语言需求")
            spec_result = await self.gateway.ask(strategist_prompt(strategy_request, job.period_start, job.period_end), use_user_config=True)
            spec = spec_result.parsed or fallback_spec(strategy_request)
            if not isinstance(spec, dict) or not isinstance(spec.get("universe"), list):
                spec = fallback_spec(strategy_request)
            else:
                spec = enrich_spec(spec, strategy_request)
            spec = apply_config_overrides(spec, job.config_overrides)
            spec["backtest_period"] = {
                "preset": job.period_preset,
                "start": job.period_start,
                "end": job.period_end,
            }
            # Normalize the planner payload before handing it to the coder.
            # Every downstream artifact now points at one canonical contract.
            strategy_spec = StrategySpec.from_dict(spec, prompt=job.prompt)
            spec = strategy_spec.to_dict()
            spec_validation = validate_strategy_spec(strategy_spec)
            candidate = ResearchCandidate.from_spec(strategy_spec, job.prompt)
            spec["strategy_spec_fingerprint"] = strategy_spec.fingerprint()
            spec["spec_validation"] = spec_validation
            job.data["research_candidate"] = candidate.to_dict()
            job.data["spec_validation"] = spec_validation
            job.data["spec"] = spec
            job.event(
                "strategist",
                "completed" if spec_validation["overall"] != "BLOCK" else "blocked",
                "已生成并校验 StrategySpec",
                duration_s=spec_result.duration_s,
                fallback=not bool(spec_result.parsed),
                fingerprint=strategy_spec.fingerprint(),
                validation=spec_validation["overall"],
            )

            job.event("grounding", "running", "数据契约 Agent 正在确认数据源、点时口径和交易规则")

            job.event("coder", "running", "代码 Agent 正在生成可审阅的策略文件")
            code_result = await self.gateway.ask(coder_prompt(spec), use_user_config=True)
            code_payload = code_result.parsed if isinstance(code_result.parsed, Mapping) else {}
            code = str(code_payload.get("code", ""))
            code_fallback = not _strategy_code_is_complete(code)
            if code_fallback:
                code = fallback_code(spec)
                code_payload = {"code": code, "filename": "text2quant_strategy.py", "entrypoint": "Text2QuantStrategy", "dependencies": ["akquant"], "notes": ["Agent 输出未满足完整策略代码门槛，使用可审阅的受控策略实现"]}
            filename = re.sub(r"[^A-Za-z0-9_.-]", "_", str(code_payload.get("filename", "text2quant_strategy.py")))
            if not filename.endswith(".py"):
                filename += ".py"
            strategy_dir = self.quantlab_root / "strategies" / "text2quant"
            strategy_dir.mkdir(parents=True, exist_ok=True)
            strategy_path = strategy_dir / f"{job.id}_{filename}"
            strategy_path.write_text(code, encoding="utf-8")
            job.data["code"] = code
            job.data["strategy_path"] = str(strategy_path)
            job.event("coder", "completed", "策略文件已保存到 QuantLab 项目目录", path=str(strategy_path), duration_s=code_result.duration_s, fallback=code_fallback)

            execution = spec.get("execution") if isinstance(spec.get("execution"), Mapping) else {}
            fees = execution.get("fees") if isinstance(execution.get("fees"), Mapping) else {}
            slippage = execution.get("slippage", 0.0)
            strategy_sha256 = hashlib.sha256(code.encode("utf-8")).hexdigest()
            spec_sha256 = hashlib.sha256(strategy_spec.canonical_json().encode("utf-8")).hexdigest()
            period = spec.get("backtest_period") if isinstance(spec.get("backtest_period"), Mapping) else {}
            validation_plan = str(spec.get("validation_plan", "待确认样本外区间和基准"))
            manifest = {
                "schema_version": "backtest-manifest-1",
                "strategy_spec_schema": strategy_spec.schema_version,
                "strategy_spec_fingerprint": strategy_spec.fingerprint(),
                "research_candidate": candidate.to_dict(),
                "job_id": job.id,
                "created_at": job.created_at,
                "prompt": job.prompt,
                "confirmed_assumptions": job.confirmations,
                "config_overrides": job.config_overrides,
                "strategy_path": str(strategy_path),
                "requested_by": "local_text2quant",
                "engine": "AKQuant",
                "execution_requested": job.execute,
                "backtest_period": spec.get("backtest_period"),
                "artifacts": {
                    "strategy_sha256": strategy_sha256,
                    "spec_sha256": spec_sha256,
                    "data_snapshot_id": "local_quantlab_bundle",
                    "immutable": False,
                },
                "market": spec.get("market", "CN ETF"),
                "strategy": {
                    "name": spec.get("strategy_name"),
                    "type": spec.get("strategy_type", spec.get("strategy_family", "规则驱动")),
                    "normalized": spec.get("normalized_strategy", spec.get("objective", job.prompt)),
                    "lookback_bars": spec.get("lookback"),
                    "signal_logic": spec.get("signal_logic"),
                    "rebalance": spec.get("rebalance"),
                },
                "data_source": "AKTools/AKShare",
                "data_version": "local_quantlab_bundle",
                "timezone": "Asia/Shanghai",
                "frequency": spec.get("data_frequency", "1d"),
                "universe": {
                    "mode": "fixed_symbols",
                    "symbols": [item.get("symbol") for item in spec.get("universe", []) if isinstance(item, Mapping)],
                    "point_in_time": False,
                    "delisted_included": False,
                },
                "timing": {
                    "signal_uses_close": execution.get("signal_time") == "close",
                    "execution_delay_bars": 1 if execution.get("fill_time") == "next_open" else None,
                    "fill_price": execution.get("fill_time", "next_open"),
                },
                "corporate_actions": {
                    "price_adjustment": "raw_with_events",
                    "dividends": True,
                    "splits": True,
                },
                "market_rules": {
                    "limit_up_down": "exchange_calendar",
                    "suspension": "no_trade_hold",
                    "t_plus_one": bool(execution.get("t_plus_one", True)),
                    "sellable_after_days": 1 if execution.get("t_plus_one", True) else 0,
                },
                "transaction_costs": {
                    "enabled": True,
                    "commission_rate": fees.get("commission_rate", 0.0),
                    "stamp_tax_rate": fees.get("stamp_tax_rate", 0.0),
                    "transfer_fee_rate": fees.get("transfer_fee_rate", 0.0),
                    "min_commission": fees.get("min_commission", 0.0),
                    "lot_size": execution.get("lot_size", 1),
                    "slippage": slippage,
                },
                "explainability": {
                    "signals_recorded": False,
                    "rationale": False,
                    "model_version": "none",
                },
                "validation": {
                    "plan": validation_plan,
                    "method": "walk-forward / holdout dates pending user confirmation",
                    "out_of_sample_start": period.get("out_of_sample_start"),
                    "out_of_sample_end": period.get("out_of_sample_end"),
                    "benchmark": spec.get("benchmark"),
                    "strategy_spec": spec_validation,
                },
            }
            validation_report = build_validation_report(spec, manifest)
            manifest["validation"]["deterministic_report"] = validation_report
            job.data["validation"] = validation_report
            (run_dir / "run_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            job.event(
                "grounding",
                "completed",
                "数据与验证契约已生成",
                validation=validation_report.get("overall"),
                windows=len(validation_report.get("walk_forward_windows", [])),
            )

            job.event("reviewer", "running", "可靠性 Agent 正在检查未来函数和交易规则")
            local_review = review_strategy(code, spec)
            reliability_review = _run_reliability_review(code, manifest, str(strategy_path))
            llm_review_result = await self.gateway.ask(reviewer_prompt(spec, code, manifest), use_user_config=True)
            llm_review = llm_review_result.parsed or {"overall": "WARN", "score": local_review["score"], "blocking_issues": [], "warnings": [{"name": "LLM 审查", "status": "WARN", "evidence": "无法解析结构化审查结果", "recommendation": "人工查看代码和数据口径"}], "checks": []}
            review = self._merge_reviews(local_review, llm_review, reliability_review)
            review = self._merge_spec_validation(review, spec_validation)
            review = self._merge_validation_report(review, validation_report)
            job.data["review"] = review
            (run_dir / "review.json").write_text(json.dumps(review, ensure_ascii=False, indent=2), encoding="utf-8")
            job.event("reviewer", "completed" if review["overall"] != "BLOCK" else "blocked", f"可靠性审查结果 {review['overall']}", score=review["score"], checks=len(review["checks"]))
            job.event("validator", "completed" if validation_report.get("overall") != "BLOCK" else "blocked", "稳健性验证门禁已完成", score=validation_report.get("score"), checks=len(validation_report.get("checks", [])))

            if job.demo and _is_verified_etf_demo_request(job.prompt, job.period_preset):
                job.event("backtester", "completed", "演示模式使用已验证的本地 ETF 回测结果，没有再次执行策略代码")
                job.data["backtest"] = self._demo_backtest(job.period_start, job.period_end)
            elif job.demo:
                job.event("backtester", "waiting", "当前自然语言策略没有匹配已验证演示数据，等待用户允许本地回测")
                job.data["backtest"] = {
                    "status": "WAITING_CONFIRMATION",
                    "metrics": {},
                    "warnings": ["演示结果只适用于内置 ETF 动量示例。请勾选允许本地执行策略代码，使用当前生成策略进行回测"],
                }
            elif not job.execute:
                job.event("backtester", "waiting", "已生成策略和审查结果，等待用户允许执行本地回测")
                job.data["backtest"] = {"status": "WAITING_CONFIRMATION", "metrics": {}, "warnings": ["未执行策略代码"]}
            elif review["overall"] == "BLOCK":
                job.event("backtester", "blocked", "可靠性审查阻断回测")
                job.data["backtest"] = {"status": "BLOCKED", "metrics": {}, "warnings": ["请先修复阻断问题"]}
            else:
                job.event("backtester", "running", "模拟回测 Agent 正在通过本地 Codex 调用 AKTools 和 AKQuant")
                result = await self.gateway.ask(backtester_prompt(str(strategy_path), spec, str(run_dir)), write=True, use_user_config=True)
                backtest = result.parsed or {"status": "UNKNOWN", "raw": result.text, "warnings": [result.stderr[-800:]]}
                if isinstance(backtest, dict) and not backtest.get("equity_series"):
                    series = self._load_equity_series(run_dir)
                    if series:
                        backtest["equity_series"] = series
                if isinstance(backtest, dict) and isinstance(backtest.get("equity_series"), list) and not backtest.get("metrics"):
                    derived_metrics = self._metrics_from_equity_series(backtest["equity_series"])
                    if derived_metrics:
                        backtest["metrics"] = derived_metrics
                job.data["backtest"] = backtest
                job.event("backtester", "completed", "回测 Agent 已返回结果", duration_s=result.duration_s)

            (run_dir / "job.json").write_text(json.dumps(job.data, ensure_ascii=False, indent=2), encoding="utf-8")
            job.status = "completed"
            job.event("orchestrator", "completed", "Text2Quant 研究闭环已完成")
        except Exception as exc:
            job.status = "failed"
            job.error = f"{type(exc).__name__}: {exc}"
            job.event("orchestrator", "failed", job.error)

    @staticmethod
    def _read_json_file(path: Path) -> dict[str, Any]:
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except (OSError, UnicodeError, json.JSONDecodeError):
            return {}

    @staticmethod
    def _summary_from_files(run_id: str, run_dir: Path) -> dict[str, Any]:
        manifest = Orchestrator._read_json_file(run_dir / "run_manifest.json")
        job_data = Orchestrator._read_json_file(run_dir / "job.json")
        review = Orchestrator._read_json_file(run_dir / "review.json")
        backtest = job_data.get("backtest") if isinstance(job_data.get("backtest"), Mapping) else {}
        spec = job_data.get("spec") if isinstance(job_data.get("spec"), Mapping) else {}
        if not spec:
            strategy = manifest.get("strategy") if isinstance(manifest.get("strategy"), Mapping) else {}
            spec = {"strategy_name": strategy.get("name"), "strategy_type": strategy.get("type"), "market": manifest.get("market")}
        return {
            "run_id": run_id,
            "status": "completed" if job_data else "prepared",
            "created_at": manifest.get("created_at"),
            "prompt": manifest.get("prompt"),
            "strategy_name": spec.get("strategy_name"),
            "strategy_type": spec.get("strategy_type", spec.get("strategy_family")),
            "market": spec.get("market", manifest.get("market")),
            "period": manifest.get("backtest_period"),
            "review_overall": review.get("overall"),
            "review_score": review.get("score"),
            "backtest_status": backtest.get("status"),
            "metrics": backtest.get("metrics", {}),
            "strategy_spec_fingerprint": manifest.get("strategy_spec_fingerprint"),
            "path": str(run_dir),
        }

    def list_run_summaries(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return recent in-memory and persisted runs for the workbench history."""
        summaries: dict[str, dict[str, Any]] = {}
        for job in self.jobs.values():
            spec = job.data.get("spec") if isinstance(job.data.get("spec"), Mapping) else {}
            backtest = job.data.get("backtest") if isinstance(job.data.get("backtest"), Mapping) else {}
            review = job.data.get("review") if isinstance(job.data.get("review"), Mapping) else {}
            summaries[job.id] = {
                "run_id": job.id,
                "status": job.status,
                "created_at": job.created_at,
                "prompt": job.prompt,
                "strategy_name": spec.get("strategy_name"),
                "strategy_type": spec.get("strategy_type", spec.get("strategy_family")),
                "market": spec.get("market"),
                "period": spec.get("backtest_period"),
                "review_overall": review.get("overall"),
                "review_score": review.get("score"),
                "backtest_status": backtest.get("status"),
                "metrics": backtest.get("metrics", {}),
                "strategy_spec_fingerprint": spec.get("strategy_spec_fingerprint"),
                "path": str(self.workbench_root / "runs" / job.id),
            }
        runs_root = self.workbench_root / "runs"
        if runs_root.exists():
            run_dirs = sorted((path for path in runs_root.iterdir() if path.is_dir()), key=lambda path: path.stat().st_mtime, reverse=True)
            for run_dir in run_dirs:
                if run_dir.name not in summaries:
                    summaries[run_dir.name] = self._summary_from_files(run_dir.name, run_dir)
        return sorted(summaries.values(), key=lambda item: str(item.get("created_at") or ""), reverse=True)[: max(1, min(limit, 200))]

    def get_run_detail(self, run_id: str) -> dict[str, Any] | None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", run_id):
            return None
        job = self.jobs.get(run_id)
        run_dir = self.workbench_root / "runs" / run_id
        if job is not None:
            return {
                "run_id": job.id,
                "status": job.status,
                "prompt": job.prompt,
                "created_at": job.created_at,
                "events": job.events,
                "data": job.data,
                "error": job.error,
                "confirmations": job.confirmations,
                "manifest": self._read_json_file(run_dir / "run_manifest.json"),
            }
        if not run_dir.is_dir():
            return None
        return {
            "run_id": run_id,
            "status": "completed" if (run_dir / "job.json").exists() else "prepared",
            "events": [],
            "data": self._read_json_file(run_dir / "job.json"),
            "review": self._read_json_file(run_dir / "review.json"),
            "manifest": self._read_json_file(run_dir / "run_manifest.json"),
        }

    def list_strategies(self, limit: int = 100) -> list[dict[str, Any]]:
        root = self.quantlab_root / "strategies" / "text2quant"
        if not root.exists():
            return []
        result: list[dict[str, Any]] = []
        for path in sorted(root.glob("*.py"), key=lambda item: item.stat().st_mtime, reverse=True)[: max(1, min(limit, 200))]:
            try:
                result.append({"name": path.name, "path": str(path), "size": path.stat().st_size, "modified_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()})
            except OSError:
                continue
        return result

    @staticmethod
    def _merge_reviews(local: dict[str, Any], llm: dict[str, Any], reliability: dict[str, Any] | None = None) -> dict[str, Any]:
        checks = list(local.get("checks", []))
        checks.extend(llm.get("checks", []))
        blocking = list(local.get("blocking_issues", [])) + list(llm.get("blocking_issues", []))
        warnings = list(local.get("warnings", [])) + list(llm.get("warnings", []))
        reliability_review = reliability if isinstance(reliability, Mapping) else None
        reliability_checks: list[dict[str, Any]] = []
        reliability_blocking: list[dict[str, Any]] = []
        reliability_warnings: list[dict[str, Any]] = []
        if reliability_review is not None:
            reliability_checks, reliability_blocking, reliability_warnings = _reliability_findings_as_legacy(reliability_review)
            checks.extend(reliability_checks)
            blocking.extend(reliability_blocking)
            warnings.extend(reliability_warnings)
        overall = "BLOCK" if blocking else ("WARN" if warnings else "PASS")
        merged = {
            "overall": overall,
            # Keep the historical score calculation stable. The richer review
            # is retained below with severity and confidence details.
            "score": min(local.get("score", 0), llm.get("score", 100)),
            "blocking_issues": blocking,
            "warnings": warnings,
            "checks": checks,
        }
        if reliability_review is not None:
            # Keep both deterministic engines independently auditable while
            # exposing the richer reviewer output without replacing rules.py.
            merged["deterministic"] = {"rules": local, "reliability": reliability_review}
            merged["rules_review"] = local
            merged["reliability_review"] = reliability_review
        return merged

    @staticmethod
    def _merge_spec_validation(review: dict[str, Any], validation: Mapping[str, Any]) -> dict[str, Any]:
        """Expose canonical-spec contract failures in the regular review payload."""
        merged = dict(review)
        checks = list(merged.get("checks", []))
        blocking = list(merged.get("blocking_issues", []))
        warnings = list(merged.get("warnings", []))
        for issue in validation.get("issues", []) if isinstance(validation, Mapping) else []:
            if not isinstance(issue, Mapping):
                continue
            status = "BLOCK" if issue.get("blocking") else "WARN"
            item = {
                "name": f"StrategySpec: {issue.get('code', 'contract')}",
                "status": status,
                "evidence": str(issue.get("message", "")),
                "recommendation": "修复 StrategySpec 后重新生成策略" if status == "BLOCK" else "补充字段或在研究报告中说明假设",
                "category": "strategy_spec",
                "path": issue.get("path", ""),
                "source": "strategy_spec_validator",
            }
            checks.append(item)
            (blocking if status == "BLOCK" else warnings).append(item)
        merged["checks"] = checks
        merged["blocking_issues"] = blocking
        merged["warnings"] = warnings
        merged["overall"] = "BLOCK" if blocking else ("WARN" if warnings else "PASS")
        return merged

    @staticmethod
    def _merge_validation_report(review: dict[str, Any], validation: Mapping[str, Any]) -> dict[str, Any]:
        """Expose deterministic validation findings in the review payload."""
        merged = dict(review)
        checks = list(merged.get("checks", []))
        blocking = list(merged.get("blocking_issues", []))
        warnings = list(merged.get("warnings", []))
        for finding in validation.get("checks", []) if isinstance(validation, Mapping) else []:
            if not isinstance(finding, Mapping):
                continue
            status = str(finding.get("status", "WARN")).upper()
            if status not in {"PASS", "WARN", "BLOCK"}:
                status = "WARN"
            item = {
                "name": f"Validation: {finding.get('code', 'check')}",
                "status": status,
                "evidence": str(finding.get("message", "")),
                "recommendation": str(finding.get("recommendation", "")),
                "category": str(finding.get("category", "validation")),
                "source": "deterministic_validation",
            }
            checks.append(item)
            if status == "BLOCK":
                blocking.append(item)
            elif status == "WARN":
                warnings.append(item)
        merged["checks"] = checks
        merged["blocking_issues"] = blocking
        merged["warnings"] = warnings
        merged["validation"] = validation
        try:
            merged["score"] = min(float(merged.get("score", 100)), float(validation.get("score", 100)))
            if float(merged["score"]).is_integer():
                merged["score"] = int(merged["score"])
        except (TypeError, ValueError):
            pass
        merged["overall"] = "BLOCK" if blocking else ("WARN" if warnings else "PASS")
        return merged

    @staticmethod
    def _slice_demo_equity(equity_path: Path, start: str | None, end: str | None) -> dict[str, Any] | None:
        if not equity_path.exists():
            return None
        rows: list[tuple[str, float, float | None]] = []
        with equity_path.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                if row.get("date") and row.get("mom"):
                    benchmark = float(row["equal"]) if row.get("equal") else None
                    rows.append((row["date"], float(row["mom"]), benchmark))
        rows = [(date, value, benchmark) for date, value, benchmark in rows if (not start or date >= start) and (not end or date <= end)]
        if len(rows) < 2:
            return None
        values = [value for _, value, _ in rows]
        initial, final = values[0], values[-1]
        daily_returns = [values[i] / values[i - 1] - 1 for i in range(1, len(values)) if values[i - 1]]
        mean = sum(daily_returns) / len(daily_returns) if daily_returns else 0.0
        variance = sum((value - mean) ** 2 for value in daily_returns) / max(1, len(daily_returns) - 1)
        volatility = math.sqrt(variance)
        peak = values[0]
        drawdown = 0.0
        for value in values:
            peak = max(peak, value)
            drawdown = min(drawdown, value / peak - 1 if peak else 0.0)
        years = max(len(values) / 252, 1 / 252)
        # Keep the API payload compact while retaining a faithful curve shape.
        # The source has one row per trading day, which is unnecessarily large
        # for an SVG at normal dashboard widths.
        max_points = 260
        stride = max(1, math.ceil(len(rows) / max_points))
        sampled = rows[::stride]
        if sampled[-1][0] != rows[-1][0]:
            sampled.append(rows[-1])
        return {
            "start": rows[0][0],
            "end": rows[-1][0],
            "total": final / initial - 1 if initial else 0.0,
            "cagr": (final / initial) ** (1 / years) - 1 if initial and final > 0 else 0.0,
            "dd": drawdown,
            "sharpe": mean / volatility * math.sqrt(252) if volatility else 0.0,
            "last": final,
            "equity_series": [
                {"date": date, "strategy": round(value, 4), "benchmark": round(benchmark, 4) if benchmark is not None else None}
                for date, value, benchmark in sampled
            ],
        }

    @staticmethod
    def _load_equity_series(run_dir: Path) -> list[dict[str, Any]]:
        """Load a compact equity series emitted by a real backtest agent."""
        candidates = (run_dir / "equity.csv", run_dir / "equity_curve.csv", run_dir / "results" / "equity.csv")
        value_names = ("strategy", "equity", "portfolio_value", "nav", "value", "total_value")
        benchmark_names = ("benchmark", "benchmark_value", "buy_hold", "equal")
        for path in candidates:
            if not path.exists():
                continue
            rows: list[dict[str, Any]] = []
            try:
                with path.open("r", encoding="utf-8", newline="") as handle:
                    reader = csv.DictReader(handle)
                    fields = {str(field).lower(): field for field in (reader.fieldnames or [])}
                    value_key = next((fields[name] for name in value_names if name in fields), None)
                    benchmark_key = next((fields[name] for name in benchmark_names if name in fields), None)
                    date_key = next((fields[name] for name in ("date", "timestamp", "time") if name in fields), None)
                    if not value_key:
                        continue
                    for index, row in enumerate(reader):
                        try:
                            value = float(row.get(value_key, ""))
                        except (TypeError, ValueError):
                            continue
                        benchmark = None
                        if benchmark_key:
                            try:
                                benchmark = float(row.get(benchmark_key, ""))
                            except (TypeError, ValueError):
                                benchmark = None
                        rows.append({"date": row.get(date_key, str(index + 1)) if date_key else str(index + 1), "strategy": value, "benchmark": benchmark})
            except (OSError, UnicodeError):
                continue
            if len(rows) < 2:
                continue
            stride = max(1, math.ceil(len(rows) / 260))
            sampled = rows[::stride]
            if sampled[-1]["date"] != rows[-1]["date"]:
                sampled.append(rows[-1])
            return [{"date": str(row["date"]), "strategy": round(row["strategy"], 4), "benchmark": round(row["benchmark"], 4) if row["benchmark"] is not None else None} for row in sampled]
        return []

    @staticmethod
    def _metrics_from_equity_series(series: list[dict[str, Any]]) -> dict[str, float]:
        values = [float(row["strategy"]) for row in series if row.get("strategy") is not None]
        if len(values) < 2 or values[0] <= 0:
            return {}
        returns = [values[index] / values[index - 1] - 1 for index in range(1, len(values)) if values[index - 1] > 0]
        mean = sum(returns) / len(returns) if returns else 0.0
        variance = sum((item - mean) ** 2 for item in returns) / max(1, len(returns) - 1)
        volatility = math.sqrt(variance)
        peak = values[0]
        drawdown = 0.0
        for value in values:
            peak = max(peak, value)
            drawdown = min(drawdown, value / peak - 1 if peak else 0.0)
        years = max(len(values) / 252, 1 / 252)
        try:
            first_date = datetime.fromisoformat(str(series[0].get("date", ""))[:10])
            last_date = datetime.fromisoformat(str(series[-1].get("date", ""))[:10])
            years = max((last_date - first_date).days / 365.25, 1 / 252)
        except (TypeError, ValueError):
            pass
        return {
            "total_return_pct": round((values[-1] / values[0] - 1) * 100, 2),
            "cagr_pct": round(((values[-1] / values[0]) ** (1 / years) - 1) * 100, 2) if values[-1] > 0 else 0.0,
            "max_drawdown_pct": round(drawdown * 100, 2),
            "sharpe": round(mean / volatility * math.sqrt(252), 2) if volatility else 0.0,
        }

    def _demo_backtest(self, period_start: str | None = None, period_end: str | None = None) -> dict[str, Any]:
        # Keep the demo artifact beside this workbench.  The QuantLab project
        # is a separate directory and its parent is not guaranteed to contain
        # this repository (especially on Windows where users often keep the
        # workbench under a dated project folder).
        metrics_path = self.workbench_root / "work" / "results" / "metrics.json"
        try:
            metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
            # `mom` is the near-ten-year headline run.  The red-low-vol ETF
            # is added only after its listing and warm-up period, which keeps
            # the historical run honest.  `five_mom` remains available as an
            # exact-five-ETF comparison in the saved metrics bundle.
            m = self._slice_demo_equity(self.workbench_root / "work" / "results" / "equity.csv", period_start, period_end) or metrics.get("mom") or metrics.get("five_mom", {})
            return {"status": "DEMO", "run_id": "verified-rotation-60d", "metrics": {"total_return_pct": round(m.get("total", 0) * 100, 2), "cagr_pct": round(m.get("cagr", 0) * 100, 2), "max_drawdown_pct": round(m.get("dd", 0) * 100, 2), "sharpe": round(m.get("sharpe", 0), 2), "end_market_value": round(m.get("last", 0), 2)}, "equity_series": m.get("equity_series", []), "warnings": ["演示模式使用已验证的本地结果，未执行刚生成的策略文件", "512890 红利低波在上市并满足回看期后才加入，前段历史从其余可用 ETF 中选择"], "artifacts": ["outputs/ETF-Rotation.html", "outputs/ETF-Rotation.pdf"], "coverage": {"start": m.get("start"), "end": m.get("end"), "exact_five_start": (metrics.get("five_mom") or {}).get("start")}}
        except Exception:
            return {"status": "DEMO", "metrics": {"total_return_pct": 0, "cagr_pct": 0, "max_drawdown_pct": 0, "sharpe": 0, "end_market_value": 100000}, "warnings": ["没有找到演示回测结果"]}

