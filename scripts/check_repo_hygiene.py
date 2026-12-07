"""Deterministic repository hygiene check for Bandcamp Hub.

Checks mechanical rules that should never rely on human or agent memory:
1. `.scratch/` contains only markdown files organized under feature directories.
2. Issue tickets under `.scratch/*/issues/*.md` use documented Status values
   from `docs/agents/triage-labels.md` or wayfinder states (`claimed`, `resolved`).
3. `tests/js_player_harness.js` `CLICK_BY_ID_ACTIONS` target real `id="..."`
   elements in `app/templates/index.html`, and every supported action is
   indexed in the harness header comment.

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
INDEX_HTML_PATH = REPO_ROOT / "app" / "templates" / "index.html"
HARNESS_JS_PATH = REPO_ROOT / "tests" / "js_player_harness.js"
HARNESS_TRIGGER_PATHS = {
    INDEX_HTML_PATH.resolve(),
    HARNESS_JS_PATH.resolve(),
    Path(__file__).resolve(),
}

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


def check_harness_hygiene() -> list[str]:
    if not HARNESS_JS_PATH.exists() or not INDEX_HTML_PATH.exists():
        return []

    harness_text = HARNESS_JS_PATH.read_text(encoding="utf-8", errors="replace")
    html_text = INDEX_HTML_PATH.read_text(encoding="utf-8", errors="replace")
    errors: list[str] = []

    # 1. Extract leading header comment block (before first non-comment line)
    header_lines: list[str] = []
    for line in harness_text.splitlines():
        if line.lstrip().startswith("//"):
            header_lines.append(line)
        else:
            break
    header_block = "\n".join(header_lines)

    # 2. Validate CLICK_BY_ID_ACTIONS targets exist in app/templates/index.html
    declared_actions: set[str] = set()
    click_block = re.search(r"const\s+CLICK_BY_ID_ACTIONS\s*=\s*\{([\s\S]*?)\};", harness_text)
    if click_block:
        html_ids = set(re.findall(r'\bid=["\']([^"\']+)["\']', html_text))
        for action_name, target_id in re.findall(r"([a-zA-Z0-9_]+)\s*:\s*['\"]([^'\"]+)['\"]", click_block.group(1)):
            declared_actions.add(action_name)
            if target_id not in html_ids:
                errors.append(
                    f"tests/js_player_harness.js: CLICK_BY_ID_ACTIONS['{action_name}'] references "
                    f"missing DOM id '{target_id}' in app/templates/index.html"
                )

    # 3. Collect explicit act === '...' handlers and confirm every action is indexed in header
    for action_name in re.findall(r"act\s*===\s*['\"]([a-zA-Z0-9_]+)['\"]", harness_text):
        declared_actions.add(action_name)

    for action_name in sorted(declared_actions):
        if not re.search(rf"\b{re.escape(action_name)}\b", header_block):
            errors.append(
                f"tests/js_player_harness.js: action '{action_name}' is not listed in the header 'Supported actions' comment"
            )

    return errors


def main() -> int:
    staged_only = "--staged" in sys.argv[1:]
    files = collect_target_files(staged_only=staged_only)
    errors = check_files(files)
    should_check_harness = (not staged_only) or any(p.resolve() in HARNESS_TRIGGER_PATHS for p in files)
    if should_check_harness:
        errors.extend(check_harness_hygiene())
    if errors:
        print("Repo hygiene check failed:")
        for err in errors:
            print(f"  - {err}")
        return 1
    scope = "staged files" if staged_only else ".scratch/ + harness"
    print(f"Repo hygiene check passed ({scope}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
