from __future__ import annotations

import unittest

from quant_workbench.strategy_spec import StrategySpec, validate_strategy_spec


def valid_spec() -> dict:
    return {
        "strategy_name": "AAPL 均线",
        "strategy_type": "趋势/均线",
        "objective": "测试",
        "normalized_strategy": "20 日均线策略",
        "market": "US Equity",
        "universe": [{"symbol": "AAPL", "name": "Apple"}],
        "data_frequency": "1d",
        "lookback": 20,
        "signal_logic": "短均线上穿长均线买入",
        "portfolio_construction": "单标的等权",
        "rebalance": "每日",
        "execution": {
            "signal_time": "close",
            "fill_time": "next_open",
            "lot_size": 1,
            "slippage": 0.0005,
            "fees": {"commission_rate": 0.0003},
        },
        "risk_controls": ["最大仓位 100%"],
        "benchmark": "AAPL",
        "data_requirements": ["OHLCV"],
        "validation_plan": "保留样本外区间",
        "explainability_notes": "记录信号",
        "backtest_period": {"start": "2020-01-01", "end": "2024-01-01"},
    }


class StrategySpecTests(unittest.TestCase):
    def test_valid_spec_has_stable_fingerprint(self) -> None:
        one = StrategySpec.from_dict(valid_spec())
        two = StrategySpec.from_dict(valid_spec())
        self.assertEqual(one.fingerprint(), two.fingerprint())
        self.assertEqual(validate_strategy_spec(one)["overall"], "PASS")

    def test_unresolved_universe_blocks_execution(self) -> None:
        payload = valid_spec()
        payload["universe"] = [{"symbol": "NAME:沪深300", "name": "沪深300"}]
        result = validate_strategy_spec(payload)
        self.assertEqual(result["overall"], "BLOCK")
        self.assertTrue(any(item["code"] == "SPEC_UNIVERSE_UNRESOLVED" for item in result["errors"]))

    def test_same_bar_close_fill_is_blocked(self) -> None:
        payload = valid_spec()
        payload["execution"]["fill_time"] = "close"
        result = validate_strategy_spec(payload)
        self.assertTrue(any(item["code"] == "SPEC_SAME_BAR_FILL" for item in result["errors"]))


if __name__ == "__main__":
    unittest.main()

