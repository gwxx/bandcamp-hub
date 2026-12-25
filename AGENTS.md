# AGENTS.md

This file defines the project instructions and agent skill configuration for Bandcamp Hub.

## Verification & Standards

- **Tests**: `.\.venv\Scripts\python.exe -m unittest discover -s tests` (runs Python API + Node.js player harness tests; during TDD loops and before `git commit`, run only targeted test files + `scripts\check_repo_hygiene.py`, letting `.git/hooks/pre-commit` run the full suite once instead of duplicating it; for multi-ticket features, commit per 1–2 vertical slices to keep review diffs tight)
- **Repo hygiene**: `.\.venv\Scripts\python.exe scripts\check_repo_hygiene.py` (enforced by `.git/hooks/pre-commit` and `.github/workflows/ci.yml`)
- **Review standards**: `CODING_STANDARDS.md` (read during code review)
- **Codebase navigation maps**: `app/templates/index.html` top `HTML Markup Map` & `Section Map` (`// === [SECTION N]`), `app/routers/api.py` top `API Response Shapes`, `tests/js_player_harness.js` header (`Supported actions`, `State keys`, and `Browser-stub contracts`; `DeckHarnessSession` supports `with`), `app/static/audio_analyzer_worker.js` (shared Essentia/JS audio analyzer worker), **Mobile Companion** (`app/templates/mobile.html`, `app/static/mobile.css`, `app/static/mobile_core.js`, `app/static/mobile.js`, `app/static/mobile-sw.js`, `tests/js_mobile_harness.js`, `tests/test_mobile_companion_behavior.py`), and `scripts/export_review_diff.py` (review diff exporter).
- **User-facing docs**: When changing UI controls, labels, shortcuts, or CSV fields, sync `README.md`, `CHANGELOG.md`, `docs/UPGRADE.md`, and `#help-modal` in `app/templates/index.html` (**Desktop Studio** controls only).

## Agent skills

### Issue tracker

Issues and specs live as local markdown files under `.scratch/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Standard 5-role triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`CONTEXT.md` and `docs/adr/` at repo root). See `docs/agents/domain.md`.
