from quant_workbench.validation import build_validation_report, build_walk_forward_windows


def base_spec() -> dict:
    return {
        "strategy_type": "趋势/均线",
        "backtest_period": {"start": "2020-01-01", "end": "2024-12-31"},
        "validation_plan": "walk-forward holdout",
        "benchmark": "000300.SH",
        "execution": {
            "fees": {"commission_rate": 0.0002, "stamp_tax_rate": 0.0005, "min_commission": 5},
            "slippage": 0.0005,
        },
        "portfolio_construction": "equal weight with turnover and liquidity limits",
        "risk_controls": ["capacity and volume participation limit"],
        "data_requirements": ["point-in-time historical constituents and OHLCV"],
        "derived_parameters": {"parameter_grid": {"lookback": [20, 40, 60]}},
    }


def test_walk_forward_windows_are_deterministic():
    windows = build_walk_forward_windows("2020-01-01", "2024-12-31", folds=3)
    assert len(windows) == 3
    assert windows[0]["train_start"] == "2020-01-01"
    assert windows[-1]["test_end"] <= "2024-12-31"


def test_validation_report_passes_declared_contracts():
    report = build_validation_report(base_spec())
    assert report["schema_version"] == "validation-report-1.0"
    assert report["overall"] == "PASS"
    assert report["summary"]["warn"] == 0
    assert report["walk_forward_windows"]


def test_missing_validation_evidence_is_visible():
    spec = base_spec()
    spec["validation_plan"] = "single backtest"
    spec["benchmark"] = None
    spec["data_requirements"] = ["daily prices"]
    spec["portfolio_construction"] = "equal weight"
    spec["risk_controls"] = []
    report = build_validation_report(spec)
    assert report["overall"] == "WARN"
    codes = {item["code"] for item in report["checks"] if item["status"] == "WARN"}
    assert {"VAL-WF-001", "VAL-BM-001", "VAL-CAP-001", "VAL-PIT-001"}.issubset(codes)
