"""Ways to run a command that hung, tried for real before they are suggested."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from nohang.probe import Probe, probe


@dataclass
class Fix:
    command: str
    env: dict[str, str] = field(default_factory=dict)
    note: str = ""
    verified: bool = False

    def shell(self) -> str:
        prefix = " ".join(f"{k}={v}" for k, v in self.env.items())
        return f"{prefix} {self.command}".strip()


def _sub(pattern: str, repl: str, cmd: str) -> str | None:
    new = re.sub(pattern, repl, cmd, count=1)
    return new if new != cmd else None


RUNNERS = {
    "npm": "npm exec --",
    "pnpm": "pnpm exec",
    "yarn": "yarn exec",
    "bun": "bunx",
}


def candidates(p: Probe, body: str = "") -> list[Fix]:
    cmd = p.command
    tool = cmd.split()[0] if cmd.split() else ""
    seen = (cmd + " " + body).lower()
    out: list[Fix] = []
    if p.verdict == "watch":
        if "vitest" in seen and " run" not in f" {seen}":
            out.append(
                Fix(
                    cmd + (" -- --run" if cmd.split()[0] in ("npm", "pnpm", "bun") else " --run"),
                    note="vitest runs once",
                )
            )
        if "jest" in seen:
            out.append(
                Fix(cmd + (" -- --watchAll=false" if cmd.split()[0] in ("npm", "pnpm", "bun") else " --watchAll=false"))
            )
        new = _sub(r"\s(-w|--watch)\b", "", cmd)
        if new:
            out.append(Fix(new, note="without watch mode"))
        inner = _sub(r"\s(-w|--watch)\b", "", body) if body else None
        if inner and tool in RUNNERS:
            out.append(Fix(f"{RUNNERS[tool]} {inner}", note="the script without watch mode"))
        elif inner and tool in ("make", "just"):
            out.append(Fix(inner, note="the recipe without watch mode"))
        out.append(Fix(cmd, {"CI": "1"}, note="most test runners stop watching when CI is set"))
    elif p.verdict == "prompt":
        new = _sub(r"\bnpm init\b(?!.*\s-y)", "npm init -y", cmd) or _sub(r"\bnpx (?!--yes)", "npx --yes ", cmd)
        if new:
            out.append(Fix(new, note="accepts the defaults"))
        out.append(Fix(cmd, {"CI": "1"}, note="many tools skip questions when CI is set"))
        out.append(
            Fix(
                f"yes | {cmd}",
                note="answers yes to every question; check what it asks first",
            )
        )
    elif p.verdict == "editor":
        out.append(
            Fix(
                cmd,
                {"GIT_EDITOR": "true", "EDITOR": "true", "VISUAL": "true"},
                note="keeps the default text",
            )
        )
    elif p.verdict == "pager":
        new = _sub(r"\bgit (?!--no-pager)", "git --no-pager ", cmd)
        if new:
            out.append(Fix(new))
        out.append(Fix(cmd, {"PAGER": "cat", "GIT_PAGER": "cat"}))
    return out


def find_fix(
    p: Probe,
    cwd: Path,
    body: str = "",
    timeout: float = 20,
    base_env: dict | None = None,
) -> Fix | None:
    """Try each candidate in the same mode; return the first that finishes."""
    import os

    for fix in candidates(p, body):
        if fix.command.startswith("yes | "):
            return fix  # never run blind answers; suggest only
        env = {**(base_env if base_env is not None else os.environ), **fix.env}
        again = probe(fix.command, cwd, p.mode, timeout=timeout, env=env, script=body)
        if again.verdict == "finished":
            fix.verified = True
            return fix
    return None
