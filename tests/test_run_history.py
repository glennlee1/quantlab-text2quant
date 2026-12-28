import json

from quant_workbench.orchestrator import Orchestrator


def test_persisted_run_history_is_readable(tmp_path):
    runs = tmp_path / "runs" / "abc123"
    runs.mkdir(parents=True)
    (runs / "run_manifest.json").write_text(
        json.dumps(
            {
                "created_at": "2026-01-01T00:00:00+00:00",
                "prompt": "Use momentum on SPY",
                "market": "US Equity",
                "strategy": {"name": "SPY momentum", "type": "动量"},
                "strategy_spec_fingerprint": "abc123fingerprint",
                "backtest_period": {"preset": "1y", "start": "2025-01-01", "end": "2025-12-31"},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (runs / "job.json").write_text(
        json.dumps({"spec": {"strategy_name": "SPY momentum", "strategy_type": "动量", "market": "US Equity"}, "backtest": {"status": "DEMO", "metrics": {"sharpe": 0.8}}}, ensure_ascii=False),
        encoding="utf-8",
    )
    (runs / "review.json").write_text(json.dumps({"overall": "WARN", "score": 76}), encoding="utf-8")

    orchestrator = Orchestrator(tmp_path, tmp_path / "quantlab")
    summaries = orchestrator.list_run_summaries()
    assert summaries[0]["run_id"] == "abc123"
    assert summaries[0]["strategy_name"] == "SPY momentum"
    assert summaries[0]["metrics"]["sharpe"] == 0.8
    assert orchestrator.get_run_detail("abc123")["status"] == "completed"
    assert orchestrator.get_run_detail("../secrets") is None
