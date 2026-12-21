# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-21

### Added

- Finds commands in `package.json` scripts (npm, pnpm, yarn, bun), `Makefile` targets and `justfile` recipes, or takes them as arguments.
- Runs each command with no terminal and an open, silent input, or with a pseudo-terminal (`--tty`), under a time limit.
- Verdicts for commands that don't return: waits for an answer, opens an editor, opens a pager, watch mode, server (with its port on Linux), still running.
- Suggested alternatives (`-y`, `--yes`, `CI=1`, scripts without `--watch`, `GIT_EDITOR=true`, `--no-pager`), each run again and marked `checked` when it returns.
- Skips commands that may publish, deploy, delete or rewrite files unless named with `--only` or allowed with `--all`.
- Text, Markdown and JSON output; `--write` keeps a marked section of `AGENTS.md` up to date.
