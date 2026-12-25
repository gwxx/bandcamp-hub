"""Export code-review diffs outside `.scratch/` for parallel Standards & Spec review.

Writes `review.diff` (full diff with leading `--stat`) and `review_prod.diff`
(production + tests + docs diff with leading `--stat`) into a temp/output directory so
parallel read-only reviewers can inspect hunks cleanly without touching `.scratch/`.

Usage:
    python scripts/export_review_diff.py <fixed-point> [--out-dir <dir>]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRATCH_ROOT = (REPO_ROOT / ".scratch").resolve()
PROD_DIFF_PATHS = ("app/", "tests/", "CONTEXT.md", "docs/", "README.md", "CHANGELOG.md")


def _run_git(args: list[str], cwd: Path = REPO_ROOT) -> str:
    res = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if res.returncode != 0:
        detail = (res.stderr or res.stdout or "").strip()
        raise RuntimeError(f"git {' '.join(args)} failed: {detail}")
    return res.stdout


def export_review_diffs(
    fixed_point: str,
    out_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
) -> dict[str, object]:
    """Export full and production-only diffs from `<fixed_point>...HEAD` outside `.scratch/`."""
    resolved_sha = _run_git(["rev-parse", "--verify", fixed_point], cwd=repo_root).strip()
    commits_raw = _run_git(["log", f"{fixed_point}..HEAD", "--oneline"], cwd=repo_root).strip()
    commits = [ln for ln in commits_raw.splitlines() if ln.strip()]

    full_stat = _run_git(["diff", "--stat", f"{fixed_point}...HEAD"], cwd=repo_root).rstrip()
    full_diff = _run_git(["diff", f"{fixed_point}...HEAD"], cwd=repo_root)
    if not full_diff.strip():
        raise ValueError(f"Diff between '{fixed_point}' ({resolved_sha[:8]}) and HEAD is empty.")

    prod_stat = _run_git(["diff", "--stat", f"{fixed_point}...HEAD", "--", *PROD_DIFF_PATHS], cwd=repo_root).rstrip()
    prod_diff = _run_git(["diff", f"{fixed_point}...HEAD", "--", *PROD_DIFF_PATHS], cwd=repo_root)

    target_dir = Path(out_dir).resolve() if out_dir is not None else Path(tempfile.mkdtemp(prefix="bchub-review-"))
    scratch_root = (repo_root / ".scratch").resolve()
    if target_dir == scratch_root or scratch_root in target_dir.parents:
        raise ValueError("Refusing to write non-markdown review diffs inside .scratch/; choose a temp or artifact scratch directory.")

    target_dir.mkdir(parents=True, exist_ok=True)
    full_path = target_dir / "review.diff"
    prod_path = target_dir / "review_prod.diff"

    full_content = f"{full_stat}\n\n{full_diff}"
    prod_content = f"{prod_stat}\n\n{prod_diff}" if prod_diff.strip() else ""
    full_path.write_text(full_content, encoding="utf-8", newline="\n")
    prod_path.write_text(prod_content, encoding="utf-8", newline="\n")

    return {
        "fixed_point": fixed_point,
        "resolved_sha": resolved_sha,
        "commits": commits,
        "review_diff_path": str(full_path),
        "review_prod_diff_path": str(prod_path),
        "full_lines": full_content.count("\n"),
        "prod_lines": prod_content.count("\n"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export code-review diffs safely outside .scratch/.")
    parser.add_argument("fixed_point", help="Base git ref (commit SHA, branch, tag, or HEAD~N)")
    parser.add_argument("--out-dir", type=Path, default=None, help="Output directory (defaults to a fresh system temp dir)")
    args = parser.parse_args(argv)

    try:
        info = export_review_diffs(args.fixed_point, out_dir=args.out_dir)
    except (RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Base: {info['fixed_point']} ({info['resolved_sha'][:8]})")
    print(f"Commits ({len(info['commits'])}):")
    for c in info["commits"]:
        print(f"  {c}")
    print(f"Full diff ({info['full_lines']} lines): {info['review_diff_path']}")
    print(f"Prod diff ({info['prod_lines']} lines): {info['review_prod_diff_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
