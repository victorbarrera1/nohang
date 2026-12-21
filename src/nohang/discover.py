"""Collect the commands a project defines: package.json scripts, Makefile targets, just recipes."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

# Names that are safe to try: they check, build or serve, and don't publish or delete.
SAFE_NAME = re.compile(
    r"^(test|tests|check|lint|typecheck|type-check|types|tsc|build|compile|dev|develop|start|serve|preview|watch|"
    r"storybook|docs|doc|bench|e2e|coverage|cov|ci|verify|validate|run|help)([:_-].*)?$",
    re.I,
)
# Names and commands never run without --all: they change things outside the working tree, or delete.
DANGER = re.compile(
    r"\b(deploy|publish|release|push|upload|migrate|migration|seed|reset|drop|destroy|purge|prune|clean|clear|"
    r"rm\s+-|rimraf|uninstall|delete|teardown|prod(uction)?|terraform\s+apply|kubectl\s+apply|docker\s+push|"
    r"npm\s+publish|twine|gh\s+release|git\s+push|git\s+tag|ssh|scp|rsync)\b",
    re.I,
)
# Names and commands that rewrite files in place.
WRITES = re.compile(
    r"(^|[:_-])(fix|format|fmt|write|update|upgrade|bump|snapshot|generate|gen|codegen)\b|--fix\b|--write\b|\s-u\b",
    re.I,
)


@dataclass
class Command:
    name: str  # how a person types it: `npm run dev`, `make test`
    body: str  # what it runs underneath
    origin: str  # package.json, Makefile, justfile, argument
    safety: str = "safe"  # safe, writes, danger, unknown

    def argv(self) -> list[str]:
        import shlex

        return shlex.split(self.name)


def classify(name: str, body: str) -> str:
    if DANGER.search(name) or DANGER.search(body):
        return "danger"
    if WRITES.search(name) or WRITES.search(body):
        return "writes"
    if SAFE_NAME.match(name):
        return "safe"
    return "unknown"


def manager(root: Path) -> str:
    for lock, name in (
        ("pnpm-lock.yaml", "pnpm"),
        ("yarn.lock", "yarn"),
        ("bun.lockb", "bun"),
        ("bun.lock", "bun"),
    ):
        if (root / lock).exists():
            return name
    return "npm"


def _is_hook(name: str, scripts: dict) -> bool:
    """`pretest` and `posttest` run around `test` on their own; don't run them twice."""
    for prefix in ("pre", "post"):
        if name.startswith(prefix) and name[len(prefix) :] in scripts:
            return True
    return False


def from_package_json(root: Path) -> list[Command]:
    path = root / "package.json"
    if not path.exists():
        return []
    try:
        scripts = json.loads(path.read_text(encoding="utf-8")).get("scripts") or {}
    except (ValueError, AttributeError):
        return []
    tool = manager(root)
    out = []
    for name, body in scripts.items():
        if not isinstance(body, str) or _is_hook(name, scripts):
            continue
        if name in (
            "prepare",
            "install",
            "postinstall",
            "preinstall",
            "prepublishOnly",
            "prepack",
            "postpack",
        ):
            continue
        cmd = f"{tool} test" if name == "test" else f"{tool} run {name}"
        out.append(Command(cmd, body, "package.json", classify(name, body)))
    return out


MAKE_TARGET = re.compile(r"^([A-Za-z0-9][\w.-]*)\s*:(?!=)([^\n]*)$")


def from_makefile(root: Path) -> list[Command]:
    for name in ("Makefile", "makefile", "GNUmakefile"):
        path = root / name
        if path.exists():
            break
    else:
        return []
    out = []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    for i, line in enumerate(lines):
        m = MAKE_TARGET.match(line)
        if not m or m.group(1).startswith(".") or "%" in m.group(1):
            continue
        body = []
        for nxt in lines[i + 1 :]:
            if not nxt.startswith("\t"):
                break
            body.append(nxt.strip())
        target = m.group(1)
        text = "; ".join(body)
        out.append(Command(f"make {target}", text, "Makefile", classify(target, text)))
    return out


JUST_RECIPE = re.compile(r"^@?([A-Za-z0-9][\w-]*)(\s+[^:=]*)?:(?!=)")


def from_justfile(root: Path) -> list[Command]:
    for name in ("justfile", "Justfile", ".justfile"):
        path = root / name
        if path.exists():
            break
    else:
        return []
    out = []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    for i, line in enumerate(lines):
        m = JUST_RECIPE.match(line)
        if not m or line.startswith((" ", "\t")):
            continue
        if m.group(2) and m.group(2).strip():  # recipe takes parameters; can't guess them
            continue
        body = []
        for nxt in lines[i + 1 :]:
            if not nxt.startswith((" ", "\t")) or not nxt.strip():
                break
            body.append(nxt.strip())
        text = "; ".join(body)
        out.append(Command(f"just {m.group(1)}", text, "justfile", classify(m.group(1), text)))
    return out


def discover(root: Path) -> list[Command]:
    return from_package_json(root) + from_makefile(root) + from_justfile(root)
