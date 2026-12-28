import hashlib

from quant_workbench.reliability_review import review_strategy


def test_manifest_hash_and_validation_pass():
    source = '''"""Fixture strategy with a documented research hypothesis."""\n\nfrom math import sqrt\n\nclass Strategy:\n    pass\n'''
    manifest = {
        "schema_version": "backtest-manifest-1",
        "data_source": "fixture",
        "data_version": "fixture-v1",
        "timezone": "Asia/Shanghai",
        "frequency": "1d",
        "market": "US Equity",
        "start": "2020-01-01",
        "end": "2024-12-31",
        "backtest_period": {"start": "2020-01-01", "end": "2024-12-31"},
        "market_rules": {"limit_up_down": "exchange_calendar", "suspension": "no_trade_hold", "t_plus_one": True},
        "universe": {"mode": "point_in_time", "point_in_time": True, "delisted_included": True},
        "corporate_actions": {"price_adjustment": "raw_with_events", "dividends": True, "splits": True},
        "timing": {"signal_uses_close": True, "execution_delay_bars": 1, "fill_price": "next_open"},
        "transaction_costs": {
            "enabled": True,
            "commission_rate": 0.001,
            "stamp_tax_rate": 0.0005,
            "transfer_fee_rate": 0.00001,
            "min_commission": 5,
            "lot_size": 1,
            "slippage": 0.001,
        },
        "explainability": {"signals_recorded": True, "rationale": True, "model_version": "fixture"},
        "validation": {
            "plan": "walk-forward out-of-sample",
            "method": "walk-forward",
            "out_of_sample_start": "2024-01-01",
            "out_of_sample_end": "2024-12-31",
            "benchmark": "000300.SH",
        },
        "artifacts": {
            "strategy_sha256": hashlib.sha256(source.encode()).hexdigest(),
            "spec_sha256": "fixture",
            "data_snapshot_id": "fixture",
            "immutable": True,
        },
    }
    result = review_strategy(source, manifest)
    assert result["summary"]["status_counts"]["fail"] == 0
    assert result["summary"]["status_counts"]["warn"] == 0
