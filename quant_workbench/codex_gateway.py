from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def _codex_command() -> str:
    candidates = ["codex.cmd", "codex", "codex.ps1"] if os.name == "nt" else ["codex"]
    for candidate in candidates:
        found = shutil.which(candidate)
        if found:
            return found
    raise FileNotFoundError("找不到 Codex CLI，请确认 codex 已在 PATH 中")


def parse_json_object(value: str) -> dict[str, Any] | None:
    text = value.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            try:
                obj = json.loads(text[start : end + 1])
                return obj if isinstance(obj, dict) else None
            except json.JSONDecodeError:
                return None
    return None


@dataclass
class CodexResult:
    text: str
    parsed: dict[str, Any] | None
    events: list[dict[str, Any]] = field(default_factory=list)
    stderr: str = ""
    duration_s: float = 0.0


class CodexGateway:
    """Small, local-only adapter around `codex exec --json`.

    It deliberately starts an ephemeral process for every agent role. This keeps
    each role's context separate and makes the run manifest easy to audit.
    """

    def __init__(self, root: Path, timeout_s: int = 180):
        self.root = Path(root).resolve()
        self.timeout_s = timeout_s

    async def ask(self, prompt: str, *, write: bool = False, use_user_config: bool = False) -> CodexResult:
        command = _codex_command()
        sandbox = "workspace-write" if write else "read-only"
        args = [
            command,
            "exec",
            "--ephemeral",
            "--json",
            "--skip-git-repo-check",
            "-C",
            str(self.root),
            "-s",
            sandbox,
            prompt,
        ]
        if not use_user_config:
            args.insert(-1, "--ignore-user-config")
        started = time.perf_counter()
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            creationflags=getattr(asyncio.subprocess, "CREATE_NO_WINDOW", 0),
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=self.timeout_s)
        events: list[dict[str, Any]] = []
        messages: list[str] = []
        for line in stdout.decode("utf-8", "replace").splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            events.append(event)
            item = event.get("item", {})
            if event.get("type") == "item.completed" and item.get("type") == "agent_message":
                messages.append(str(item.get("text", "")))
        text = messages[-1] if messages else ""
        return CodexResult(
            text=text,
            parsed=parse_json_object(text),
            events=events,
            stderr=stderr.decode("utf-8", "replace"),
            duration_s=round(time.perf_counter() - started, 2),
        )

