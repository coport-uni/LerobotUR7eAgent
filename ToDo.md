# ToDo

## chore/claude-harness — Apply CommonClaude harness and hooks

### Background
User request (2026-12-01): apply the harness (CLAUDE.md rules) and hooks
from https://github.com/coport-uni/CommonClaude (`main`, Python) to this
repository. Layout mirrors LinearMotorController: project `CLAUDE.md`
plus vendored `CommonCLAUDE.md`.

### Tasks
- [x] Vendor CommonClaude `CLAUDE.md` as `CommonCLAUDE.md`
- [x] Write project `CLAUDE.md` that imports `CommonCLAUDE.md`
- [x] Copy `.claude/settings.json` and the five hook scripts
- [x] Add `ruff.toml` (80 columns, 4-space indent)
- [x] Add `.gitignore` from CommonCLAUDE.md §13.1
- [x] Create `claude_test/README.md` index
- [x] Verify each hook with sample tool-call payloads
- [x] Create public GitHub repository and add `origin` remote
- [x] GitHub issue — https://github.com/coport-uni/LerobotUR7eAgent/issues/1
- [ ] Commit on `chore/claude-harness`, push, and open a PR — pending
      user approval

## chore/claude-harness — Add CommonClaude as a git submodule

### Background
User request (2026-12-01): add CommonClaude under `external/` as a git
submodule so upstream rule and hook updates can be pulled.

### Tasks
- [x] `git submodule add` CommonClaude at `external/CommonClaude`
      (pinned to `main` @ 4390147)
- [x] GitHub issue update — progress noted on #1
- [ ] Commit, push, and open a PR — pending user approval
