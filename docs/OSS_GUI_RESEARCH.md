# 开源量化 GUI 与研究工作台借鉴

> 调研时间 2026-12-28。链接指向上游仓库或文档。项目的许可证和活跃度可能变化，发布前应再次核对。

## 结论

本产品需要组合三种成熟模式。量化终端提供导航和结果分层，AI IDE 提供自然语言、代码和助手的并排工作流，实验平台提供可追溯的运行产物和版本关系。单独模仿某一个项目会得到交易控制台、代码编辑器或报告页中的一种，无法覆盖“想法到可复现研究实验”的完整闭环。

## 值得直接借鉴的项目

| 项目 | 许可证 | GUI/工作流特点 | 对本项目的借鉴 |
| --- | --- | --- | --- |
| [Freqtrade](https://github.com/freqtrade/freqtrade) 与 [FreqUI](https://github.com/freqtrade/freqUI) | GPL-3.0 | Vue/Nuxt 控制台，回测运行、运行状态、策略参数、历史结果、图表、交易日志分层展示 | 运行队列、回测结果 KPI、图表和日志的页面分层。仅借鉴交互，不能直接复制 GPL 代码到 MIT 项目。 |
| [VeighNa](https://github.com/vnpy/vnpy) | MIT | 面向中国市场的桌面终端，模块化主窗口、数据管理、CTA 回测、风险管理和策略编辑 | A 股/ETF 的事件模型、数据管理和模块化导航。保留 Web 工作台形态，避免桌面端部署负担。 |
| [OpenBB](https://github.com/OpenBB-finance/OpenBB) | Apache-2.0 及组件许可证 | 数据平台、扩展 provider、统一 Python/API/MCP 接口和分析工作区 | 数据 provider 注册、统一数据模型、MCP 与 REST 边界、可扩展插件机制。OpenBB Workspace 本身的商业部分不作为开源依赖。 |
| [Microsoft Qlib](https://github.com/microsoft/qlib) | MIT | GUI 较弱，但把数据、模型、实验记录和回测流程组织成可复现研究系统 | 后端实验协议、数据快照、实验记录和指标来源。界面采用更清晰的项目/运行视图。 |
| [QuantConnect Lean](https://github.com/QuantConnect/Lean) | Apache-2.0 | 开源引擎和算法/回测对象模型，云端 UI 不完全开源 | 运行配置、订单、持仓、指标和引擎版本的领域对象。执行器与 Web UI 解耦。 |
| [Jesse](https://github.com/jesse-ai/jesse) | MIT | 研究、策略定义、回测、优化和交易的一体化工作流，强调简洁策略语法 | 策略资产、参数、回测和运行结果的连续上下文。 |
| [Hummingbot](https://github.com/hummingbot/hummingbot) | Apache-2.0 | 策略模板、连接器、终端/控制台和运行状态管理 | provider/执行器插件边界、运行状态和安全开关。 |

## AI 量化工作台参考

- [FinRobot](https://github.com/AI4Finance-Foundation/FinRobot) 与其桌面工作流适合参考 typed pipeline、专职 Agent、确定性计算节点和证据链。Agent 只提出假设和解释，指标、数据快照、哈希和门禁由确定性服务生成。
- [QuantMind](https://github.com/qusong0627/QuantMind) 适合参考 AI IDE 布局。左侧策略资产，中间代码/回测，右侧 AI 助手。其许可证为 AGPL，界面交互只做设计参考，不复制实现。
- [QuantDinger](https://github.com/OpenByteInc/QuantDinger) 适合参考从 Research、Python、Backtest、Paper 到 Live 的模块化导航。执行与研究需要在架构上隔离。

## 第一性原理转译

1. 用户要管理的是实验，而不是一次性聊天记录。每次修改生成新的策略版本和运行版本。
2. 用户要知道结论为什么可信。结果页必须把指标链接到数据快照、代码版本、配置和可靠性证据。
3. 用户不必先学会完整量化术语。研究页提供自然语言入口，StrategySpec 把缺口变成可回答的问题。
4. AI 需要有上下文，但不能拥有不可审计的最终决定权。右侧助手读取当前研究上下文，确定性节点负责计算和门禁。
5. 长期维护依赖稳定边界。UI、Agent 编排、策略规格、数据 provider、回测引擎和产物存储必须通过版本化 schema 解耦。

## 许可证与长期维护边界

- 本项目继续使用 MIT，优先借鉴 MIT、Apache-2.0 项目的数据模型和工程实践。
- GPL/AGPL 项目只参考公开的交互和产品组织方式，不复制代码、组件、图标或私有设计资产。
- 所有 provider、回测引擎和 Agent 都通过插件协议接入，核心工作台不绑定单一供应商。
- 每次发布记录参考项目、许可证、版本和实际采用的设计决定。

