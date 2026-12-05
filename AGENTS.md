# AGENTS.md

This file defines the project instructions and agent skill configuration for Bandcamp Hub.

## Verification & Standards

- **Tests**: `.\.venv\Scripts\python.exe -m unittest discover -s tests` (runs Python API + Node.js player harness tests)
- **Repo hygiene**: `.\.venv\Scripts\python.exe scripts\check_repo_hygiene.py` (enforced by `.git/hooks/pre-commit` and `.github/workflows/ci.yml`)
- **Review standards**: `CODING_STANDARDS.md` (read during code review)

## Agent skills

### Issue tracker

Issues and specs live as local markdown files under `.scratch/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Standard 5-role triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`CONTEXT.md` and `docs/adr/` at repo root). See `docs/agents/domain.md`.
