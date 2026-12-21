"""Text report and the AGENTS.md section."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass

from nohang import __version__
from nohang.discover import Command
from nohang.fixes import Fix
from nohang.probe import Probe

START, END = "<!-- nohang:start -->", "<!-- nohang:end -->"
ICON = {
    "finished": "✓",
    "server": "◉",
    "watch": "↻",
    "prompt": "?",
    "editor": "✎",
    "pager": "≡",
    "slow": "…",
}
WORDS = {
    "server": "starts a server and never exits",
    "watch": "watches files and never exits",
    "prompt": "waits for an answer",
    "editor": "opens an editor",
    "pager": "opens a pager",
    "slow": "still running",
}


@dataclass
class Row:
    cmd: Command
    probe: Probe | None
    fix: Fix | None = None
    skipped: str = ""


def _paint(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if sys.stdout.isatty() and not os.environ.get("NO_COLOR") else text


def text(rows: list[Row], timeout: float, mode: str) -> str:
    out = [
        f"nohang {__version__} · {len(rows)} command(s) · {mode} mode · {timeout:g}s limit",
        "",
    ]
    width = min(max((len(r.cmd.name) for r in rows), default=10), 40)
    for r in rows:
        name = f"{r.cmd.name:<{width}}"
        if r.skipped:
            out.append(_paint(f"  · {name}  skipped: {r.skipped}", "2"))
            continue
        p = r.probe
        assert p is not None
        if p.verdict == "finished":
            status = "ok" if p.code == 0 else f"exit {p.code}"
            out.append(f"  {_paint('✓', '32')} {name}  returns in {p.seconds:.1f}s ({status})")
            continue
        color = "33" if p.verdict in ("server", "slow") else "31"
        out.append(f"  {_paint(ICON[p.verdict], color)} {name}  " + _paint(p.detail or WORDS[p.verdict], color))
        if r.fix:
            tag = "checked" if r.fix.verified else "untested"
            out.append(
                _paint(
                    f"      → use: {r.fix.shell()}  ({tag}{'; ' + r.fix.note if r.fix.note else ''})",
                    "32",
                )
            )
        elif p.verdict == "server":
            port = f" and wait for port {p.ports[0]}" if p.ports else ""
            out.append(
                _paint(
                    f"      → run it in the background{port}; it is not supposed to exit",
                    "2",
                )
            )
        elif p.verdict == "slow":
            out.append(
                _paint(
                    f"      → takes longer than {timeout:g}s: tell the agent, or give it a faster command",
                    "2",
                )
            )
    hangs = [r for r in rows if r.probe and r.probe.verdict in ("prompt", "editor", "pager", "watch")]
    out.append("")
    if hangs:
        out.append(f"{len(hangs)} command(s) would leave an agent waiting. Write the safe versions into AGENTS.md:")
        out.append("  nohang --write AGENTS.md")
    else:
        out.append(_paint("✓ Nothing here waits for input.", "32"))
    return "\n".join(out)


def section(rows: list[Row], timeout: float) -> str:
    lines = [
        START,
        "## Running commands (for agents)",
        "",
        "Checked with nohang: each command was run with nobody typing.",
        "",
    ]
    ok = [r for r in rows if r.probe and r.probe.verdict == "finished" and r.probe.code == 0]
    if ok:
        lines.append("These return on their own:")
        lines.append("")
        lines.extend(f"- `{r.cmd.name}` (about {max(1, round(r.probe.seconds))}s)" for r in ok)
        lines.append("")
    special = [r for r in rows if r.probe and r.probe.verdict != "finished"]
    if special:
        lines.append("Run these differently:")
        lines.append("")
        for r in special:
            p = r.probe
            if r.fix:
                lines.append(f"- `{r.cmd.name}` {WORDS[p.verdict]}. Use `{r.fix.shell()}` instead.")
            elif p.verdict == "server":
                port = f" on port {p.ports[0]}" if p.ports else ""
                lines.append(f"- `{r.cmd.name}` is a server{port}: start it in the background and check the port.")
            elif p.verdict == "slow":
                lines.append(f"- `{r.cmd.name}` takes longer than {timeout:g}s. Give it a long timeout.")
            else:
                lines.append(f"- `{r.cmd.name}` {WORDS[p.verdict]} ({p.detail}). Don't run it without a person.")
        lines.append("")
    lines.append(END)
    return "\n".join(lines) + "\n"


def write_section(path, block: str) -> str:
    """Insert or replace the nohang block in a Markdown file. Returns 'added' or 'updated'."""
    from pathlib import Path

    path = Path(path)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if START in text and END in text:
        before, rest = text.split(START, 1)
        after = rest.split(END, 1)[1]
        path.write_text(before + block.rstrip("\n") + after, encoding="utf-8")
        return "updated"
    sep = "" if not text else ("\n" if text.endswith("\n") else "\n\n")
    if text and not text.endswith("\n\n"):
        sep = "\n" if text.endswith("\n") else "\n\n"
    path.write_text(text + sep + block, encoding="utf-8")
    return "added"


def as_json(rows: list[Row]) -> str:
    data = []
    for r in rows:
        item = {"command": r.cmd.name, "origin": r.cmd.origin, "safety": r.cmd.safety}
        if r.skipped:
            item["skipped"] = r.skipped
        if r.probe:
            item.update(
                verdict=r.probe.verdict,
                seconds=round(r.probe.seconds, 2),
                exit=r.probe.code,
                detail=r.probe.detail or None,
                ports=r.probe.ports or None,
            )
        if r.fix:
            item["fix"] = {"command": r.fix.shell(), "verified": r.fix.verified}
        data.append(item)
    return json.dumps({"version": __version__, "commands": data}, indent=2, ensure_ascii=False)
