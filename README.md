# QuantLab Text2Quant

QuantLab Text2Quant 是一个本地优先的量化研究工作台。它把自然语言研究想法整理成可审计的 `StrategySpec`，再交给策略设计、代码、可靠性审查和模拟回测 Agent 协作处理。

工作台适合研究 A 股、ETF、美股、加密资产和多资产配置策略。默认只生成规格、代码和审查结果。真实本地回测需要用户明确允许执行，演示结果只会用于内置的 ETF 动量示例。

## 能力

- 自然语言策略理解，覆盖趋势、动量、均值回归、网格、配对、多因子和风险配置
- 结构化 `StrategySpec`，记录标的、频率、信号、组合构建、成本、交易规则和验证计划
- 策略代码生成与本地 Codex 适配
- 确定性可靠性审查，覆盖未来函数、时点、复权、公司行动、幸存者偏差、T+1、涨跌停、停牌、成本、样本外和可解释性
- 回测周期选择、权益曲线、收益、最大回撤和 Sharpe 展示
- Plan → Ground → Execute → Validate → Revisit 研究工作流
- 可编辑的待确认研究口径面板，确认内容会写入下一次任务和运行清单
- 可编辑的 `config.json` 面板，配置覆盖会进入下一次 StrategySpec、策略代码和运行清单
- 最近运行历史、策略文件索引和服务器端运行产物回放
- walk-forward 窗口、基准、容量、参数邻域、反过拟合和点时数据验证计划
- `run_manifest.json`、`review.json` 和策略文件保存，方便复现和审阅
- 本地 HTTP 工作台，默认只监听 `127.0.0.1`

## 快速开始

### PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m quant_workbench.app
```

打开 <http://127.0.0.1:8765>。

也可以使用启动脚本。

```powershell
.\run_workbench.ps1
```

启动脚本会优先使用 `QuantLab` 虚拟环境中的 `uvicorn`。只有在你已经配置本地 QuantLab/AKQuant 环境时才需要这样做。纯 UI 和规格生成可以直接使用上面的 Python 启动方式。

### 配置本地 QuantLab

复制 `.env.example`，或设置环境变量。

```powershell
$env:QUANTLAB_ROOT = 'C:\path\to\QuantLab'
$env:QUANTLAB_HOST = '127.0.0.1'
$env:QUANTLAB_PORT = '8765'
python -m quant_workbench.app
```

## 工作流

1. 前端提交自然语言请求到 `POST /api/jobs`。
2. 策略设计 Agent 生成 `StrategySpec`，缺失条件会进入 `open_questions`。
3. 代码 Agent 生成可审阅 Python 策略文件。
4. 可靠性 Agent 合并 AST 规则、金融规则和本地 Codex 审查。
5. 演示请求读取已验证的本地结果。其他策略需要勾选本地执行后才会进入回测 Agent。
6. 运行目录保存策略、manifest、审查和回测产物。

## API

- `GET /api/health`
- `GET /api/projects`
- `GET /api/runs`
- `GET /api/runs/{run_id}`
- `GET /api/strategies`
- `GET /api/capabilities`
- `POST /api/jobs`，请求体为 `{ "prompt": "...", "demo": true, "execute": false, "period_preset": "10y" }`
- `GET /api/jobs/{job_id}`

## 开发检查

```powershell
python -m compileall quant_workbench
pytest -q
```

## 安全边界

- 默认绑定本机地址
- 默认不执行新生成的策略代码
- 当前项目没有券商连接、实盘下单或远程任务执行能力
- 本地执行功能会运行用户生成的策略代码。生产使用前应增加容器沙箱、网络隔离和资源限制
- “确认研究口径”和“允许本地执行策略代码”分别控制规格确认与代码执行
- 研究结果不构成投资建议

## 项目资料

- [产品重构 PRD v2](docs/PRD_v2.md)
- [开源量化 GUI 调研与借鉴边界](docs/OSS_GUI_RESEARCH.md)
- [产品 PRD](outputs/Quant-Workbench-PRD.md)
- [量化 Agent 对标报告](outputs/quant-agent-benchmark.md)
- [策略规格说明](docs/strategy-spec.md)
- [贡献指南](CONTRIBUTING.md)

## 许可证

MIT License。数据源、模型服务和外部量化工具仍受各自许可证及服务条款约束。
