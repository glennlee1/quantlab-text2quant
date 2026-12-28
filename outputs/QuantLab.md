# QuantLab 使用说明

AKTools 负责查找接口和保存行情，AKQuant 负责检查策略、运行回测和查询结果。两个 MCP 已写入当前用户的 Codex 配置。新会话中可直接使用，若工具列表尚未刷新，退出并重新打开 Codex。

## 在 Codex 中开始

复制以下任一段作为任务即可。

> 在本机 QuantLab 里，用 AKTools 查询沪深 300 ETF（sh510300）的近三年前复权日线，用 AKQuant 跑 5 日和 20 日均线策略。按下一个交易日开盘价成交，列出累计收益、最大回撤、交易次数和同期持有 ETF 的涨跌幅。不要连接券商。

> 使用 QuantLab 已缓存的 510300.SH 日线，以相同的成本和成交假设，比较 5/20 与 10/60 两组均线，给出逐年表现和回撤。不要用最后两年的数据选择参数。

## 本机位置

工作目录位于 `C:\Users\TU\Documents\Codex\QuantLab`。两个服务都由 Codex 按需启动，使用这个目录下的独立 Python 3.12 环境，保留此目录即可。

| 相对路径 | 用途 |
| --- | --- |
| `.venv\Scripts\python.exe` | 运行 Python 脚本，包含 Pandas、NumPy、DuckDB、PyArrow、Plotly 和 Tushare |
| `strategies\etf_ma.py` | 本次验证用的单 ETF 均线示例 |
| `data\market.duckdb` | 表 daily_qfq、demo_equity、demo_orders |
| `data\daily_qfq_2020_2025.parquet` | 510300.SH 和 000001.SZ 的前复权日线，各 1,455 条 |
| `reports\ETF-510300.html` | 离线图表和 103 笔模拟成交明细 |
| `requirements.lock.txt` | 环境版本清单 |

缓存是取数时的快照，没有启用定时更新。后续发生分红时，最新前复权序列可能与快照不同。需要复现这次结果时，使用原始缓存。

## 复现 510300 示例

1. 用 AKQuant 的 `list_datasets` 查找 `22fb0ff95955`，回测记录为 `20261224-142346-53a5ae`。若数据集已清理，可用 `prepare_data` 重新读取工作目录下的 `data\stock_zh_a_hist_tx-33aa9efe20.csv`，指定 `symbol="510300.SH"` 和 `source="file"`。
2. 用 `check_strategy` 检查 `strategies/etf_ma.py`，将以下参数交给 AKQuant 0.4.33 的 `run_backtest`。如重新导入后数据集编号改变，请使用新编号。

```json
{
  "path": "strategies/etf_ma.py",
  "dataset_id": "22fb0ff95955",
  "config": {
    "initial_cash": 100000,
    "commission_rate": 0.0002,
    "min_commission": 5,
    "stamp_tax_rate": 0,
    "transfer_fee_rate": 0,
    "slippage": {"type": "percent", "value": 0.0002},
    "lot_size": 100,
    "t_plus_one": true,
    "timezone": "Asia/Shanghai"
  }
}
```

3. 用 `get_run_details` 分页查看 `equity`、`orders`、`trades`。示例按收盘信号和下一交易日开盘价模拟成交，以前复权价格近似计算，未另计分红。费率仅用于测试，A 股股票及其他类型 ETF 需单独核定税费和交易规则。

## 更新行情和安全

- 两个 MCP 共用工作目录下的 `data`。AKTools 的 `save_data` 会将接口结果保存为 CSV，适合多年行情。本次使用腾讯行情接口 `stock_zh_a_hist_tx`，参数为 `symbol="sh510300"`、`start_date="20200101"`、`end_date="20251231"`、`adjust="qfq"`。
- AKQuant 在本机执行 Python 文件，没有独立安全沙箱。仅运行已检查过的策略。此环境未接入券商，也不会自动交易。
- 已安装 Tushare Python 客户端。远程 MCP 需要个人账号凭据，暂未启用。需要时在 [Tushare 官方说明](https://tushare.pro/document/1?doc_id=553) 中查看本地配置方法。请勿将 Token 发到对话或写进共享文件。

[AKTools 说明](https://aktools.akfamily.xyz/guide/mcp/) · [AKQuant 说明](https://akquant.akfamily.xyz/guide/mcp/)
