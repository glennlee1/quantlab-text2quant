from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from typing import Any


@dataclass
class Check:
    name: str
    status: str
    evidence: str
    recommendation: str

    def as_dict(self) -> dict[str, str]:
        return self.__dict__.copy()


def review_strategy(code: str, spec: dict[str, Any]) -> dict[str, Any]:
    checks: list[Check] = []
    try:
        tree = ast.parse(code)
        syntax = "代码可以被 Python AST 解析"
        syntax_status = "PASS"
    except SyntaxError as exc:
        tree = None
        syntax = f"第 {exc.lineno} 行语法错误 {exc.msg}"
        syntax_status = "BLOCK"
    checks.append(Check("语法和结构", syntax_status, syntax, "先修复语法错误再运行回测"))

    future_hits = re.findall(r"\b(shift\s*\(\s*-|bfill|backfill|未来|lookahead|forward_fill_future)\b", code, re.I)
    checks.append(Check(
        "未来函数", "BLOCK" if future_hits else "WARN",
        "发现 " + ", ".join(future_hits[:4]) if future_hits else "没有发现明显的负向 shift 或 bfill。静态检查不能替代逐行数据审计",
        "检查每个信号只使用当时及以前的数据，并把信号时间与成交时间分开",
    ))

    has_cost = any(k in code.lower() for k in ("commission", "slippage", "stamp_tax", "fee"))
    checks.append(Check("交易成本", "PASS" if has_cost else "WARN", "代码中" + ("出现了成本相关配置" if has_cost else "没有看到成本配置"), "在回测表单中显式填写佣金、税费和滑点"))

    has_t1 = any(k in code.lower() for k in ("t_plus_one", "sellable_after", "t+1"))
    checks.append(Check("T+1 与最小交易单位", "PASS" if has_t1 else "WARN", "代码中" + ("出现了 T+1 相关设置" if has_t1 else "没有看到 T+1 相关设置"), "A 股股票和部分基金需要声明 T+1、lot_size 和交易日历"))

    has_action = any(k in code.lower() for k in ("dividend", "split", "adjust", "复权", "分红"))
    checks.append(Check("复权与公司行动", "PASS" if has_action else "WARN", "代码中" + ("出现了公司行动处理" if has_action else "没有看到分红或拆分处理"), "信号价格和成交价格应分离，并记录复权与分红口径"))

    has_explain = any(k in code.lower() for k in ("signal", "reason", "explain", "tag"))
    checks.append(Check("金融可解释性", "PASS" if has_explain else "WARN", "代码中" + ("有信号或理由字段" if has_explain else "没有看到信号理由或标签"), "结果页应展示入选原因、持仓变化和交易触发条件"))

    has_universe = bool(spec.get("universe"))
    checks.append(Check("股票池和幸存者偏差", "WARN" if has_universe else "BLOCK", "已声明股票池" if has_universe else "未声明股票池", "使用当时有效的股票池和历史成分，避免用今天的成分回填历史"))

    has_oos = any(k in str(spec).lower() for k in ("out_of_sample", "样本外", "walk-forward", "walk forward"))
    checks.append(Check("样本外验证", "PASS" if has_oos else "WARN", "策略规格" + ("已提出样本外或滚动验证" if has_oos else "未提出样本外验证"), "至少保留一段冻结规则后的样本外区间"))

    blocking = [c.as_dict() for c in checks if c.status == "BLOCK"]
    warnings = [c.as_dict() for c in checks if c.status == "WARN"]
    overall = "BLOCK" if blocking else ("WARN" if warnings else "PASS")
    score = max(0, min(100, 100 - len(blocking) * 35 - len(warnings) * 7))
    return {"overall": overall, "score": score, "blocking_issues": blocking, "warnings": warnings, "checks": [c.as_dict() for c in checks]}

