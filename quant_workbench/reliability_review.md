# Text2Quant 金融可靠性审查 Agent

`reliability_review.py` 是一个纯 Python 静态检查器。它只解析策略源码和 JSON manifest，不 import、不执行策略，也不联网。适合在 Text2Quant 生成策略后、运行回测前作为一道审查门。

## 使用

```powershell
python work/agents_review/reliability_review.py `
  --strategy work/strategy.py `
  --manifest work/backtest_manifest.json `
  --output work/reliability_review.json
```

退出码为 `0` 表示没有失败项，`2` 表示至少一个 `fail`。JSON 结构见 `reliability_review.schema.json`。

在 Python 中也可以直接调用：

```python
from reliability_review import review_strategy

result = review_strategy(strategy_source, manifest, source_path="strategy.py")
```

最小 manifest 示例：

```json
{
  "schema_version": "backtest-manifest-1",
  "market": "CN",
  "data_source": "vendor-name",
  "data_version": "dataset-hash-or-release",
  "timezone": "Asia/Shanghai",
  "frequency": "1d",
  "start": "2019-01-01",
  "end": "2024-12-31",
  "universe": {"mode": "point_in_time", "delisted_included": true},
  "timing": {"signal_uses_close": true, "execution_delay_bars": 1, "fill_price": "next_open"},
  "corporate_actions": {"price_adjustment": "raw_with_events", "dividends": true, "splits": true},
  "market_rules": {"limit_up_down": "exchange_calendar", "suspension": "no_trade_hold", "t_plus_one": true, "sellable_after_days": 1},
  "transaction_costs": {"enabled": true, "commission_rate": 0.0003, "stamp_tax_rate": 0.0005, "transfer_fee_rate": 0.00001, "min_commission": 5, "lot_size": 100, "slippage": {"type": "percent", "value": 0.0002}},
  "explainability": {"signals_recorded": true, "rationale": true, "model_version": "none"}
}
```

## 检查范围

- 未来函数：负 `shift`/`diff`/`pct_change`、`bfill`、居中滚动、同收盘信号与成交时点。
- 幸存者偏差：指数成分是否按历史日期取数、是否包含退市标的。
- 复权和公司行动：前复权警示，分红/拆分和价格/现金/份额处理是否声明。
- 市场规则：涨跌停无对手盘、停牌禁止成交、A 股 T+1 和最小交易单位。
- 成本：佣金、印花税、过户费、最低佣金、滑点、有效日期和敏感性复核。
- 金融可解释性：信号理由、特征时间戳、模型版本、订单标签和策略文档。
- 数据溯源：数据源、版本/哈希、时区、频率、起止日期。
- 验证设计：样本外或滚动区间、benchmark、验证方法和日期。
- 产物完整性：策略 SHA-256、不可变运行声明和结果复现所需的引用。

静态规则不能证明供应商数据一定是 point-in-time。`warn` 需要人工或数据级验证，不能当作收益或合规结论。
