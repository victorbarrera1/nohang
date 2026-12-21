import sys

import pytest

from nohang.fixes import candidates, find_fix
from nohang.probe import Probe, probe

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX only")


def test_candidates():
    names = [f.shell() for f in candidates(Probe("npm init", "pipe", "prompt", 1))]
    assert names[0] == "npm init -y" and "CI=1 npm init" in names
    names = [f.shell() for f in candidates(Probe("npm test", "pipe", "watch", 1), body="vitest")]
    assert names[0] == "npm test -- --run"
    names = [f.shell() for f in candidates(Probe("npm run test:watch", "pipe", "watch", 1), body="node --test --watch")]
    assert "npm exec -- node --test" in names
    names = [f.shell() for f in candidates(Probe("git log", "tty", "pager", 1))]
    assert names[0] == "git --no-pager log"
    assert candidates(Probe("x", "pipe", "server", 1)) == []


def test_ci_fix_is_verified(tmp_path):
    script = tmp_path / "w.py"
    script.write_text(
        "import os, time\nprint('Watching for file changes...', flush=True)\n"
        "if not os.environ.get('CI'):\n    time.sleep(30)\n"
    )
    p = probe(f"{sys.executable} {script}", tmp_path, timeout=3)
    assert p.verdict == "watch"
    fix = find_fix(p, tmp_path, timeout=3)
    assert fix and fix.verified and fix.env == {"CI": "1"}


def test_editor_fix(tmp_path, fakebin, monkeypatch):
    for var in ("GIT_EDITOR", "EDITOR", "VISUAL"):
        monkeypatch.delenv(var, raising=False)
    fakebin("vim", "sleep 30")
    fakebin("commit-tool", '[ "$GIT_EDITOR" = true ] && exit 0\nexec vim msg')
    p = probe("commit-tool", tmp_path, "tty", timeout=3)
    assert p.verdict == "editor"
    fix = find_fix(p, tmp_path, timeout=3)
    assert fix and fix.verified and fix.env["GIT_EDITOR"] == "true"


def test_blind_yes_is_never_run(tmp_path):
    p = Probe(f"{sys.executable} -c \"input('Delete everything? ')\"", "pipe", "prompt", 1)
    fix = find_fix(p, tmp_path, timeout=2)
    assert fix and fix.command.startswith("yes | ") and not fix.verified
