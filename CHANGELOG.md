# Changelog

## 0.5.1

- Reworked the workbench into a restrained light commercial interface inspired by mature productivity products such as Feishu and ByteDance internal tools.
- Added a neutral canvas, white cards, a single blue action colour, clearer form controls and readable result hierarchy.
- Kept the code editor dark for syntax readability and added an earlier responsive breakpoint for medium-width screens.

## 0.5.0

- Reframed the product as a project-oriented research studio with a three-pane workspace layout.
- Added the long-term product PRD and a documented open-source GUI research record.
- Replaced the previous single-column visual hierarchy with dedicated research input, code/configuration, run trace, history and result regions.

## 0.4.0

- Added an editable `config.json` panel for universe, period, lookback, rebalance, position limits, costs, execution timing, benchmark and cash rules.
- Persisted configuration overrides into the next job, StrategySpec, generated code and run manifest.
- Replaced placeholder strategy skeletons with a complete auditable fallback implementation and a completeness gate for Code Agent output.

## 0.3.1

- Added editable confirmation controls for StrategySpec open questions.
- Added a separate action for confirming assumptions and enabling local backtests.
- Persisted confirmed assumptions in the job payload and run manifest.

## 0.3.0

- Added server-side run history and strategy inventory APIs.
- Added a StrategySpec / ResearchCandidate contract card and workflow rail in the UI.
- Added deterministic walk-forward, benchmark, capacity, anti-overfit, parameter-neighborhood and point-in-time validation planning.
- Added grounding and validator stages to the observable Agent trace.
- Added an actionable confirmation panel for open research questions and execution consent.

## 0.2.0

- Added a publishable repository layout with packaging, CI, license and contribution docs.
- Added a structured StrategySpec validation boundary for natural-language strategies.
- Added deterministic reliability review and run manifest provenance to the local workflow.
- Kept demo results isolated from arbitrary natural-language strategies.

## 0.1.0

- Initial local-first Text2Quant workbench prototype.
