# StrategySpec

`StrategySpec` 是自然语言和确定性回测之间的稳定中间格式。Agent 可以提出和补充字段，回测器只读取经过校验的规格。

运行时会先把原始 Agent JSON 规范化为 `StrategySpec`，同时保存一个 `ResearchCandidate`。前者描述可执行规则，后者保留研究假设、信号和约束，方便回溯“为什么产生这个策略”。规格会生成稳定的 `strategy_spec_fingerprint`，并写入 `run_manifest.json`。

## 核心字段

| 字段 | 含义 |
| --- | --- |
| `strategy_name` | 可读的策略名称 |
| `strategy_type` / `strategy_family` | 趋势、动量、均值回归、网格、配对、多因子或规则策略 |
| `universe` | 标的代码、名称、市场和点时口径 |
| `data_frequency` | 日线、周线、月线或分钟级 |
| `lookback` / `signal_features` | 指标、窗口和计算方式 |
| `signal_logic` | 入场、出场、排序和过滤规则 |
| `portfolio_construction` | 选股、权重、现金和杠杆约束 |
| `rebalance` | 调仓日和频率 |
| `execution` | 信号时间、成交时间、最小交易单位、T+1、费用和滑点 |
| `risk_controls` | 组合和单标的风险约束 |
| `data_requirements` | 行情、复权、公司行动和交易日历 |
| `validation_plan` | 样本内、样本外、基准和压力测试 |
| `explainability_notes` | 入选原因、信号值和成交原因 |

## 不变量

- 规格必须明确标的池，或者把缺失标的放入 `open_questions`
- 信号只能使用当前和历史可获得的数据
- 信号时间和成交时间必须分开
- 成本、滑点和交易规则必须显式记录
- 回测前必须保存不可变的运行清单
- 规格通过确定性校验后才允许进入本地执行，未解析的 `NAME:` 或 `UNSPECIFIED` 标的会阻断执行
- 缺少证据的可靠性检查只能标记 `WARN` 或 `NOT_CHECKED`
