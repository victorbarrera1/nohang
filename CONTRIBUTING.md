# Contributing to nohang

Thanks for helping. The most useful contribution is a **command nohang judged wrong**: a hang it missed, a command it blamed wrongly, or a suggested fix that didn't work. Open an issue with the command, the mode (`--tty` or not) and the output of `nohang --format json`.

## Set up

```bash
git clone https://github.com/victorbarrera1/nohang
cd nohang
python -m venv .venv && . .venv/bin/activate
pip install -e . pytest ruff
python -m pytest -q
```

The tests start real processes (a prompt, a fake editor, a small server) and need a POSIX system; they skip themselves on Windows. They take about 40 seconds because each one waits for a short time limit.

## Branches

The project uses git flow:

- `main` holds released versions only, each with a tag (`v0.1.0`).
- `develop` is where work comes together.
- Start new work on `feature/<short-name>` from `develop`, and open the pull request against `develop`.
- Bug fixes for a release go on `fix/<short-name>`.
- Releases are cut on `release/<version>`, merged into `main` and tagged, then merged back into `develop`.

Merges use `git merge --no-ff` so each feature stays visible in the history.

## Commits

Small commits, one topic each, in the form `type(scope): description`. Types: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`. Keep each commit green: tests and `ruff check` pass.

## Rules for the code

- No runtime dependencies. Standard library only, Python 3.10+.
- Never run a command that may publish, deploy, delete or rewrite files unless the user named it or passed `--all`.
- Never run `yes | cmd`: suggest it, but answering questions blindly is the user's call.
- A suggested fix is marked `checked` only if it was run and returned.

## Before you open a pull request

```bash
ruff format src tests scripts
ruff check src tests scripts
python -m pytest -q
```

If you change the output, regenerate the demo with `pip install pillow && python scripts/demo_gif.py`.
