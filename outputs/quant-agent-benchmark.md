# 量化开源 Agent 项目对标

检索重点是自然语言研究、多 Agent 协作、策略或因子生成、回测、数据接入、可靠性审查，以及本地可复现能力。

## 结论摘要

市场上已经有多条相邻路线。

- **QuantGPT** 最接近 MCP 驱动的自治量化研究循环。它专注 A 股日频因子研究，具备 15 个 MCP 工具、批量回测、反过拟合和 walk-forward 验证。
- **AgentQuant** 在产品形态上最接近“自然语言直接生成可回测策略”。它采用前端、Agent 服务、MCP 服务和隔离执行环境的拆分，当前高级技术分析和多资产策略仍在 roadmap。
- **Vibe-Trading** 已经把 Web、CLI、API、MCP、项目管理、研究团队、回测、风险分析和纸面交易组合成完整工作台，和你的目标形态非常接近。README 展示的能力面很广，动态内容和自报指标需要安装后逐项验收。
- **Strategy Foundry** 把自然语言策略、确定性 repair/validation、StrategySpec、LEAN 代码、真实回测和评分串成一条可测试流水线，适合借鉴为 Text2Quant 的中间层。
- **LLM_QUANT_FACTORY** 最重视确定性执行、数据时点、风控门禁、审计日志和策略交付。它更像一套 A 股因子研究生产规范，许可证为 PolyForm Noncommercial 1.0。
- **Microsoft RD-Agent(Q)** 把“研究想法提出”和“代码实现及评估”做成循环，依托 Qlib 做因子和模型联合优化。
- **FinRobot** 在多 Agent 编排、确定性计算、provenance 和审计算子方面成熟，当前产品核心偏股票研究和估值。
- **TradingAgents** 的用户体验和研究角色划分接近自然语言研究助手，回测代码生成和事件级回测能力仍需补齐。
- **Qlib、OpenBB、LEAN、FinRL** 分别提供量化数据、MCP 数据入口、事件驱动回测和强化学习环境，适合充当 Text2Quant 的基础设施。

目前还没有一个开源项目同时完成以下闭环，并且对 A 股、ETF、跨市场和任意自然语言策略都做得足够完整：自然语言理解、结构化 StrategySpec、可执行策略代码、可复现回测、未来函数审查、交易规则审查、金融可解释性和可视化工作台。

## 重点项目

| 项目 | 链接与许可 | 自然语言 / 多 Agent | 代码与回测 | 数据与审查 | 成熟度判断 |
| --- | --- | --- | --- | --- | --- |
| **AgentQuant** | [GitHub](https://github.com/nlpquant/AgentQuant) · AGPL-3.0 | LangChain + NVIDIA NAT + Qwen Agent，支持自然语言策略请求和流式进度 | `code_generator`、`code_executor`、策略注册、参数预览和历史回测。Kubernetes/Docker 隔离执行，支持滑点、佣金、市场冲击和多项绩效指标 | Yahoo Finance 数据，FastAPI + MCP 服务，Redis 缓存。README 未披露未来函数、PIT、T+1、停牌和金融可解释性审查。高级 RSI、多资产 pairs 等标记为 roadmap | **与当前工作台功能重叠最大**。产品仍处于早期和 waitlist 阶段，A 股支持、可靠性门禁和本地 Codex 接入需要补充 |
| **Vibe-Trading** | [GitHub](https://github.com/HKUDS/Vibe-Trading) · MIT | Web、CLI、API、MCP。Research Workflow 为 Plan→Ground→Execute→Validate→Revisit，支持 bull–bear 和 quant research team | 自然语言发起回测，生成并执行策略代码。支持项目、纸面交易和策略监控 | README 声称接入 25 个数据来源、Alpha Zoo、IC 和 walk-forward、回撤/VaR/ES/Brinson/风险贡献，并覆盖 A 股涨跌停、加密资金费和期货保证金场景 | **形态最接近完整工作台之一**。README 更新内容较动态，真实数据 PIT、代码审查和全量交易规则需要安装验证 |
| **Strategy Foundry** | [GitHub](https://github.com/SolomonBell/strategy-foundry) · MIT | Strategy from Edge 接受英文交易想法。Research Campaign 自动生成、回测、排名候选策略 | `ResearchCandidate → Repair → Validation → StrategySpec → LEAN Code → Backtest → Scoring → Analysis`。支持 simulated runner 和 Docker 中的真实 LEAN 回测 | 每个 StrategySpec 带 in-sample/out-of-sample 日期字段，提供 benchmark assessment 和风险分析。完整 OOS walk-forward 尚未实现，策略因子类型和 universe 受限 | **工程流水线设计很清楚**。适合借鉴 canonical StrategySpec、repair 和可替换 backtest runner，当前仍是 long-only 日频的受限研究框架 |
| **QuantGPT** | [GitHub](https://github.com/Miasyster/QuantGPT) · MIT | Claude Code 或 Claude Desktop 通过 MCP 驱动自治因子研究。Agent 自己选择探索方向并迭代 | 15 个 MCP 工具，包含 `run_backtest`、批量评估、因子表达式解析、QuantStats 报告 | AkShare、Baostock、Parquet。4 项反过拟合检验和 walk-forward 验证 | **最接近 MCP + Agent + 回测**。A 股日频、因子和截面多空为主，暂未覆盖 ETF 组合策略、T+1、涨跌停、停牌、未来函数全套审查 |
| **LLM_QUANT_FACTORY** | [GitHub](https://github.com/khakhasshi/LLM_QUANT_FACTORY) · PolyForm Noncommercial 1.0 | 研究员、数据官、风控官、组合经理、审计员、交易员等结构化角色 | AutoAlpha 因子研究、AutoCombine 组合发现、QuantCombine 确定性组合优化，向量和事件现金账本回测 | 时点检查、信号时点、统计检验、滚动样本外、DSR/PBO/FDR、参数邻域、成本和容量诊断、风险门禁、不可变制品和审计日志 | **可靠性和治理设计很强**。许可证限制商业使用，主要面向 A 股纯多因子研究 |
| **Microsoft RD-Agent(Q)** | [GitHub](https://github.com/microsoft/RD-Agent) · MIT | R Agent 提出研究方向，D Agent 实现和评估。支持 factor、model、fin_quant 循环 | 生成和修改 Qlib 因子、模型和配置，执行 Qlib 实验和回测 | 依赖 Qlib。提供 trace/UI 和财报因子抽取场景 | **最强的自治研发循环参考**。更偏因子和模型联合优化，尚未形成通用中文策略编译器或专门未来函数审查 Agent。README 的收益提升和因子减少数字属于项目自报论文结果 |
| **FinRobot** | [GitHub](https://github.com/AI4Finance-Foundation/FinRobot) · Apache-2.0 | Lead Agent 加 Data、Analysis、Modeling、Synthesis、Report、Bull、Bear、Judge，共 9 个 Agent | 有 `agent_trade_strategist`、SMA 调参和 Backtrader 工具。V2 使用策略 registry、数据注入、holdout 和回测指标 | 32 个确定性 Python operators、6 个 audit operators、7 个数据提供商、SQLite artifact store。V2 对 A 股/HK 有明确限制，原因是 T+1、涨跌停、印花税和停牌尚未建模 | **多 Agent 产品工程参考价值高**。适合借鉴 provenance、审查和结构化 pipeline，当前核心仍是股票研究估值 |
| **TradingAgents** | [GitHub](https://github.com/TauricResearch/TradingAgents) · Apache-2.0 | 主 Agent 规划研究，包含 Equity Research、Macro Strategy、Quant Research、Risk Analysis 等 specialist agents。支持 Markdown 自定义 agents/skills | README 重点是研究分析、指标计算和交易讨论。未见完整策略代码生成、历史事件回测和未来函数审计 | 多模型供应商和研究数据工具，回答中的数字可追溯来源并可导出报告 | **研究助手体验优秀**。适合借鉴 planner、来源追踪和风险角色，量化执行链路需要自行补齐 |
| **Qlib** | [GitHub](https://github.com/microsoft/qlib) · MIT | 没有通用自然语言入口，也没有多 Agent 编排 | 数据、因子、模型、portfolio、回测、评估和实验管理完整 | point-in-time 数据库、高频数据、配置驱动工作流，并已被 RD-Agent(Q) 使用 | **适合作为研究和回测底座**。可接入当前 Text2Quant 的执行层 |
| **OpenBB ODP** | [GitHub](https://github.com/OpenBB-finance/OpenBB) · Apache-2.0 | 提供 MCP、REST、Python、Excel 和 Workspace 接入口 | 自身不是完整策略回测引擎 | 多源数据 provider 和统一数据访问层，支持将数据提供给 AI agents | **适合作为数据/MCP 适配层**。数据质量、授权和 PIT 语义需要在项目中显式管理 |
| **LEAN** | [GitHub](https://github.com/QuantConnect/Lean) · Apache-2.0 | 没有 LLM Agent | 事件驱动、多资产、Python/C# 的回测和交易引擎 | 交易事件、订单和组合层建模较完整 | **适合作为事件级回测执行器**。需要由 Text2Quant 生成受控策略代码和审计清单 |
| **FinRL / FinRL-X** | [GitHub](https://github.com/AI4Finance-Foundation/FinRL) · MIT | 强化学习 Agent 和环境，文本策略编译不是核心能力 | train-test-trade、交易环境和 RL 算法完整 | 数据 processor、环境约束和基础风险限制 | **适合 RL 实验**。与通用自然语言策略工作台的重合度较低 |
| **vectorbt** | [GitHub](https://github.com/polakowo/vectorbt) · Apache-2.0 + Commons Clause | 没有 Agent | 高速向量化回测和参数扫描 | 依赖外部数据与策略定义 | **适合快速回测内核**。许可条款需要在商业化前核查 |

## 商业产品对照

| 产品 | 公开能力 | 对当前项目的启发 |
| --- | --- | --- |
| [Composer](https://www.composer.trade/) | 用 AI 构建交易算法，回测后可执行，面向无代码用户 | 学习“自然语言输入、参数配置、回测结果、执行入口”的产品路径。闭源，未公开多 Agent、代码导出和未来函数审查细节 |
| [Kavout InvestGPT](https://www.kavout.com/) | InvestGPT team、9 个 AI agents、30+ 市场、股票/ETF/加密资产/外汇、13 个 AI strategies、组合优化和风险提醒 | 学习自然语言研究和组合工具的呈现方式。公开材料未体现可复现代码、完整历史回测或未来函数审计 |

## 与当前 Text2Quant 工作台的差异

当前工作台已经具备以下组合能力。

1. 自然语言策略意图识别，覆盖趋势、动量、均值回归、网格、配对、多因子、风险平价和规则策略。
2. StrategySpec 结构化输出，包含标的、频率、lookback、信号逻辑、组合构建、数据要求、验证计划和可解释性说明。
3. 策略设计、代码、可靠性审查和模拟回测 Agent 的编排。
4. 回测周期选择、真实权益曲线、收益、回撤和 Sharpe 展示。
5. 执行前确认机制，避免把演示数据误当作任意自然语言策略的真实结果。

相对参考项目，当前最值得补齐的能力如下。

- **借鉴 QuantGPT**。增加 MCP 工具注册、研究循环、反过拟合检测、walk-forward 和研究知识库。
- **借鉴 LLM_QUANT_FACTORY**。把 StrategySpec 编译成类型化 AST，增加字段白名单、信号时点规则、不可变 run manifest、风险门禁和审计日志。
- **借鉴 RD-Agent(Q)**。增加“研究假设 → 实现 → 评估 → 失败归因 → 下一轮假设”的循环模式。
- **借鉴 FinRobot**。将 LLM 叙述与确定性计算分离，给每个数字绑定数据来源、版本和计算算子，增加 Bull/Bear/Judge 式交叉审查。
- **借鉴 Qlib / LEAN**。分别作为因子研究底座和事件级回测底座，按策略类型选择执行后端。
- **借鉴 OpenBB**。把数据源做成 provider registry 和 MCP 工具，保存授权、覆盖范围、频率、复权和 PIT 能力。

## 推荐技术路线

### 第一阶段：把通用文本转成可审计规格

定义稳定的 `StrategySpec`，至少包含 universe、frequency、signals、entry、exit、position_sizing、rebalance、costs、slippage、calendar、corporate_actions、risk_limits、validation_plan 和 explainability。

### 第二阶段：把 Agent 产物和执行产物分开

LLM 负责提出假设、补齐缺失条件和解释结果。确定性代码负责数据切片、信号计算、订单撮合、现金账本、指标计算和审计。每次运行生成不可变 manifest、数据快照引用、代码版本、参数和日志。

### 第三阶段：建立可靠性门禁

至少包含未来函数、look-ahead、幸存者偏差、复权和公司行动、T+1、涨跌停、停牌、交易成本、滑点、容量、样本外、滚动验证、参数邻域、DSR/PBO/FDR，以及金融可解释性检查。门禁结果要能阻止回测进入“通过”状态。

### 第四阶段：支持执行后端和策略管理

按策略类型选择向量化、事件驱动、Qlib 或 RL 后端。保存策略版本、实验对比、回测产物、审查记录和自然语言变更历史，提供一键复现。

## 最终判断

有人在做相邻方向，而且已经出现了很强的开源参考实现。QuantGPT 和 LLM_QUANT_FACTORY 在 A 股因子研究的回测和可靠性上走得更深。RD-Agent(Q) 在自主研究循环上走得更深。FinRobot 在多 Agent 产品工程和可追溯确定性计算上走得更深。TradingAgents 在自然语言研究体验上走得更深。Qlib、OpenBB 和 LEAN 分别补足数据、MCP 和回测基础设施。

当前工作台的机会在于把这些能力合并成面向普通研究者的通用 Text2Quant。重点差异是支持任意自然语言策略、ETF 和多资产组合、中文界面、本地 Codex 执行、可靠性门禁和可复现工作台。这个完整交集在公开开源项目中仍然很少见。

