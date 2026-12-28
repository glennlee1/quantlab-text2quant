# QuantLab 量化研究工作台 PRD

## 文档状态

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 0.1，研究稿 |
| 产品名 | QuantLab 量化研究工作台，暂定名 |
| 目标市场 | 中国市场，优先 A 股和场内 ETF 日线 |
| 首选形态 | 本地优先的 Web 应用，后续可封装为桌面应用 |
| 当前阶段 | 已完成竞品调研和需求定义，尚未开始应用开发 |
| 评审门槛 | 先确认本 PRD，再进入设计和实现 |

## 1. 产品概述

QuantLab 是一个把行情数据、策略代码、回测配置、实验结果和策略版本放在同一项目工作区里的量化研究工具。

用户可以在一个页面里完成以下工作

1. 选择数据源、标的、时间范围和数据口径
2. 浏览表格、K 线、公司行动和数据质量结果
3. 编写或打开策略代码
4. 配置交易规则并运行回测
5. 查看净值、回撤、风险指标、持仓、成交、订单和日志
6. 保存一次实验，比较多次运行
7. 把一组代码、数据和参数登记为可复现的策略版本

产品不把“收益率卡片”当成最终结果。每个数字都要能回到具体的代码版本、数据快照、回测配置和警告信息。

## 2. 调研结论

### 2.1 参考产品和可借鉴能力

| 项目 | 类型 | 已验证的能力 | 对 QuantLab 的启发 | 主要限制 |
| --- | --- | --- | --- | --- |
| [QuantConnect LEAN](https://www.quantconnect.com/docs/v2/cloud-platform/projects) | 云端量化平台和开源引擎 | 项目文件、IDE、研究 Notebook、回测、优化、结果、日志、部署和团队协作 | 把项目、文件、研究、结果和部署放在一个工作区 | A 股数据和券商接入需要自行适配 |
| [BigQuant](https://bigquant.com/) | 中国 AI 投研平台 | 对话式研究、数据调用、策略构建、回测、归因、报告、模拟和部署 | 借鉴“项目工作区加对话助手”的研究闭环 | 云端数据、AI 和实盘能力有产品等级限制 |
| [聚宽 API 文档](https://www.joinquant.com/help/api/help?name=api) | 中国云端投研平台 | 历史数据、复权、指数历史成分、回测、模拟、订单、滑点和手续费配置 | 把 A 股公司行动、股票池和交易规则做成显式配置 | 云平台规则和数据授权依赖平台 |
| [米筐文档](https://www.ricequant.com/doc/) | 数据、回测、因子和资产管理平台 | RQData、RQAlpha Plus、因子研究、组合优化、资产管理和绩效归因 | 研究、组合和投后分析应共享同一套数据与实体 | 专业数据和产品通常需要授权 |
| [VN Py](https://github.com/vnpy/vnpy) | 桌面及交易框架 | 数据管理、图形回测、参数优化、组合策略、订单和风控模块 | 借鉴数据树、成交面板和风控面板 | 更偏交易终端，前端研究体验需要自行整合 |
| [Microsoft Qlib](https://github.com/microsoft/qlib) | 开源量化研究引擎 | 数据处理、模型训练、因子、风险、组合、回测、实验记录和订单执行 | 借鉴数据快照、实验记录和可复现工作流 | 没有现成的面向业务用户的工作台 UI |
| [AKTools MCP](https://akshare.akfamily.xyz/mcp.html) + [AKQuant MCP](https://akquant.akfamily.xyz/guide/mcp/) | 本地数据和回测 MCP | 查询接口、保存数据、准备数据、检查策略、运行回测、读取成交和比较运行 | 直接作为本产品的第一套数据和回测适配器 | AKQuant 仍需在外层补项目、版本、质量和权限管理 |
| [vectorbt](https://github.com/polakowo/vectorbt) | Python 研究引擎 | 向量化回测、参数广播、信号分析、成交、费用、回撤和交互式图表 | 适合做研究筛选、参数扫描和快速可视化 | 复杂成交模型和商业授权边界需要单独处理 |
| [Backtrader](https://github.com/mementum/backtrader) | Python 回测框架 | 多标的、多周期、订单类型、佣金、滑点、成交量填充、分析器和绘图 | 借鉴订单、佣金、滑点和多周期配置 | 没有内建 IDE、实验管理和安全隔离 |
| [NautilusTrader](https://github.com/nautechsystems/nautilus_trader) | 事件驱动交易引擎 | 确定性模拟、多市场、订单状态和回测到实盘的同一策略 | 借鉴订单状态、执行语义和可观察性 | 对本地 A 股 ETF 日线 MVP 来说偏重 |
| [TradingView 策略属性](https://www.tradingview.com/support/solutions/43000628599-strategy-tester/) | 图表和脚本平台 | 策略属性、初始资金、仓位、佣金、滑点、保证金和成交重算 | 回测表单必须把成交假设说清楚 | Pine 沙箱和数据模型不适合直接承载本地 Python |
| [JupyterLab 界面](https://jupyterlab.readthedocs.io/en/latest/user/interface.html) | 交互计算工作区 | 文件浏览器、Notebook、文本编辑器、终端、内核、标签页和工作区 | 借鉴多面板工作区和可保存布局 | Jupyter 本身不提供量化实验、回测和权限模型 |
| [MLflow Tracking](https://mlflow.org/docs/latest/ml/tracking/) | 实验管理系统 | Experiment、Run、参数、指标、标签、代码版本和 artifacts | 直接借鉴 Run、Artifact 和比较逻辑 | 需要改成策略和数据语义，不能直接照搬模型注册表 |

### 2.2 结论

现有产品大致分为四类

- 云端完整工作台，例如 BigQuant、聚宽、米筐和 QuantConnect
- 本地研究与回测引擎，例如 Qlib、AKQuant、RQAlpha、vectorbt 和 Backtrader
- 交易终端和执行框架，例如 VN Py、QMT 和 NautilusTrader
- 通用交互工作区，例如 JupyterLab 和 VS Code

没有一个现成项目同时满足以下组合

- 面向 A 股和场内 ETF 的本地数据口径
- 可直接查看数据、代码、回测结果和策略版本
- 使用现有 MCP 接口完成取数和回测
- 对公司行动、停牌、涨跌停、T+1、复权和交易成本给出明确警告
- 先在本机运行，数据和策略不必上传云端

因此，本产品不重写行情和回测引擎，而是把 AKTools、AKQuant、后续 Qlib 或 vectorbt 封装为可复现的研究工作区。

## 3. 产品定位

### 3.1 目标用户

第一阶段只服务单用户量化研究者和个人投资者，典型特点如下

- 能看懂 Python 策略代码，或者希望通过 AI 生成后再审核
- 主要研究 A 股、ETF 和低频策略
- 需要快速比较策略，却不希望维护多个脚本、CSV 和结果目录
- 重视回测假设和可复现，暂时不需要多人协作和实盘下单

### 3.2 产品目标

- 让用户在 10 分钟内从一个空项目完成首次取数、回测和结果查看
- 让每个回测结果都能追溯到代码、数据和参数
- 让数据问题在回测前显式暴露，不允许静默填补和静默修正
- 让用户在一个页面查看策略逻辑、交易规则、结果曲线和成交明细
- 让后续接入 Tushare、RQData、Qlib、vectorbt 或券商接口时不改前端核心模型

### 3.3 非目标

第一阶段不做以下事项

- 实盘下单和自动交易
- 分钟级、Tick 级和高频交易
- 多用户团队权限和组织计费
- 云端分布式任务调度
- 自动寻找“最佳参数”并直接发布策略
- 直接接受来源不明的策略代码并自动执行
- 自建一套独立回测引擎替代 AKQuant

## 4. 核心用户流程

### 流程 A 取数和查看

1. 创建项目
2. 选择 AKTools 或其他已配置数据源
3. 选择接口、标的、频率、日期和复权口径
4. 运行数据查询并保存为数据快照
5. 查看数据表、K 线、成交量、缺口、重复值和公司行动
6. 通过质量门禁后，把数据快照提供给策略

### 流程 B 编写和运行策略

1. 在项目中创建策略或打开已有版本
2. 使用代码编辑器查看 Python 文件
3. 运行静态检查
4. 选择数据快照和回测配置
5. 点击运行，查看阶段进度、日志和错误行号
6. 完成后打开结果页

### 流程 C 分析和保存结果

1. 查看收益、回撤、波动、夏普、换手和成本
2. 查看净值曲线、回撤曲线、年度收益和基准比较
3. 查看持仓、订单、成交、拒单和资金变动
4. 保存本次 Run 和报告
5. 与另一个 Run 比较
6. 把通过检查的 Run 标记为候选策略版本

### 流程 D 纸面验证

MVP 只允许导出配置和报告。后续版本可以增加纸面交易。任何实盘连接都必须经过单独的权限、风险和二次确认流程。

## 5. 信息架构

```text
项目
├── 总览
│   ├── 最近运行
│   ├── 最近数据快照
│   ├── 质量告警
│   └── 快捷操作
├── 数据中心
│   ├── 数据源
│   ├── 数据快照
│   ├── 数据浏览器
│   └── 数据质量
├── 研究区
│   ├── 策略列表
│   ├── 代码编辑器
│   ├── Notebook 入口
│   └── 运行配置
├── 回测中心
│   ├── 运行队列
│   ├── 结果总览
│   ├── 曲线和指标
│   ├── 持仓和成交
│   └── 日志和警告
├── 实验对比
│   ├── Run 列表
│   ├── 指标对比
│   ├── 曲线对比
│   └── 不可比原因
└── 策略注册表
    ├── 策略版本
    ├── 验证状态
    ├── 依赖和数据
    └── 导出
```

## 6. MVP 功能需求

### 6.1 项目和工作区

| 编号 | 需求 | 优先级 | 验收标准 |
| --- | --- | --- | --- |
| P-01 | 创建本地项目 | P0 | 创建后生成 `data`、`strategies`、`runs`、`reports` 目录 |
| P-02 | 打开最近项目 | P0 | 主页显示最近项目和最近运行 |
| P-03 | 保存工作区布局 | P1 | 关闭后恢复上次打开的面板和标签页 |
| P-04 | 展示引擎和依赖版本 | P0 | 总览能看到 AKTools、AKQuant、Python 和数据适配器版本 |

### 6.2 数据中心

| 编号 | 需求 | 优先级 | 验收标准 |
| --- | --- | --- | --- |
| D-01 | 管理数据源 | P0 | 显示 AKTools，支持启用和停用已配置服务 |
| D-02 | 搜索和查看接口 | P0 | 支持 `search_interfaces` 和 `describe_interface` |
| D-03 | 保存数据快照 | P0 | 调用 `save_data`，记录返回路径、接口参数、总行数和来源 |
| D-04 | 浏览数据 | P0 | 支持表格分页、筛选、排序、K 线和成交量图 |
| D-05 | 展示数据口径 | P0 | 显示 raw、前复权、后复权、总收益重建、时区和频率 |
| D-06 | 数据质量门禁 | P0 | 检查重复日期、缺失值、OHLC 关系、非正价格、上市前数据和异常跳点 |
| D-07 | 公司行动记录 | P0 | 展示分红、拆分、合并、停牌和上市日期。无法确认时显示警告 |
| D-08 | 数据快照不可变 | P0 | 文件 hash、参数和来源保存后不可被运行结果静默修改 |

### 6.3 代码和策略

| 编号 | 需求 | 优先级 | 验收标准 |
| --- | --- | --- | --- |
| S-01 | 代码树 | P0 | 展示策略目录和关联文件 |
| S-02 | Python 代码编辑 | P0 | 支持语法高亮、搜索、保存和只读查看运行版本 |
| S-03 | 静态检查 | P0 | 调用 `check_strategy`，显示错误行号和修改建议 |
| S-04 | 策略版本 | P0 | 每次发布生成不可变版本，记录文件 hash、提交或快照 hash |
| S-05 | 版本差异 | P1 | 显示两个策略版本的代码差异和配置差异 |
| S-06 | Notebook 入口 | P1 | 可打开本地 JupyterLab 或嵌入简化 Notebook 输出 |
| S-07 | AI 辅助 | P1 | 允许用户主动请求生成策略、解释代码和解释结果，生成后必须先审核 |

### 6.4 回测配置和执行

| 编号 | 需求 | 优先级 | 验收标准 |
| --- | --- | --- | --- |
| B-01 | 回测表单 | P0 | 选择策略版本、数据快照、日期、初始资金和基准 |
| B-02 | 交易规则表单 | P0 | 显式填写 lot size、T+0 或 T+1、佣金、印花税、过户费、滑点和成交时机 |
| B-03 | 市场规则 | P0 | 显示交易日历、涨跌停、停牌、分红和拆分处理方式 |
| B-04 | 运行队列 | P0 | 展示排队、运行、成功、失败和超时状态 |
| B-05 | 运行日志 | P0 | 实时展示阶段、日志、错误行号和失败原因 |
| B-06 | 调用 AKQuant | P0 | 执行 `prepare_data`、`check_strategy`、`run_backtest` 和 `get_run_details` |
| B-07 | 运行清单 | P0 | 保存代码、数据、引擎、依赖、参数、时区、日历和随机种子 |
| B-08 | 失败保护 | P0 | 质量门禁失败默认阻断，覆盖必须填写理由并进入审计日志 |

### 6.5 结果和实验

| 编号 | 需求 | 优先级 | 验收标准 |
| --- | --- | --- | --- |
| R-01 | 结果总览 | P0 | 显示总收益、CAGR、最大回撤、夏普、波动、胜率、换手和成本 |
| R-02 | 净值和回撤图 | P0 | 支持策略、基准和多个 Run 叠加 |
| R-03 | 持仓和成交 | P0 | 分页展示每日持仓、订单、成交、拒单和原因 |
| R-04 | 年度和区间分析 | P0 | 支持年度收益、滚动收益、月度收益和选定区间 |
| R-05 | 报告导出 | P0 | 导出 HTML、JSON、CSV 和 PNG |
| R-06 | 实验对比 | P1 | 2 至 N 个 Run 并排比较参数、指标和曲线 |
| R-07 | 不可比提示 | P0 | 数据、费用、撮合、频率或市场不同时高亮不可直接比较 |
| R-08 | 结果反向追溯 | P0 | 每张图、每个指标可跳回 Run、数据快照和代码版本 |

### 6.6 策略注册表

| 编号 | 需求 | 优先级 | 验收标准 |
| --- | --- | --- | --- |
| G-01 | 策略列表 | P0 | 显示名称、版本、状态、最近运行和标签 |
| G-02 | 发布版本 | P0 | 发布后代码和配置不可变，修改只能产生新版本 |
| G-03 | 验证状态 | P0 | 记录数据质量、静态检查、回测、样本外和纸面验证状态 |
| G-04 | 复制和回滚 | P1 | 可从某个版本复制新策略或将候选版本标记为当前版本 |
| G-05 | 纸面交易 | P2 | 只在权限和风险模块完成后实现，不进入第一版 |

## 7. 回测表单的强制字段

以下字段不得隐藏在默认值中

- 初始资金和币种
- 标的和股票池
- 数据源和数据快照 ID
- 数据频率和时区
- raw、前复权、后复权或总收益口径
- 分红和拆分处理
- 交易日历
- 最小交易单位
- T+0 或 T+1
- 佣金、最低佣金、印花税、过户费和滑点
- 成交时机，例如下一根开盘、收盘或指定价格
- 涨跌停、停牌、成交量限制和现金利息
- 基准
- 随机种子和依赖锁

## 8. 数据正确性规则

### 8.1 必须阻断的情况

- 日期重复
- 日期不是单调或无法解释
- OHLC 关系不成立
- 价格和成交量为负数
- 数据出现在上市日期之前
- 关键列缺失
- 复权和分红口径未声明
- 运行数据快照与策略配置不一致
- 代码和依赖版本无法记录

### 8.2 必须警告但可以由用户覆盖的情况

- 交易日缺口
- 停牌期间沿用前收估值
- 多源价格存在小幅差异
- ETF 份额折算
- 价格异常跳点
- 日线开盘价只是日内首笔成交的近似
- 分红到账日与除息日不同

### 8.3 防止未来函数

- 任何前复权、动态复权和总收益重建都要在数据快照中记录
- 信号生成时间和成交时间必须分开显示
- 上市前不得用前收或零值填充
- 指数成分必须使用当时有效成分，不使用当前成分回填历史
- 结果页显示数据是否包含未来可知信息

## 9. 数据模型

```text
Project 1 ── N Strategy
Strategy 1 ── N StrategyVersion
StrategyVersion 1 ── N Run
DatasetSnapshot 1 ── N Run
DatasetSnapshot 1 ── N ValidationRun
Run 1 ── N Artifact
Run 1 ── N AuditEvent
```

### Project

项目名称、目录、默认数据源、默认引擎、创建时间和最近打开时间。

### Strategy

策略名称、描述、标签、市场、频率、负责人和当前候选版本。

### StrategyVersion

代码 hash、文件列表、提交 ID、依赖锁、创建人、创建时间、验证状态和备注。发布后不可变。

### DatasetSnapshot

provider、接口、参数、标的、股票池、频率、时间范围、时区、复权口径、公司行动政策、文件 hash、行数、列 schema 和质量结果。

### Run

strategy_version_id、dataset_snapshot_id、engine_version、python_version、config、timezone、calendar、seed、状态、开始时间、结束时间、退出码和警告。

### Artifact

metrics、equity、orders、trades、positions、logs、plots、report 和原始导出文件。每个 artifact 有内容 hash 和媒体类型。

## 10. 推荐技术方案

### 10.1 形态选择

第一版采用本地优先 Web 应用

- 浏览器作为界面
- 本地后端负责项目、数据、运行和文件管理
- AKTools 和 AKQuant 继续由本地 MCP 进程提供数据和回测能力
- DuckDB 保存查询和实验元数据
- CSV、Parquet、JSON、HTML 和 PNG 作为可检查的 artifacts
- Git 或文件 hash 负责策略版本追踪
- 后续可用 Tauri 封装为桌面应用

这个形态沿用了 JupyterLab 的多面板工作区，又保留了 QuantConnect 的项目和结果管理。它比直接把 JupyterLab 当成产品更容易实现质量门禁、回测清单和策略注册表。

### 10.2 建议的初始技术栈

| 层 | 建议 | 说明 |
| --- | --- | --- |
| 前端 | React 或 Next.js、Monaco Editor、Plotly、TanStack Table | 代码、图表和大表格组件成熟 |
| 后端 | Python FastAPI | 复用现有 Python 环境和 MCP 客户端 |
| 元数据 | SQLite 或 DuckDB | 单用户本地部署足够，后续可换 PostgreSQL |
| 行情文件 | Parquet | 适合列式读取、缓存和可复现快照 |
| 任务 | 本地队列和子进程 | MVP 先保证单任务稳定，后续再并发 |
| 版本 | Git 加文件 hash | 对没有 Git 的项目仍可复现 |
| 报告 | HTML、JSON、CSV、PNG | 浏览、归档和外部分享都能覆盖 |
| 适配器 | MCP Adapter Interface | AKTools、AKQuant、Tushare、RQData 可替换 |

### 10.3 MCP 适配层

第一版需要对以下调用做统一封装

```text
search_interfaces
describe_interface
get_data
save_data
prepare_data
check_strategy
run_backtest
get_run_details
compare_runs
```

界面不直接依赖某个服务的私有返回字段。适配层负责把不同服务转换为统一的 Dataset、Run、Metric、Order、Trade 和 Artifact 模型。

## 11. 安全与可观测性

策略执行等同于执行本地 Python 代码，不能把“有 MCP”当成安全边界。

第一版必须做到

- 运行目录白名单，只允许访问当前项目和数据目录
- 策略进程使用独立子进程
- 默认关闭外部网络和系统凭据继承
- Token 不写入代码、日志、artifact 或报告
- 单次运行有超时、内存和输出大小限制
- 运行前显示将执行的文件和命令
- 来源不明的策略文件要求用户确认
- 记录运行人、时间、代码 hash、数据 hash 和配置 hash
- 任何失败都保留错误行号和标准错误输出
- 实盘和券商凭证在 MVP 中完全禁用

## 12. MVP 验收标准

### 首次成功路径

在干净项目中，用户可以完成以下过程

1. 创建项目
2. 使用 AKTools 获取一份 A 股或 ETF 日线
3. 在表格和图表中查看数据
4. 通过数据质量检查
5. 打开示例策略并通过静态检查
6. 配置资金、费用、滑点和 T+1
7. 运行 AKQuant 回测
8. 查看净值、回撤、指标、持仓、成交和日志
9. 保存 HTML、JSON 和 CSV
10. 关闭并重开应用后仍能打开同一 Run

### 可复现验收

- 在干净目录使用同一个 manifest 重跑
- signals、equity、orders 和 metrics 在约定浮点容差内一致
- 代码、数据、引擎和依赖版本全部可追溯
- 质量门禁失败时默认不启动回测
- 覆盖质量门禁时必须留下理由

### 比较验收

- 只有市场、频率、费用、撮合和数据口径一致的 Run 默认允许横向比较
- 不同条件的 Run 仍可查看，但显示不可直接比较
- 结果卡片不能只显示收益率，必须显示 Run、代码、数据和配置 ID

## 13. 分阶段路线图

### 阶段 0 研究原型

- 项目目录和元数据
- AKTools 和 AKQuant 适配层
- 数据表和 K 线预览
- 单任务回测
- 结果摘要和基础导出

### 阶段 1 MVP

- 数据质量门禁
- 代码编辑器
- 回测配置表单
- 运行日志
- 订单、成交、持仓和资金表
- Run、Artifact 和策略版本
- HTML、JSON、CSV 和 PNG 报告

### 阶段 2 研究效率

- Notebook 面板
- 多 Run 对比
- 参数网格和批量任务
- Walk-forward 检验
- 实验标签、搜索和收藏
- 报告模板

### 阶段 3 纸面交易

- 纸面账户
- 定时任务
- 信号通知
- 交易日历和盘前检查
- 风控规则和审计

### 阶段 4 实盘接入

- 券商或交易所适配器
- 二次确认
- 凭证管理
- 委托、成交、持仓、资金和对账
- 熔断、限额、撤单和异常恢复

## 14. 风险清单

| 风险 | 后果 | 第一版措施 |
| --- | --- | --- |
| 未来函数和幸存者偏差 | 回测收益虚高 | 数据快照、PIT 口径、质量门禁和警告 |
| 分红拆分处理错误 | 动量和收益计算错误 | 单独保存公司行动事件并显示处理方式 |
| 交易成本遗漏 | 高频策略虚假盈利 | 回测表单强制填写费用和滑点 |
| 不同数据源口径不同 | Run 不可比较 | 来源、版本和 hash 全部记录 |
| 策略代码任意执行 | 本地文件和凭证泄露 | 白名单目录、隔离进程、默认禁网 |
| 依赖升级导致无法复跑 | 结果无法复现 | 依赖锁和 engine version |
| 参数过拟合 | 样本外失效 | 固定测试集、walk-forward 和提示 |
| 数据授权限制 | 无法合法分发数据 | 只保存用户有权使用的快照和引用 |
| 前端只显示汇总数字 | 用户无法核查结果 | 每个数字都链接到 Run、数据和代码 |

## 15. 需要确认的产品决策

以下决定可以在实现前一次性确认

1. 第一版是否只做 Windows 本地部署和 A 股 ETF 日线
2. 是否把 AKTools 和 AKQuant 作为默认且唯一的第一版适配器
3. 是否接受单用户、单任务、无登录、无团队协作的 MVP
4. 是否允许策略进程访问网络。默认建议关闭
5. 是否把 Notebook 放到 P1，而不是 P0
6. 是否把 Tushare Token 等凭据留到后续版本
7. 是否把“候选策略版本”作为 MVP 的最后一步，而不做纸面交易

## 附录 A 竞品来源

- [QuantConnect Projects](https://www.quantconnect.com/docs/v2/cloud-platform/projects)
- [QuantConnect Research Environment](https://www.quantconnect.com/docs/v2/research-environment)
- [QuantConnect Backtest Results](https://www.quantconnect.com/docs/v2/cloud-platform/backtesting/results)
- [BigQuant](https://bigquant.com/)
- [聚宽 API 文档](https://www.joinquant.com/help/api/help?name=api)
- [米筐文档](https://www.ricequant.com/doc/)
- [VN Py](https://github.com/vnpy/vnpy)
- [AKTools MCP](https://akshare.akfamily.xyz/mcp.html)
- [AKQuant MCP](https://akquant.akfamily.xyz/guide/mcp/)
- [Microsoft Qlib](https://github.com/microsoft/qlib)
- [Qlib Portfolio Strategy](https://qlib.readthedocs.io/en/latest/component/strategy.html)
- [vectorbt](https://github.com/polakowo/vectorbt)
- [Backtrader](https://github.com/mementum/backtrader)
- [NautilusTrader](https://github.com/nautechsystems/nautilus_trader)
- [TradingView Strategy Properties](https://www.tradingview.com/support/solutions/43000628599-strategy-tester/)
- [JupyterLab Interface](https://jupyterlab.readthedocs.io/en/latest/user/interface.html)
- [MLflow Tracking](https://mlflow.org/docs/latest/ml/tracking/)
- [Great Expectations](https://docs.greatexpectations.io/docs/core/define_expectations/)

## 附录 B 当前判断

最适合当前环境的路线是

> 本地优先 Web 工作台，前端负责浏览和管理，FastAPI 负责项目与运行编排，AKTools 负责数据，AKQuant 负责回测，DuckDB 和 Parquet 负责本地保存，Git 和 hash 负责版本追踪。

这个方案先解决研究工作流的断裂问题，再逐步增加参数扫描、纸面交易和实盘适配。它没有把一个复杂的云端量化平台一次性搬进本机，也没有把回测引擎和数据供应商绑定到前端。

