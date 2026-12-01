# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working
with code in this repository.

## Project Overview

LeRobot agent for the Universal Robots UR7e arm. The codebase is not yet
populated; extend this section with hardware setup, run commands, and
architecture notes as they are established.

## Environment

This project runs inside a **Docker container** with
[Claude Code](https://claude.ai/code) as the primary development tool.

| Item     | Detail                                |
|----------|---------------------------------------|
| Runtime  | Docker container (`--privileged`)     |
| OS       | Ubuntu 24.04 (Noble)                  |
| Dev tool | Claude Code (CLI / VS Code extension) |

## Verification Photos

Every photo taken during development and verification (camera checks,
before/after frames of hardware runs) is kept on GitHub under
`docs/verification/<date>_<item>/`, where the item is the spec test
number (e.g. `A03`) or a short description. Verification scripts write
their evidence frames there directly, not only to `/tmp` or a
gitignored output folder. Add a row to `docs/verification/README.md`
with what was run and the measured result. The repository is public:
look at every photo before committing it and leave out any that show
people, readable credentials or screens.

## Common Conventions

This project follows the shared CommonClaude ruleset
(<https://github.com/coport-uni/CommonClaude>), vendored as
`CommonCLAUDE.md` and imported below. Rules written in this file take
precedence over it (CommonCLAUDE.md §1 Rule Priority).

@CommonCLAUDE.md

## Automated Enforcement (Hooks)

Configured in `.claude/settings.json`; scripts live in `.claude/hooks/`.

| Hook script                  | Event                   | Behavior |
|------------------------------|-------------------------|----------|
| `pre-write-guard.sh`         | PreToolUse (Write/Edit) | Blocks `debug_*`, `scratch_*`, `tmp_*`, `experiment_*` files in `tests/` |
| `pre-bash-secret-scan.sh`    | PreToolUse (Bash)       | Blocks commands containing secret literals |
| `pre-read-env-guard.sh`      | PreToolUse (Read)       | Blocks reading `.env`, `*.key`, `*.pem` |
| `post-write-lint.sh`         | PostToolUse (Write/Edit)| Runs `ruff check` and `ruff format --check` on `.py` files |
| `post-write-debug-remind.sh` | PostToolUse (Write/Edit)| Reminds to update `claude_test/README.md` |
| Stop prompt hook             | Stop                    | Checks ToDo.md entry, GitHub issue, ruff, claude_test index |

Ruff settings live in `ruff.toml` (80 columns, 4-space indent).
