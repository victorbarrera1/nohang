import sys

import pytest

from nohang.probe import probe

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX only")
PY = sys.executable


def test_finished(tmp_path):
    p = probe("echo hi", tmp_path, timeout=5)
    assert p.verdict == "finished" and p.code == 0 and "hi" in p.output


def test_prompt_in_both_modes(tmp_path):
    for mode in ("pipe", "tty"):
        p = probe(
            f"{PY} -c \"input('Overwrite existing config? (y/N) ')\"",
            tmp_path,
            mode,
            timeout=3,
        )
        assert p.verdict == "prompt", mode
        assert "Overwrite existing config" in p.detail


def test_watch(tmp_path):
    code = "import time; print('Watching for file changes...', flush=True); time.sleep(30)"
    assert probe(f'{PY} -c "{code}"', tmp_path, timeout=3).verdict == "watch"


def test_server_port(tmp_path):
    code = "import socket,time; s=socket.socket(); s.bind(('127.0.0.1',0)); s.listen(); time.sleep(30)"
    p = probe(f'{PY} -c "{code}"', tmp_path, timeout=3)
    if sys.platform.startswith("linux"):
        assert p.verdict == "server" and p.ports
    code = "import time; print('Server listening on http://localhost:3000', flush=True); time.sleep(30)"
    assert probe(f'{PY} -c "{code}"', tmp_path, timeout=3).verdict == "server"


def test_editor_and_pager(tmp_path, fakebin):
    fakebin("vim", "sleep 30")
    fakebin("less", "sleep 30")
    assert probe("vim notes.txt", tmp_path, "tty", timeout=3).verdict == "editor"
    assert probe("echo x | less", tmp_path, "tty", timeout=3).verdict == "pager"


def test_busy_output_is_not_a_prompt(tmp_path):
    code = "import time\nwhile True:\n    print('Compiling:', flush=True); time.sleep(0.1)"
    p = probe(f'{PY} -c "{code}"', tmp_path, timeout=3)
    assert p.verdict == "slow"


def test_watch_flag_in_the_script(tmp_path):
    p = probe("sleep 30", tmp_path, timeout=2, script="node --test --watch")
    assert p.verdict == "watch"
