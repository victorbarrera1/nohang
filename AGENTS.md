# Notes for coding agents

- Python 3.10+, standard library only. No runtime dependencies.
- Run the tests with `python -m pytest -q` (about 40 seconds: each test waits for a short time limit). POSIX only.
- Lint with `ruff check src tests scripts` and `ruff format --check src tests scripts`.
- Branches: work on `feature/<name>` from `develop`. Commit messages: `type(scope): description`.
- nohang has no package scripts of its own, so `nohang` on this repo reports nothing to check.
