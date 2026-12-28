# Contributing to QuantLab Text2Quant

Thanks for helping improve the workbench.

## Development setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install pytest
```

Run checks before opening a pull request.

```powershell
python -m compileall quant_workbench
pytest -q
```

## Design rules

- Keep natural-language interpretation separate from deterministic computation.
- Store the complete StrategySpec and run manifest for every research job.
- A missing data or trading-rule assumption must produce a visible warning.
- Demo metrics must never be shown for an unrelated natural-language request.
- Do not add broker order placement or remote code execution without a separate security review.
