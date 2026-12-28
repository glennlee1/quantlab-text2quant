#!/usr/bin/env python3
"""Static financial reliability review for Text2Quant strategies.

This module only parses Python source and reads a JSON-compatible manifest. It
never imports or executes a strategy and never makes a network request.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


SCHEMA_VERSION = "1.0"
CATEGORIES = (
    "lookahead_bias", "survivorship_bias", "corporate_actions",
    "limit_up_down", "suspension", "settlement_t1", "transaction_costs",
    "financial_explainability", "data_provenance", "validation",
    "artifact_integrity",
)
SEVERITIES = ("critical", "high", "medium", "low", "info")


@dataclass
class Finding:
    rule_id: str
    category: str
    severity: str
    status: str
    title: str
    message: str
    remediation: str = ""
    confidence: float = 0.85
    evidence: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id, "category": self.category,
            "severity": self.severity, "status": self.status,
            "title": self.title, "message": self.message,
            "remediation": self.remediation,
            "confidence": round(max(0.0, min(1.0, self.confidence)), 3),
            "evidence": self.evidence,
        }


class Review:
    def __init__(self, source: str, manifest: Mapping[str, Any], source_path: str) -> None:
        self.source = source
        self.manifest = manifest
        self.source_path = source_path
        self.lines = source.splitlines()
        try:
            self.tree = ast.parse(source, filename=source_path)
            self.parse_error: str | None = None
        except SyntaxError as exc:
            self.tree = ast.Module(body=[], type_ignores=[])
            self.parse_error = f"{exc.msg} at line {exc.lineno}, column {exc.offset}"
        self.findings: list[Finding] = []

    def add(self, rule_id: str, category: str, severity: str, status: str,
            title: str, message: str, remediation: str = "",
            confidence: float = 0.85,
            evidence: Iterable[Mapping[str, Any]] = ()) -> None:
        self.findings.append(Finding(rule_id, category, severity, status, title,
                                     message, remediation, confidence,
                                     [dict(x) for x in evidence]))

    def source_evidence(self, node: ast.AST) -> dict[str, Any]:
        line_no = int(getattr(node, "lineno", 1) or 1)
        snippet = self.lines[line_no - 1].strip() if 0 < line_no <= len(self.lines) else ""
        return {"kind": "source", "path": self.source_path, "line": line_no,
                "snippet": snippet[:500]}

    @staticmethod
    def manifest_evidence(path: str, value: Any = None) -> dict[str, Any]:
        item: dict[str, Any] = {"kind": "manifest", "path": path}
        if value is not None:
            item["value"] = value
        return item


def _get_path(obj: Mapping[str, Any], path: str, default: Any = None) -> Any:
    cur: Any = obj
    for part in path.split("."):
        if not isinstance(cur, Mapping) or part not in cur:
            return default
        cur = cur[part]
    return cur


def _has_path(obj: Mapping[str, Any], path: str) -> bool:
    marker = object()
    return _get_path(obj, path, marker) is not marker


def _text(value: Any) -> str:
    if isinstance(value, str):
        return value.lower()
    return json.dumps(value, ensure_ascii=False).lower()


def _call_name(node: ast.Call) -> str:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return ""


def _call_has_keyword(node: ast.Call, name: str) -> bool:
    return any(k.arg == name for k in node.keywords)


def _constant_keyword(node: ast.Call, name: str) -> Any:
    for keyword in node.keywords:
        if keyword.arg == name:
            try:
                return ast.literal_eval(keyword.value)
            except (ValueError, TypeError):
                return None
    return None


def _calls(tree: ast.AST, names: set[str]) -> list[ast.Call]:
    return [n for n in ast.walk(tree)
            if isinstance(n, ast.Call) and _call_name(n) in names]


def _source_has(review: Review, pattern: str) -> bool:
    return re.search(pattern, review.source, re.IGNORECASE | re.MULTILINE) is not None


def _uses_cn_market(manifest: Mapping[str, Any]) -> bool:
    market = _text(_get_path(manifest, "market",
                             _get_path(manifest, "instrument.market",
                                       _get_path(manifest, "asset_class", ""))))
    return any(token in market for token in ("cn", "china", "a股", "shanghai", "shenzhen", "沪", "深"))


def _review_parse(review: Review) -> None:
    if review.parse_error:
        review.add("SRC001", "data_provenance", "critical", "fail",
                   "Strategy source cannot be parsed", review.parse_error,
                   "Fix syntax before relying on this review. The strategy was never executed.", 1.0)


def _review_lookahead(review: Review) -> None:
    offenders: list[tuple[str, ast.AST, str, str]] = []
    for node in ast.walk(review.tree):
        if isinstance(node, ast.Call):
            name = _call_name(node)
            if name == "roll":
                offenders.append((name, node, "medium", "warn"))
            if name == "fit_transform":
                offenders.append((name, node, "medium", "warn"))
            if name in {"bfill", "backfill"} or (name == "fillna" and _constant_keyword(node, "method") in {"bfill", "backfill"}):
                offenders.append(("backfill", node, "high", "fail"))
            if name in {"pct_change", "diff", "shift"}:
                period = _constant_keyword(node, "periods")
                if period is None and node.args:
                    try:
                        period = ast.literal_eval(node.args[0])
                    except (ValueError, TypeError):
                        pass
                if isinstance(period, (int, float)) and period < 0:
                    offenders.append((f"{name}({period})", node, "high", "fail"))
            if name == "rolling" and _constant_keyword(node, "center") is True:
                offenders.append(("rolling(center=True)", node, "high", "fail"))
    if offenders:
        label, node, severity, status = offenders[0]
        review.add("LKA001", "lookahead_bias", severity, status,
                   "Future-looking transform detected",
                   f"The source contains {label}, which can use observations after the decision timestamp.",
                   "Use a lagged signal and document the information timestamp. Remove backfill/negative shifts; fit scalers on the training window only.",
                   0.92 if severity == "high" else 0.7, [review.source_evidence(node)])
    else:
        review.add("LKA001", "lookahead_bias", "info", "pass",
                   "No obvious future transform found",
                   "No negative shift, backfill, or centered rolling window was found by the AST checks.",
                   "Review same-bar order timing manually when a close is used to fill an order.", 0.65)
    timing = review.manifest.get("timing", {})
    timing = timing if isinstance(timing, Mapping) else {}
    delay = _get_path(review.manifest, "timing.execution_delay_bars",
                      _get_path(review.manifest, "execution_delay_bars"))
    uses_close = bool(_get_path(review.manifest, "timing.signal_uses_close", False))
    fill = _text(_get_path(review.manifest, "timing.fill_price", ""))
    if uses_close and (delay in (0, 0.0, None) or "same" in fill or "close" in fill):
        severity = "high" if delay in (0, 0.0) else "medium"
        review.add("LKA002", "lookahead_bias", severity,
                   "fail" if severity == "high" else "warn",
                   "Signal and fill may use the same close",
                   "The manifest indicates a close-based signal without a documented next-bar execution delay.",
                   "Set an execution delay or use a next-bar/open fill, and record signal_time and execution_time separately.",
                   0.95, [review.manifest_evidence("timing", timing)])
    else:
        review.add("LKA002", "lookahead_bias", "info",
                   "pass" if delay not in (None, 0, 0.0) else "warn",
                   "Signal/fill timing declaration",
                   "A separate execution delay is declared." if delay not in (None, 0, 0.0) else "No explicit non-zero execution delay was found.",
                   "Declare signal_uses_close, execution_delay_bars, fill_price, and timezone.", 0.8,
                   [review.manifest_evidence("timing.execution_delay_bars", delay)])


def _review_survivorship(review: Review) -> None:
    universe_mode = _text(_get_path(review.manifest, "universe.mode",
                                    _get_path(review.manifest, "universe_mode", "")))
    pit = universe_mode in {"point_in_time", "pit", "historical", "as_of"} or bool(_get_path(review.manifest, "universe.point_in_time", False))
    delisted = bool(_get_path(review.manifest, "universe.delisted_included",
                              _get_path(review.manifest, "delisted_included", False)))
    calls = _calls(review.tree, {"get_index_stocks", "index_members"})
    undated = next((n for n in calls if not _call_has_keyword(n, "date") and len(n.args) < 2), None)
    static_pool: ast.AST | None = None
    for node in ast.walk(review.tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and t.id.lower() in {"universe", "symbols", "stock_pool", "securities"} for t in targets):
                value = node.value
                if isinstance(value, (ast.List, ast.Tuple, ast.Set)) and value.elts and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in value.elts):
                    static_pool = node
                    break
    if undated:
        review.add("SUR001", "survivorship_bias", "high", "fail",
                   "Index membership has no as-of date",
                   "An index membership call omits its historical date and may use today's constituents during a historical backtest.",
                   "Pass the decision date to the membership API and store the membership snapshot for each rebalance.",
                   0.9, [review.source_evidence(undated)])
    elif static_pool and not pit:
        review.add("SUR001", "survivorship_bias", "high", "warn",
                   "Static instrument pool may have survivorship bias",
                   "The source contains a literal symbol pool without a point-in-time universe declaration.",
                   "Build the pool from historical constituents and keep delisted/listing events in the data artifact.",
                   0.78, [review.source_evidence(static_pool)])
    elif pit and delisted:
        review.add("SUR001", "survivorship_bias", "info", "pass",
                   "Point-in-time universe declared",
                   "The manifest declares point-in-time membership and includes delisted instruments.",
                   "Keep constituent snapshots and delisting events with the run artifact.", 0.85,
                   [review.manifest_evidence("universe.mode", universe_mode), review.manifest_evidence("universe.delisted_included", delisted)])
    else:
        review.add("SUR002", "survivorship_bias", "high", "warn",
                   "Point-in-time universe evidence is incomplete",
                   "The manifest does not prove historical membership and delisted securities were included.",
                   "Declare universe.mode=point_in_time, store membership_as_of per date, and set delisted_included=true where applicable.",
                   0.88, [review.manifest_evidence("universe.mode", universe_mode), review.manifest_evidence("universe.delisted_included", delisted)])


def _review_corporate_actions(review: Review) -> None:
    adjustment = _text(_get_path(review.manifest, "corporate_actions.price_adjustment",
                                 _get_path(review.manifest, "price_adjustment", "")))
    dividends = _get_path(review.manifest, "corporate_actions.dividends",
                          _get_path(review.manifest, "dividends_enabled"))
    splits = _get_path(review.manifest, "corporate_actions.splits",
                       _get_path(review.manifest, "splits_enabled"))
    forward = adjustment in {"forward", "qfq", "pre", "front", "前复权"} or _source_has(review, r"\bqfq\b|\bforward_adjust")
    explicitly_raw = _source_has(review, r"\badjust\s*=\s*['\"]['\"]")
    if forward:
        review.add("CORP001", "corporate_actions", "high", "warn",
                   "Forward-adjusted prices need a point-in-time check",
                   "Forward adjustment can revise historical prices when later dividends or splits occur.",
                   "Prefer raw prices with explicit cash/quantity events, or prove the factor is point-in-time.", 0.9,
                   [review.manifest_evidence("corporate_actions.price_adjustment", adjustment)])
    if dividends is not True or splits is not True or not adjustment:
        message = "The manifest does not explicitly cover both dividends and splits with a price/position convention."
        if explicitly_raw:
            message += " The source also requests an unadjusted price field, so cash/quantity corporate-action handling matters."
        review.add("CORP002", "corporate_actions", "high", "warn",
                   "Corporate-action policy is incomplete",
                   message,
                   "Declare dividends, splits, adjustment mode, and whether cash/quantity changes are applied on ex-date.", 0.9,
                   [review.manifest_evidence("corporate_actions", _get_path(review.manifest, "corporate_actions", None))])
    else:
        review.add("CORP002", "corporate_actions", "info", "pass",
                   "Corporate-action policy declared",
                   f"Price adjustment={adjustment}; dividends and splits are enabled.",
                   "Keep the action ledger and factor version with the run artifact.", 0.82,
                   [review.manifest_evidence("corporate_actions.price_adjustment", adjustment)])


def _manifest_bool(review: Review, paths: Sequence[str]) -> tuple[Any, str]:
    for path in paths:
        if _has_path(review.manifest, path):
            return _get_path(review.manifest, path), path
    return None, paths[0]


def _review_market_rules(review: Review) -> None:
    limit, limit_path = _manifest_bool(review, ["market_rules.limit_up_down", "limit_up_down", "market.limit_price_policy"])
    if limit in (False, "ignore", "none", "off"):
        review.add("MKT001", "limit_up_down", "high", "fail", "Price limits are disabled",
                   "The manifest disables A-share limit-up/limit-down handling.",
                   "Use exchange-specific limit prices and reject fills with no executable counterparty.", 0.96,
                   [review.manifest_evidence(limit_path, limit)])
    elif limit is None:
        review.add("MKT001", "limit_up_down", "high", "warn", "Limit-up/limit-down policy missing",
                   "No explicit price-limit and no-counterparty fill policy was provided.",
                   "Declare limit_up_down, limit_price_source, and no_counterparty_fill=reject.", 0.9,
                   [review.manifest_evidence(limit_path)])
    else:
        review.add("MKT001", "limit_up_down", "info", "pass", "Price-limit policy declared",
                   "The manifest declares limit handling.", "Keep the exchange rule version with the run artifact.", 0.82,
                   [review.manifest_evidence(limit_path, limit)])
    suspension, suspension_path = _manifest_bool(review, ["market_rules.suspension", "suspension", "suspension_policy"])
    if suspension is None or (_text(suspension) in {"skip", "ignore", "fill", "carry_forward_price_only"} and "no_trade" not in _text(suspension)):
        review.add("MKT002", "suspension", "high", "warn", "Suspension behavior is missing or unsafe",
                   "The strategy does not state whether suspended instruments can be ordered, valued, or carried.",
                   "Declare suspended bars, no-trade behavior, valuation, and resumption handling. Never fill an order on a suspended instrument.", 0.9,
                   [review.manifest_evidence(suspension_path, suspension)])
    else:
        review.add("MKT002", "suspension", "info", "pass", "Suspension policy declared",
                   "The manifest contains an explicit suspension policy.", "Retain the policy version and affected-bar counts.", 0.82,
                   [review.manifest_evidence(suspension_path, suspension)])
    t1, t1_path = _manifest_bool(review, ["market_rules.t_plus_one", "settlement.t_plus_one", "t_plus_one"])
    sell_delay, delay_path = _manifest_bool(review, ["market_rules.sellable_after_days", "settlement.sellable_after_days", "sellable_after_days"])
    if _uses_cn_market(review.manifest) and (t1 is False or sell_delay == 0):
        review.add("MKT003", "settlement_t1", "high", "fail", "T+1 is disabled for a China equity run",
                   "The manifest permits same-day selling for a CN stock/ETF run.",
                   "Set T+1 or per-instrument sellable_after_days=1, except for documented T+0 instruments.", 0.96,
                   [review.manifest_evidence(t1_path, t1), review.manifest_evidence(delay_path, sell_delay)])
    elif _uses_cn_market(review.manifest) and t1 is None and sell_delay is None:
        review.add("MKT003", "settlement_t1", "high", "warn", "T+1 policy missing",
                   "A China market run has no explicit sellable-after rule.",
                   "Declare t_plus_one=true or sellable_after_days by instrument class.", 0.94,
                   [review.manifest_evidence(t1_path), review.manifest_evidence(delay_path)])
    else:
        review.add("MKT003", "settlement_t1", "info", "pass", "Settlement policy declared or not applicable",
                   "The manifest either declares the settlement rule or does not indicate a CN equity market.",
                   "Verify ETF/stock/derivative exceptions separately.", 0.75,
                   [review.manifest_evidence(t1_path, t1), review.manifest_evidence(delay_path, sell_delay)])


def _review_costs(review: Review) -> None:
    costs = _get_path(review.manifest, "transaction_costs", _get_path(review.manifest, "fees", None))
    # Commission and slippage are universal.  Stamp tax, transfer fee and a
    # minimum commission are exchange-specific and become hard requirements for
    # an explicitly identified China equity/ETF run.
    required = ("commission_rate", "stamp_tax_rate", "transfer_fee_rate", "min_commission") if _uses_cn_market(review.manifest) else ("commission_rate",)
    missing = [k for k in required if not isinstance(costs, Mapping) or k not in costs]
    rates = [costs.get(k) for k in ("commission_rate", "stamp_tax_rate", "transfer_fee_rate")] if isinstance(costs, Mapping) else []
    all_zero = bool(rates) and all(_text(v) in {"0", "0.0", "false", "none", "zero"} for v in rates)
    enabled = _get_path(review.manifest, "transaction_costs.enabled", _get_path(review.manifest, "fees_enabled", None))
    slippage = _get_path(review.manifest, "transaction_costs.slippage", _get_path(review.manifest, "slippage", None))
    if costs is None or enabled is False or all_zero or missing or slippage is None:
        review.add("COST001", "transaction_costs", "high", "fail", "Transaction-cost model is absent or zero",
                   "The manifest does not demonstrate complete commission, tax, transfer fee, minimum commission, and slippage settings.",
                   "Declare buy/sell commission, sell stamp tax, transfer fee, minimum commission, lot size, and slippage with effective dates.", 0.94,
                   [review.manifest_evidence("transaction_costs", costs), review.manifest_evidence("transaction_costs.missing", missing), review.manifest_evidence("slippage", slippage)])
    else:
        review.add("COST001", "transaction_costs", "info", "pass", "Transaction-cost model declared",
                   "A non-empty transaction-cost configuration is present.", "Verify effective dates and compare a zero-cost sensitivity run.", 0.82,
                   [review.manifest_evidence("transaction_costs", costs), review.manifest_evidence("slippage", slippage)])
    lot = _get_path(review.manifest, "transaction_costs.lot_size", _get_path(review.manifest, "lot_size"))
    if _uses_cn_market(review.manifest) and lot in (None, 0, 1):
        review.add("COST002", "transaction_costs", "high", "warn", "China-market lot size is missing or one share",
                   "A CN stock/ETF run has no 100-share lot declaration.", "Declare lot_size per instrument and model odd-lot sale restrictions.", 0.92,
                   [review.manifest_evidence("transaction_costs.lot_size", lot)])


def _review_explainability(review: Review) -> None:
    explain = _get_path(review.manifest, "explainability", {})
    has_signal = isinstance(explain, Mapping) and bool(explain.get("signals_recorded"))
    has_reason = isinstance(explain, Mapping) and bool(explain.get("rationale"))
    has_model = isinstance(explain, Mapping) and bool(explain.get("model_version"))
    opaque = _source_has(review, r"\b(predict|predict_proba|lightgbm|xgboost|catboost|torch|tensorflow|model)\b")
    if has_signal and has_reason and (not opaque or has_model):
        review.add("EXP001", "financial_explainability", "info", "pass", "Signal explanation metadata declared",
                   "The manifest records signals and rationale, with model versioning where the source appears model-based.",
                   "Persist feature snapshots and the exact model artifact hash for each decision.", 0.78,
                   [review.manifest_evidence("explainability", explain)])
    else:
        review.add("EXP001", "financial_explainability", "medium", "warn", "Financial explanation metadata is incomplete",
                   "The run does not clearly record signal rationale, feature snapshot, model version, or decision tags.",
                   "Record why each order was generated, feature/data timestamp, model version, and a human-readable strategy description.", 0.86,
                   [review.manifest_evidence("explainability", explain), {"kind": "source", "pattern_detected": opaque}])
    if not review.source.strip() or not re.search(r"#|'''|\"\"\"", review.source):
        review.add("EXP002", "financial_explainability", "low", "warn", "Strategy has little source documentation",
                   "No comments or module/function docstring were detected.",
                   "Document the investment hypothesis, signal definition, rebalance rule, risk limits, and known failure modes.", 0.78)


def _review_provenance(review: Review) -> None:
    required = ("data_source", "data_version", "timezone", "frequency", "start", "end")
    missing = [key for key in required if not _has_path(review.manifest, key) and not _has_path(review.manifest, f"data.{key}") and not _has_path(review.manifest, f"run.{key}")]
    if missing:
        review.add("DAT001", "data_provenance", "medium", "warn", "Backtest provenance is incomplete",
                   f"Missing manifest fields: {', '.join(missing)}.",
                   "Record provider, dataset/version or hash, timezone, frequency, and exact inclusive date range.", 0.95,
                   [review.manifest_evidence("missing", missing)])
    else:
        review.add("DAT001", "data_provenance", "info", "pass", "Backtest provenance declared",
                   "Provider, version, timezone, frequency, and date range are present.",
                   "Also retain the raw request and data-quality report.", 0.82)


def _review_validation(review: Review) -> None:
    """Check that the run declares a validation design before metrics are trusted.

    A strategy can have a valid source file and still be overfit to one date
    range.  This rule keeps the validation contract visible in the manifest and
    leaves the actual out-of-sample execution to the backtest engine.
    """
    validation = _get_path(review.manifest, "validation", {})
    validation = validation if isinstance(validation, Mapping) else {}
    plan = _text(validation.get("plan", _get_path(review.manifest, "validation_plan", "")))
    method = _text(validation.get("method", ""))
    oos_start = validation.get("out_of_sample_start", _get_path(review.manifest, "backtest_period.out_of_sample_start"))
    oos_end = validation.get("out_of_sample_end", _get_path(review.manifest, "backtest_period.out_of_sample_end"))
    benchmark = validation.get("benchmark", _get_path(review.manifest, "benchmark"))
    walk_forward = any(token in f"{plan} {method}" for token in ("walk", "rolling", "样本外", "out_of_sample", "holdout"))
    if not validation and not plan:
        review.add(
            "VAL001", "validation", "high", "warn",
            "Validation plan is missing",
            "The manifest does not describe a frozen out-of-sample or rolling validation design.",
            "Declare validation.method, out_of_sample_start, out_of_sample_end, benchmark, and a leakage-safe train/test rule.",
            0.92, [review.manifest_evidence("validation")],
        )
    elif not walk_forward or not oos_start or not oos_end:
        review.add(
            "VAL001", "validation", "high", "warn",
            "Out-of-sample validation is incomplete",
            "A validation description exists, but a recognizable holdout/rolling method and both out-of-sample dates are not present.",
            "Add a frozen out-of-sample interval or rolling walk-forward windows and record the exact dates in the run manifest.",
            0.9, [review.manifest_evidence("validation", validation)],
        )
    else:
        review.add(
            "VAL001", "validation", "info", "pass",
            "Out-of-sample validation declared",
            f"Validation method={method or 'declared in plan'}; out-of-sample interval={oos_start} to {oos_end}.",
            "Run the out-of-sample interval separately and retain its metrics with the artifact.",
            0.84, [review.manifest_evidence("validation", validation)],
        )
    if benchmark in (None, "", [], {}):
        review.add(
            "VAL002", "validation", "medium", "warn",
            "Benchmark is not declared",
            "The run has no benchmark for excess return and drawdown comparison.",
            "Declare a benchmark symbol or an explicit cash/risk-free benchmark policy.",
            0.84, [review.manifest_evidence("validation.benchmark", benchmark)],
        )
    else:
        review.add(
            "VAL002", "validation", "info", "pass",
            "Benchmark declared",
            f"Benchmark={benchmark}.",
            "Keep the benchmark data snapshot and calendar aligned with the strategy run.",
            0.8, [review.manifest_evidence("validation.benchmark", benchmark)],
        )


def _review_artifact_integrity(review: Review) -> None:
    """Verify hashes and immutable-run declarations when supplied."""
    declared = _get_path(review.manifest, "artifacts", {})
    declared = declared if isinstance(declared, Mapping) else {}
    strategy_hash = declared.get("strategy_sha256", review.manifest.get("strategy_sha256"))
    actual_hash = hashlib.sha256(review.source.encode("utf-8")).hexdigest()
    if strategy_hash:
        if str(strategy_hash).lower() == actual_hash:
            review.add(
                "ART001", "artifact_integrity", "info", "pass",
                "Strategy source hash matches manifest",
                "The strategy SHA-256 in the manifest matches the reviewed source.",
                "Keep the hash in the immutable run manifest and review artifact.",
                0.99, [review.manifest_evidence("artifacts.strategy_sha256", strategy_hash)],
            )
        else:
            review.add(
                "ART001", "artifact_integrity", "critical", "fail",
                "Strategy source hash does not match manifest",
                "The reviewed strategy source differs from the source identified by the manifest.",
                "Regenerate the run manifest from the exact strategy file and rerun the review.",
                1.0, [review.manifest_evidence("artifacts.strategy_sha256", strategy_hash), {"kind": "source", "sha256": actual_hash}],
            )
    else:
        review.add(
            "ART001", "artifact_integrity", "medium", "warn",
            "Strategy source hash is missing",
            "The manifest does not identify the exact strategy source by SHA-256.",
            "Store strategy_sha256, spec_sha256, data_snapshot_id, and code_revision with every run.",
            0.95, [review.manifest_evidence("artifacts.strategy_sha256")],
        )
    immutable = declared.get("immutable", _get_path(review.manifest, "run.immutable"))
    if immutable is True:
        review.add(
            "ART002", "artifact_integrity", "info", "pass",
            "Run artifact immutability declared",
            "The manifest marks the run artifact immutable.",
            "Enforce write-once behavior and retain a manifest hash in the storage layer.",
            0.78, [review.manifest_evidence("artifacts.immutable", immutable)],
        )
    else:
        review.add(
            "ART002", "artifact_integrity", "medium", "warn",
            "Run artifact immutability is not declared",
            "The manifest does not state whether the strategy, data references, and metrics are immutable after execution.",
            "Mark completed artifacts immutable and keep a content hash for strategy, specification, data snapshot, and results.",
            0.86, [review.manifest_evidence("artifacts.immutable", immutable)],
        )


def _summary(findings: Sequence[Finding]) -> dict[str, Any]:
    counts = {severity: 0 for severity in SEVERITIES}
    statuses = {status: 0 for status in ("pass", "warn", "fail", "not_checked")}
    by_category: dict[str, dict[str, int]] = {c: {"pass": 0, "warn": 0, "fail": 0, "not_checked": 0} for c in CATEGORIES}
    for finding in findings:
        counts[finding.severity] = counts.get(finding.severity, 0) + 1
        statuses[finding.status] = statuses.get(finding.status, 0) + 1
        by_category.setdefault(finding.category, {"pass": 0, "warn": 0, "fail": 0, "not_checked": 0})[finding.status] += 1
    overall = "fail" if statuses["fail"] else ("warn" if statuses["warn"] else "pass")
    return {"overall_status": overall, "severity_counts": counts, "status_counts": statuses, "by_category": by_category}


def review_strategy(source: str, manifest: Mapping[str, Any], source_path: str = "<strategy>") -> dict[str, Any]:
    """Return the unified review JSON object without executing ``source``."""
    if not isinstance(manifest, Mapping):
        raise TypeError("manifest must be a mapping")
    review = Review(source, manifest, source_path)
    _review_parse(review)
    _review_lookahead(review)
    _review_survivorship(review)
    _review_corporate_actions(review)
    _review_market_rules(review)
    _review_costs(review)
    _review_explainability(review)
    _review_provenance(review)
    _review_validation(review)
    _review_artifact_integrity(review)
    return {
        "schema_version": SCHEMA_VERSION,
        "review_id": str(uuid.uuid4()),
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "engine": {"name": "text2quant-financial-reliability-review", "version": "0.1.0", "execution": "static_only"},
        "input": {"strategy_path": source_path, "strategy_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
                  "manifest_schema_version": manifest.get("schema_version"),
                  "market": _get_path(manifest, "market", _get_path(manifest, "instrument.market"))},
        "summary": _summary(review.findings),
        "findings": [f.as_dict() for f in review.findings],
        "assumptions": [
            "Static checks cannot prove that a runtime data provider is point-in-time.",
            "Missing declarations are warnings and require human or data-level verification.",
            "The reviewer never imports, executes, or makes network requests from the strategy.",
        ],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Static Text2Quant financial reliability review")
    parser.add_argument("--strategy", required=True, help="Path to Python strategy source")
    parser.add_argument("--manifest", required=True, help="Path to JSON backtest manifest")
    parser.add_argument("--output", help="Optional output JSON path. Defaults to stdout.")
    args = parser.parse_args(argv)
    strategy_path = Path(args.strategy)
    with strategy_path.open("r", encoding="utf-8") as handle:
        source = handle.read()
    with Path(args.manifest).open("r", encoding="utf-8") as handle:
        manifest = json.load(handle)
    if not isinstance(manifest, Mapping):
        raise SystemExit("manifest JSON root must be an object")
    result = review_strategy(source, manifest, str(strategy_path))
    encoded = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        Path(args.output).write_text(encoded, encoding="utf-8")
    else:
        sys.stdout.write(encoded)
    return 0 if result["summary"]["overall_status"] != "fail" else 2


if __name__ == "__main__":
    raise SystemExit(main())
