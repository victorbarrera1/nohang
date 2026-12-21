"""Command line: nohang [options] [-- command ...]."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from nohang import __version__
from nohang.discover import Command, discover
from nohang.fixes import find_fix
from nohang.probe import probe
from nohang.report import Row, as_json, section, text, write_section

SKIP = {
    "danger": "might publish, deploy or delete (pass --all, or name it with --only)",
    "writes": "rewrites files (pass --all, or name it with --only)",
    "unknown": "unknown name (pass --all, or name it with --only)",
}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="nohang",
        description="Run your project's commands the way a coding agent does (no terminal, nobody typing) and "
        "find the ones that never return: prompts, editors, pagers, watch mode and servers. Suggests a "
        "version that returns, after checking it does.",
        epilog="examples:\n  nohang\n  nohang --tty\n  nohang -- 'npm init' 'git commit'\n  nohang --write AGENTS.md",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "-C",
        dest="cwd",
        type=Path,
        default=Path("."),
        help="project folder (default: current)",
    )
    p.add_argument(
        "--timeout",
        type=float,
        default=20,
        metavar="SECONDS",
        help="how long a command may take (default 20)",
    )
    p.add_argument(
        "--tty",
        action="store_true",
        help="give commands a terminal, like agents that run a real shell",
    )
    p.add_argument(
        "--only",
        action="append",
        default=[],
        metavar="NAME",
        help="check only these (e.g. 'npm run dev')",
    )
    p.add_argument(
        "--all",
        action="store_true",
        help="also run commands that may write files, deploy or delete",
    )
    p.add_argument("--no-fix", action="store_true", help="don't try alternatives")
    p.add_argument("--format", choices=("text", "markdown", "json"), default="text")
    p.add_argument(
        "--write",
        metavar="FILE",
        help="add or update the nohang section of this file (AGENTS.md)",
    )
    p.add_argument("--version", action="version", version=f"nohang {__version__}")
    p.add_argument("commands", nargs="*", help="commands to check instead of the project's own")
    return p


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    cwd = a.cwd.resolve()
    mode = "tty" if a.tty else "pipe"
    if mode == "tty" and sys.platform == "win32":
        print("nohang: --tty is not available on Windows", file=sys.stderr)
        return 2
    if a.commands:
        cmds = [Command(c, "", "argument", "safe") for c in a.commands]
    else:
        cmds = discover(cwd)
        if a.only:
            wanted = set(a.only)
            cmds = [c for c in cmds if c.name in wanted or c.name.split()[-1] in wanted]
            for c in cmds:
                c.safety = "safe"
    if not cmds:
        print(
            "nohang: no package.json scripts, Makefile targets or just recipes here. Pass commands after --.",
            file=sys.stderr,
        )
        return 2
    rows: list[Row] = []
    for c in cmds:
        if c.safety != "safe" and not a.all:
            rows.append(Row(c, None, skipped=SKIP[c.safety]))
            continue
        if sys.stderr.isatty():
            print(
                f"\r\033[2Knohang: trying {c.name}…",
                end="",
                file=sys.stderr,
                flush=True,
            )
        p = probe(c.name, cwd, mode, timeout=a.timeout, script=c.body)
        fix = None
        if p.verdict in ("watch", "prompt", "editor", "pager") and not a.no_fix:
            fix = find_fix(p, cwd, c.body, timeout=a.timeout)
        rows.append(Row(c, p, fix))
    if sys.stderr.isatty():
        print("\r\033[2K", end="", file=sys.stderr, flush=True)
    if a.write:
        how = write_section(a.write, section(rows, a.timeout))
        print(f"nohang: {how} the section in {a.write}", file=sys.stderr)
    if a.format == "json":
        print(as_json(rows))
    elif a.format == "markdown":
        print(section(rows, a.timeout), end="")
    else:
        print(text(rows, a.timeout, mode))
    hangs = [r for r in rows if r.probe and r.probe.verdict in ("prompt", "editor", "pager", "watch")]
    return 1 if hangs else 0


if __name__ == "__main__":
    raise SystemExit(main())
