import json
import sys

import pytest

from nohang.cli import main
from nohang.report import END, START, write_section

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX only")


def test_write_section_inserts_then_replaces(tmp_path):
    path = tmp_path / "AGENTS.md"
    path.write_text("# Notes\n\nKeep this.\n")
    assert write_section(path, f"{START}\none\n{END}\n") == "added"
    assert write_section(path, f"{START}\ntwo\n{END}\n") == "updated"
    text = path.read_text()
    assert text.count(START) == 1 and "two" in text and "one" not in text and "Keep this." in text


def test_cli_with_commands(tmp_path, capsys):
    prompt = f"{sys.executable} -c \"input('Name: ')\""
    assert (
        main(
            [
                "-C",
                str(tmp_path),
                "--timeout",
                "3",
                "--no-fix",
                "--format",
                "json",
                "--",
                "echo ok",
                prompt,
            ]
        )
        == 1
    )
    data = json.loads(capsys.readouterr().out)["commands"]
    assert [c["verdict"] for c in data] == ["finished", "prompt"]


def test_cli_project_and_write(tmp_path, capsys):
    (tmp_path / "Makefile").write_text("test:\n\techo tests pass\ndeploy:\n\techo nope\n")
    target = tmp_path / "AGENTS.md"
    assert main(["-C", str(tmp_path), "--timeout", "5", "--write", str(target)]) == 0
    out = capsys.readouterr().out
    assert "make test" in out and "skipped: might publish" in out
    assert "`make test` (about 1s)" in target.read_text()
    assert main(["-C", str(tmp_path), "--only", "deploy", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["commands"][0]["verdict"] == "finished"


def test_cli_nothing_to_check(tmp_path):
    assert main(["-C", str(tmp_path)]) == 2
