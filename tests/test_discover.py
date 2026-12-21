import json

from nohang.discover import classify, discover


def test_package_json(tmp_path):
    scripts = {
        "test": "vitest",
        "pretest": "echo before",
        "dev": "vite",
        "build": "tsc -p .",
        "deploy": "wrangler deploy",
        "lint:fix": "eslint . --fix",
        "postinstall": "patch-package",
        "release-notes": "node notes.js",
        "weird": "node weird.js",
    }
    (tmp_path / "package.json").write_text(json.dumps({"scripts": scripts}))
    (tmp_path / "pnpm-lock.yaml").write_text("")
    found = {c.name: c.safety for c in discover(tmp_path)}
    assert found == {
        "pnpm test": "safe",
        "pnpm run dev": "safe",
        "pnpm run build": "safe",
        "pnpm run deploy": "danger",
        "pnpm run lint:fix": "writes",
        "pnpm run release-notes": "danger",
        "pnpm run weird": "unknown",
    }


def test_makefile_and_justfile(tmp_path):
    (tmp_path / "Makefile").write_text(
        ".PHONY: test\nVAR := 1\ntest:\n\tpytest -q\nserve: build\n\tpython -m http.server\n%.o: %.c\n\tcc $<\n"
        "clean:\n\trm -rf build\n"
    )
    (tmp_path / "justfile").write_text(
        "default:\n  just --list\n\ncheck:\n  ruff check .\n\nbump version:\n  echo {{version}}\n"
    )
    found = {c.name: c.safety for c in discover(tmp_path)}
    assert found == {
        "make test": "safe",
        "make serve": "safe",
        "make clean": "danger",
        "just default": "unknown",
        "just check": "safe",
    }


def test_classify_reads_the_body():
    assert classify("ship", "npm publish") == "danger"
    assert classify("test", "jest -u") == "writes"
    assert classify("dev", "next dev") == "safe"
