# AGENTS.md

This file defines the project instructions and agent skill configuration for Bandcamp Hub.

## Verification & Standards

- **Tests**: `.\.venv\Scripts\python.exe -m unittest discover -s tests` (runs Python API + Node.js player harness tests; during TDD loops run targeted test files — `.git/hooks/pre-commit` automatically runs the full suite, syntax checks, and staged hygiene on commit)
- **Repo hygiene**: `.\.venv\Scripts\python.exe scripts\check_repo_hygiene.py` (enforced by `.git/hooks/pre-commit` and `.github/workflows/ci.yml`)
- **Review standards**: `CODING_STANDARDS.md` (read during code review)
- **Frontend navigation**: `app/templates/index.html` uses `// === [SECTION N]` anchors indexed in its top `HTML Markup Map` and `Section Map`; `tests/js_player_harness.js` lists all supported actions and browser-stub contracts in its header comment.
- **User-facing docs**: When changing UI controls, labels, shortcuts, or CSV fields, sync `README.md`, `CHANGELOG.md`, `docs/UPGRADE.md`, and `#help-modal` in `app/templates/index.html`.

## Agent skills

### Issue tracker

Issues and specs live as local markdown files under `.scratch/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Standard 5-role triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`CONTEXT.md` and `docs/adr/` at repo root). See `docs/agents/domain.md`.
