"""Run one command the way a coding agent's shell tool does, and work out why it doesn't return.

Two modes:
- pipe: no terminal, stdin is an open pipe that never gets input (an agent's tool call).
- tty:  a pseudo-terminal with nobody typing (tools that give the agent a terminal).
"""

from __future__ import annotations

import os
import re
import select
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

WATCH = re.compile(
    r"watching for (file )?changes|waiting for file changes|watch usage|press [a-z] to|press h (to|\+ enter)|"
    r"\[nodemon\] watching|file change detected|watching files|watch mode|rerun|ready in \d+|compiled successfully",
    re.I,
)
SERVER = re.compile(
    r"listening (on|at)|running (on|at) https?://|serving (at|on)|server (started|running|listening)|"
    r"local:\s+https?://|https?://(localhost|127\.0\.0\.1|0\.0\.0\.0)(:\d+)?",
    re.I,
)
PROMPT = re.compile(
    r"(\?\s*(\(.*\))?\s*$|\(y/n\)|\[y/n\]|\(yes\)|ok to proceed|password:|passphrase|enter .*:\s*$|›\s*$|>\s*$|:\s*$"
    r"|:\s*\([^)]*\)\s*$)",
    re.I,
)
WATCH_FLAG = re.compile(r"(\s--watch(all)?\b|\s-w\b|\bwatch\b|\bnodemon\b|--reload\b)", re.I)
EDITORS = {
    "vi",
    "vim",
    "nvim",
    "nano",
    "emacs",
    "pico",
    "joe",
    "code",
    "subl",
    "micro",
    "hx",
}
PAGERS = {"less", "more", "most"}
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\r")


@dataclass
class Probe:
    command: str
    mode: str
    verdict: str  # finished, server, watch, prompt, editor, pager, slow
    seconds: float
    code: int | None = None
    detail: str = ""
    ports: list[int] = field(default_factory=list)
    output: str = ""


def _children(pid: int) -> list[int]:
    """All descendants of pid, using /proc (Linux) or ps."""
    found, frontier = [], [pid]
    if Path("/proc").is_dir():
        parents: dict[int, list[int]] = {}
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit():
                continue
            try:
                stat = (entry / "stat").read_text()
                ppid = int(stat.rsplit(")", 1)[1].split()[1])
            except (OSError, ValueError, IndexError):
                continue
            parents.setdefault(ppid, []).append(int(entry.name))
        while frontier:
            p = frontier.pop()
            for c in parents.get(p, []):
                found.append(c)
                frontier.append(c)
        return found
    try:
        out = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    parents = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 2:
            parents.setdefault(int(parts[1]), []).append(int(parts[0]))
    while frontier:
        p = frontier.pop()
        for c in parents.get(p, []):
            found.append(c)
            frontier.append(c)
    return found


def _name(pid: int) -> str:
    try:
        return Path(f"/proc/{pid}/comm").read_text().strip()
    except OSError:
        try:
            return subprocess.run(["ps", "-o", "comm=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
        except OSError:
            return ""


def _listening_ports(pids: list[int]) -> list[int]:
    """TCP ports in LISTEN state owned by these processes (Linux only)."""
    inodes: set[str] = set()
    for pid in pids:
        try:
            for fd in Path(f"/proc/{pid}/fd").iterdir():
                target = os.readlink(fd)
                if target.startswith("socket:["):
                    inodes.add(target[8:-1])
        except OSError:
            continue
    ports = set()
    for table in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            rows = Path(table).read_text().splitlines()[1:]
        except OSError:
            continue
        for row in rows:
            parts = row.split()
            if len(parts) > 9 and parts[3] == "0A" and parts[9] in inodes:
                ports.add(int(parts[1].rsplit(":", 1)[1], 16))
    return sorted(ports)


def _reading_stdin(pids: list[int]) -> bool:
    """True if a process in the tree is blocked reading from a terminal or pipe on fd 0."""
    for pid in pids:
        try:
            wchan = Path(f"/proc/{pid}/wchan").read_text()
            syscall = Path(f"/proc/{pid}/syscall").read_text().split()
        except OSError:
            continue
        # syscall 0 is read on x86_64, 63 on arm64; the first argument is the fd.
        if syscall and syscall[0] in ("0", "63") and len(syscall) > 1 and int(syscall[1], 16) == 0:
            return True
        if wchan in ("n_tty_read", "wait_woken") and syscall and syscall[0] in ("0", "63", "7", "23", "270", "73"):
            return True
    return False


def _cpu(pids: list[int]) -> int | None:
    total = 0
    for pid in pids:
        try:
            fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
            total += int(fields[11]) + int(fields[12])
        except (OSError, ValueError, IndexError):
            continue
    return total if Path("/proc").is_dir() else None


def idle(pids: list[int], wait: float = 0.5) -> bool:
    """No CPU time used by the whole tree for a moment: it is waiting on something."""
    before = _cpu(pids)
    if before is None:
        return True
    time.sleep(wait)
    return _cpu(pids) == before


def clean(text: str) -> str:
    return ANSI.sub("", text)


def last_line(text: str) -> str:
    lines = [line.strip() for line in clean(text).splitlines() if line.strip()]
    return lines[-1] if lines else ""


def judge(output: str, tree: list[int], quiet: float = 10.0, script: str = "") -> tuple[str, str, list[int]]:
    names = {_name(p) for p in tree}
    if names & EDITORS:
        return "editor", f"opened {sorted(names & EDITORS)[0]}", []
    if names & PAGERS:
        return "pager", f"opened {sorted(names & PAGERS)[0]}", []
    ports = _listening_ports(tree) if sys.platform.startswith("linux") else []
    text = clean(output)
    if ports or SERVER.search(text[-4000:]):
        where = f"port {', '.join(map(str, ports))}" if ports else "a server"
        return "server", f"serves on {where}", ports
    if WATCH.search(text[-4000:]):
        return "watch", "watches files and never exits", []
    if WATCH_FLAG.search(f" {script}"):
        return "watch", "runs in watch mode and never exits", []
    line = last_line(output)
    if line and quiet >= 1.0 and PROMPT.search(line) and (_reading_stdin(tree) or idle(tree)):
        return "prompt", f"waits for an answer: {line[:90]}", []
    if quiet >= 1.0 and _reading_stdin(tree):
        return "prompt", "waits for input" + (f": {line[:90]}" if line else ""), []
    return "slow", "still running, no sign of why", []


def probe(
    command: str,
    cwd: Path,
    mode: str = "pipe",
    timeout: float = 20,
    env: dict | None = None,
    script: str = "",
) -> Probe:
    """Run command; `script` is what it runs underneath (a package.json script body), used as a hint."""
    env = dict(env if env is not None else os.environ)
    env.setdefault("TERM", "xterm-256color" if mode == "tty" else "dumb")
    start = time.monotonic()
    if mode == "tty":
        import pty

        master, slave = pty.openpty()
        proc = subprocess.Popen(
            command,
            shell=True,
            cwd=cwd,
            env=env,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            start_new_session=True,
        )
        os.close(slave)
        reader = master
    else:
        r, w = os.pipe()  # stdin that stays open and silent
        proc = subprocess.Popen(
            command,
            shell=True,
            cwd=cwd,
            env=env,
            stdin=r,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        os.close(r)
        reader = proc.stdout.fileno()  # type: ignore[union-attr]
        master = w
    chunks: list[bytes] = []
    last_output = start
    deadline = start + timeout
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            break
        ready, _, _ = select.select([reader], [], [], min(left, 0.2))
        if ready:
            try:
                data = os.read(reader, 65536)
            except OSError:
                data = b""
            if data:
                chunks.append(data)
                last_output = time.monotonic()
                continue
        if proc.poll() is not None:
            # drain what is left
            while True:
                ready, _, _ = select.select([reader], [], [], 0.05)
                if not ready:
                    break
                try:
                    data = os.read(reader, 65536)
                except OSError:
                    break
                if not data:
                    break
                chunks.append(data)
            break
    output = b"".join(chunks).decode("utf-8", "replace")
    seconds = time.monotonic() - start
    if proc.poll() is not None:
        verdict = Probe(
            command,
            mode,
            "finished",
            seconds,
            proc.returncode,
            output=clean(output)[-4000:],
        )
    else:
        tree = [proc.pid, *_children(proc.pid)]
        kind, detail, ports = judge(
            output,
            tree,
            quiet=time.monotonic() - last_output,
            script=f"{command} {script}",
        )
        verdict = Probe(command, mode, kind, seconds, None, detail, ports, clean(output)[-4000:])
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
        for pid in tree:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
        proc.wait()
    for fd in {master}:
        try:
            os.close(fd)
        except OSError:
            pass
    if proc.stdout:
        proc.stdout.close()
    return verdict
