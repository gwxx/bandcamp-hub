"""Deterministic repository hygiene check for Bandcamp Hub.

Checks mechanical rules that should never rely on human or agent memory:
1. `.scratch/` contains only markdown files organized under feature directories.
2. Issue tickets under `.scratch/*/issues/*.md` use documented Status values
   from `docs/agents/triage-labels.md` or wayfinder states (`claimed`, `resolved`).

Usage:
    python scripts/check_repo_hygiene.py            # Check all tracked/present files
    python scripts/check_repo_hygiene.py --staged   # Check only git-staged files
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRATCH_ROOT = REPO_ROOT / ".scratch"

VALID_STATUSES = {
    "needs-triage",
    "needs-info",
    "ready-for-agent",
    "ready-for-human",
    "wontfix",
    "claimed",
    "resolved",
}

STATUS_LINE_RE = re.compile(r"^(?:\*\*)?Status:(?:\*\*)?\s*`?([a-zA-Z0-9_-]+)`?", re.IGNORECASE)


def get_staged_paths() -> list[Path]:
    result = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return [REPO_ROOT / line.strip() for line in result.stdout.splitlines() if line.strip()]


def collect_target_files(staged_only: bool) -> list[Path]:
    if staged_only:
        return [p for p in get_staged_paths() if p.exists()]
    if not SCRATCH_ROOT.exists():
        return []
    return [p for p in SCRATCH_ROOT.rglob("*") if p.is_file()]


def check_files(files: list[Path]) -> list[str]:
    errors: list[str] = []
    for path in files:
        try:
            rel = path.relative_to(SCRATCH_ROOT)
        except ValueError:
            continue

        if path.suffix.lower() != ".md":
            errors.append(
                f"{path.relative_to(REPO_ROOT)}: non-markdown file in .scratch/ "
                "(only feature specs/issues .md files belong under .scratch/)"
            )
            continue

        if len(rel.parts) == 1:
            errors.append(
                f"{path.relative_to(REPO_ROOT)}: loose file at .scratch/ root "
                "(place under .scratch/<feature-slug>/)"
            )
            continue

        if len(rel.parts) >= 3 and rel.parts[1] == "issues":
            text = path.read_text(encoding="utf-8", errors="replace")
            for lineno, line in enumerate(text.splitlines()[:25], start=1):
                match = STATUS_LINE_RE.match(line.strip())
                if match:
                    status_val = match.group(1).lower()
                    if status_val not in VALID_STATUSES:
                        errors.append(
                            f"{path.relative_to(REPO_ROOT)}:{lineno}: invalid Status '{match.group(1)}' "
                            f"(expected one of: {', '.join(sorted(VALID_STATUSES))})"
                        )
                    break
    return errors


def main() -> int:
    staged_only = "--staged" in sys.argv[1:]
    files = collect_target_files(staged_only=staged_only)
    errors = check_files(files)
    if errors:
        print("Repo hygiene check failed:")
        for err in errors:
            print(f"  - {err}")
        return 1
    scope = "staged files" if staged_only else ".scratch/"
    print(f"Repo hygiene check passed ({scope}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
