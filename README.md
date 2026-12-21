# nohang

**Your coding agent ran `npm run test:watch`, and now it is waiting for a command that will never return. Or it ran a setup script that asks `Create one now? (y/N)` and nobody is there to answer.**

nohang runs your project's commands the way an agent does (no keyboard, often no terminal) and finds the ones that never come back: prompts, editors, pagers, watch mode and servers. For each one it tries a version that returns, checks that it really does, and writes the result into `AGENTS.md`.

[![ci](https://github.com/victorbarrera1/nohang/actions/workflows/ci.yml/badge.svg)](https://github.com/victorbarrera1/nohang/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)

![nohang checking a Node project's scripts, finding a watch mode, a server and a question, and writing the safe commands into AGENTS.md](docs/demo.gif)

```bash
uvx --from git+https://github.com/victorbarrera1/nohang nohang
```

Run it at the root of a project. It reads `package.json` scripts, `Makefile` targets and `justfile` recipes, or the commands you pass after `--`. Standard library only.

## Why

Interactive commands are the classic way to stall an agent: the call blocks, the agent waits for a time-out, and the turn is gone. Coding agents now run in two kinds of shells, and both have the problem:

- **No terminal, open input.** A command that reads a line waits forever. A command that checks for a terminal may skip its question, or may not.
- **A pseudo-terminal, nobody typing.** Tools behave as they would for a person: `vitest` and `jest` start in watch mode, `npx` asks `Ok to proceed? (y)`, `git commit` opens `vi`, `git log` opens a pager.

Agent harnesses add their own time-outs, so a hang usually ends. But the agent learns nothing from it, tries again, and you pay for the wait. The fix is one line in `AGENTS.md`, if you know which commands need it. nohang finds out.

## What it finds

| Verdict | How it knows | What it suggests |
|---|---|---|
| ? **waits for an answer** | the last line looks like a question and the process sits idle reading input | `-y` / `--yes` variants, `CI=1`, or `yes \| cmd` as a last resort (never run, only suggested) |
| ✎ **opens an editor** | `vi`, `nano`, `code`... appears in the process tree | `GIT_EDITOR=true EDITOR=true` |
| ≡ **opens a pager** | `less` or `more` appears in the process tree | `git --no-pager`, `PAGER=cat` |
| ↻ **watch mode** | "Watching for file changes" and friends, or `--watch` in the script | the script without `--watch`, `vitest --run`, `jest --watchAll=false`, `CI=1` |
| ◉ **server** | the process tree listens on a TCP port (Linux), or prints "listening on" | run it in the background and wait for the port |
| … **still running** | none of the above after the time limit | give the agent a longer time-out or a faster command |

Every suggestion except `yes |` is **run again in the same way before it is shown**, and marked `checked` when it returned.

## Usage

```bash
nohang                              # the project's own commands, no terminal
nohang --tty                        # the same with a pseudo-terminal (some agents use one)
nohang --timeout 60                 # how long a command may take (default 20s)
nohang --only dev --only test:e2e   # just these
nohang -- 'npm init' 'git commit'   # any commands
nohang --write AGENTS.md            # add or update a "Running commands (for agents)" section
nohang --format markdown            # print that section
nohang --format json
```

Exit codes: `0` nothing waits for input, `1` at least one command would leave an agent waiting, `2` nothing to check.

### Commands it won't run on its own

nohang runs your commands for real, in your project folder. It only runs names that look like checks, builds or servers (`test`, `lint`, `build`, `dev`, `start`, `watch`, `typecheck`...). Anything that looks like it could **publish, deploy or delete** (`deploy`, `release`, `migrate`, `seed`, `clean`, `git push`, `npm publish`...), anything that **rewrites files** (`format`, `fix`, `-u`), and any name it doesn't recognise is listed as skipped. Use `--only NAME` to run one of them on purpose, or `--all` if you know what is in there.

### The AGENTS.md section

`--write AGENTS.md` keeps everything else in the file and replaces only the block between `<!-- nohang:start -->` and `<!-- nohang:end -->`, so you can re-run it when scripts change:

```markdown
## Running commands (for agents)

These return on their own:

- `npm test` (about 1s)

Run these differently:

- `npm run test:watch` watches files and never exits. Use `npm exec -- node --test` instead.
- `npm run dev` is a server on port 5173: start it in the background and check the port.
- `npm run check:env` waits for an answer. Use `CI=1 npm run check:env` instead.
```

## Limits

- Linux gives the best answers (process tree, listening ports, what a process is blocked on, from `/proc`). On macOS it falls back to process names and output; that path has not been tested on a Mac yet. Windows is not supported.
- It judges by the time limit. A slow command that would have finished is reported as "still running", never as a hang.
- Commands run in your folder with your environment. Read the list of skipped commands before using `--all`.

## Related tools

- [clonecheck](https://github.com/victorbarrera1/clonecheck) checks that your setup steps work on a fresh clone.
- [sandtest](https://github.com/victorbarrera1/sandtest) checks that your tests pass under an agent sandbox's conditions.

## Contributing

A command that nohang judged wrong, with its output, is the most useful report. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
