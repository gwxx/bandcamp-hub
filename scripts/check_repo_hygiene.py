"""Deterministic repository hygiene check for Bandcamp Hub.

Checks mechanical rules that should never rely on human or agent memory:
1. `.scratch/` contains only markdown files organized under feature directories.
2. Issue tickets under `.scratch/*/issues/*.md` use documented Status values
   from `docs/agents/triage-labels.md` or wayfinder states (`claimed`, `resolved`).
3. `tests/js_player_harness.js` `*_BY_ID_ACTIONS` maps target real `id="..."`
   elements in `app/templates/index.html`, every supported action is indexed
   in the harness header comment, and every declared action is exercised in
   `tests/test_*.py`.
4. `app/templates/index.html` `HTML Markup Map` DOM ids exist in markup and
   top `Section Map` entries match inline `// === [SECTION N] ... ===` anchors
   in exact number, order, and title.
5. Live code and active docs never reference deleted or missing `ADR NNNN`
   records outside `docs/adr/` and `.scratch/`.
6. Inline `<script>` blocks in `app/templates/index.html` pass `node --check`.

Usage:
    python scripts/check_repo_hygiene.py            # Check all tracked/present files
    python scripts/check_repo_hygiene.py --staged   # Check only git-staged files
"""

from __future__ import annotations

import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRATCH_ROOT = REPO_ROOT / ".scratch"
ADR_ROOT = REPO_ROOT / "docs" / "adr"
INDEX_HTML_PATH = REPO_ROOT / "app" / "templates" / "index.html"
HARNESS_JS_PATH = REPO_ROOT / "tests" / "js_player_harness.js"
HARNESS_TRIGGER_PATHS = {
    INDEX_HTML_PATH.resolve(),
    HARNESS_JS_PATH.resolve(),
    Path(__file__).resolve(),
}
INLINE_SCRIPT_TRIGGER_PATHS = {
    INDEX_HTML_PATH.resolve(),
    Path(__file__).resolve(),
}
ADR_FILE_RE = re.compile(r"^(\d{4})-[a-zA-Z0-9_-]+\.md$")
ADR_REF_NUM_RE = re.compile(r"\bADR[- ]?(\d{4})\b")
ADR_REF_PATH_RE = re.compile(r"docs/adr/(\d{4}-[a-zA-Z0-9_-]+\.md)")
MD_IMAGE_LINK_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
INLINE_SCRIPT_RE = re.compile(r"<script(?P<attrs>[^>]*)>(?P<body>[\s\S]*?)</script>", re.IGNORECASE)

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

    # 2. Validate all *_BY_ID_ACTIONS map targets exist in app/templates/index.html
    declared_actions: set[str] = set()
    html_ids = set(re.findall(r'\bid=["\']([^"\']+)["\']', html_text))
    for map_match in re.finditer(r"const\s+([A-Z0-9_]+_BY_ID_ACTIONS)\s*=\s*\{([\s\S]*?)\};", harness_text):
        map_name, map_body = map_match.group(1), map_match.group(2)
        for action_name, target_id in re.findall(r"([a-zA-Z0-9_]+)\s*:\s*['\"]([^'\"]+)['\"]", map_body):
            declared_actions.add(action_name)
            if target_id not in html_ids:
                errors.append(
                    f"tests/js_player_harness.js: {map_name}['{action_name}'] references "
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

    # 4. Verify every declared harness action is exercised by at least one test file
    tests_dir = REPO_ROOT / "tests"
    if tests_dir.exists():
        tests_corpus = "\n".join(
            p.read_text(encoding="utf-8", errors="replace")
            for p in sorted(tests_dir.glob("test_*.py"))
            if p.is_file()
        )
        for action_name in sorted(declared_actions):
            if not re.search(rf"\b{re.escape(action_name)}\b", tests_corpus):
                errors.append(
                    f"tests/js_player_harness.js: action '{action_name}' is never exercised in tests/test_*.py "
                    "(add a test or remove dead action)"
                )

    return errors


def check_index_section_anchors() -> list[str]:
    """Verify index.html HTML Markup Map IDs and Section Map <-> inline // === [SECTION N] anchors stay in lockstep."""
    if not INDEX_HTML_PATH.exists():
        return []

    html_text = INDEX_HTML_PATH.read_text(encoding="utf-8", errors="replace")
    errors: list[str] = []

    html_ids = set(re.findall(r'\bid=["\']([^"\']+)["\']', html_text))

    # 1. Verify DOM IDs listed in HTML Markup Map exist in index.html
    markup_map_match = re.search(r"HTML Markup Map[^\n]*\n([\s\S]*?)Section Map", html_text)
    if not markup_map_match:
        errors.append("app/templates/index.html: missing 'HTML Markup Map' header block")
    else:
        for dom_id in sorted(set(re.findall(r"#([a-zA-Z0-9_-]+)", markup_map_match.group(1)))):
            if dom_id not in html_ids:
                errors.append(
                    f"app/templates/index.html: HTML Markup Map references missing DOM id '#{dom_id}'"
                )

    # 2. Parse Section Map entries vs inline // === [SECTION N] <Title> === anchors
    section_map_match = re.search(r"Section Map[^\n]*\n([\s\S]*?)-->", html_text)
    if not section_map_match:
        errors.append("app/templates/index.html: missing 'Section Map' header block")
        return errors

    map_entries: list[tuple[int, str]] = []
    for raw_line in section_map_match.group(1).splitlines():
        m = re.match(r"^\s*\[SECTION\s+(\d+)\]\s+(.+?)\s*$", raw_line)
        if m:
            map_entries.append((int(m.group(1)), m.group(2).strip()))

    inline_entries: list[tuple[int, str, int]] = []
    for lineno, raw_line in enumerate(html_text.splitlines(), start=1):
        m = re.match(r"^\s*//\s*===\s*\[SECTION\s+(\d+)\]\s+(.+?)\s*===\s*$", raw_line)
        if m:
            inline_entries.append((int(m.group(1)), m.group(2).strip(), lineno))

    if not map_entries:
        errors.append("app/templates/index.html: Section Map contains no '[SECTION N]' entries")
        return errors
    if not inline_entries:
        errors.append("app/templates/index.html: no inline '// === [SECTION N] ... ===' anchors found")
        return errors

    expected_nums = list(range(1, len(map_entries) + 1))
    map_nums = [n for n, _ in map_entries]
    inline_nums = [n for n, _, _ in inline_entries]
    if map_nums != expected_nums:
        errors.append(
            f"app/templates/index.html: Section Map numbers {map_nums} must be consecutive {expected_nums}"
        )
    if inline_nums != expected_nums:
        errors.append(
            f"app/templates/index.html: inline // === [SECTION N] anchor numbers {inline_nums} "
            f"do not match Section Map {expected_nums}"
        )

    map_by_num = {n: title for n, title in map_entries}
    for num, inline_title, lineno in inline_entries:
        expected_title = map_by_num.get(num)
        if expected_title is not None and inline_title != expected_title:
            errors.append(
                f"app/templates/index.html:{lineno}: inline anchor [SECTION {num}] title "
                f"{inline_title!r} diverges from Section Map {expected_title!r}"
            )

    return errors


def check_adr_references() -> list[str]:
    if not ADR_ROOT.exists():
        return []

    valid_nums: set[str] = set()
    valid_names: set[str] = set()
    for p in ADR_ROOT.iterdir():
        if p.is_file():
            m = ADR_FILE_RE.match(p.name)
            if m:
                valid_nums.add(m.group(1))
                valid_names.add(p.name)

    scan_paths: list[Path] = []
    for root_doc in ("AGENTS.md", "CODING_STANDARDS.md", "CONTEXT.md", "README.md"):
        candidate = REPO_ROOT / root_doc
        if candidate.exists():
            scan_paths.append(candidate)
    docs_root = REPO_ROOT / "docs"
    if docs_root.exists():
        scan_paths.extend(p for p in docs_root.glob("*.md") if p.is_file())
    agents_docs = REPO_ROOT / "docs" / "agents"
    if agents_docs.exists():
        scan_paths.extend(p for p in agents_docs.rglob("*.md") if p.is_file())
    app_dir = REPO_ROOT / "app"
    if app_dir.exists():
        for ext in ("*.py", "*.html", "*.js"):
            scan_paths.extend(p for p in app_dir.rglob(ext) if p.is_file())

    errors: list[str] = []
    for path in scan_paths:
        rel = path.relative_to(REPO_ROOT)
        text = path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for fname in ADR_REF_PATH_RE.findall(line):
                if fname not in valid_names:
                    errors.append(f"{rel}:{lineno}: references missing ADR file 'docs/adr/{fname}'")
            for num in ADR_REF_NUM_RE.findall(line):
                if num not in valid_nums:
                    errors.append(
                        f"{rel}:{lineno}: references missing/superseded ADR-{num} "
                        f"(active ADRs: {', '.join(sorted(valid_nums))})"
                    )
    return errors


def check_markdown_image_links() -> list[str]:
    doc_paths: list[Path] = []
    readme = REPO_ROOT / "README.md"
    if readme.exists():
        doc_paths.append(readme)
    docs_root = REPO_ROOT / "docs"
    if docs_root.exists():
        doc_paths.extend(p for p in docs_root.glob("*.md") if p.is_file())

    errors: list[str] = []
    for path in doc_paths:
        rel = path.relative_to(REPO_ROOT)
        text = path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for target in MD_IMAGE_LINK_RE.findall(line):
                if target.startswith(("http://", "https://", "data:")):
                    continue
                resolved = (path.parent / target).resolve()
                if not resolved.is_file() or resolved.stat().st_size == 0:
                    errors.append(f"{rel}:{lineno}: broken or empty image link '{target}'")
    return errors


def check_inline_script_syntax() -> list[str]:
    if not INDEX_HTML_PATH.exists():
        return []
    node_bin = shutil.which("node")
    if not node_bin:
        return []

    html_text = INDEX_HTML_PATH.read_text(encoding="utf-8", errors="replace")
    errors: list[str] = []
    block_idx = 0
    for m in INLINE_SCRIPT_RE.finditer(html_text):
        attrs = m.group("attrs") or ""
        if re.search(r"\bsrc\s*=", attrs, re.IGNORECASE):
            continue
        body = m.group("body") or ""
        if not body.strip():
            continue
        block_idx += 1
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", suffix=".js", encoding="utf-8", delete=False) as tf:
                tf.write(body)
                tmp_path = tf.name
            res = subprocess.run([node_bin, "--check", tmp_path], capture_output=True, text=True)
            if res.returncode != 0:
                detail = (res.stderr or res.stdout or "syntax error").strip().splitlines()[:4]
                errors.append(
                    f"app/templates/index.html: inline <script> block #{block_idx} failed `node --check`: "
                    + " | ".join(detail)
                )
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
    return errors


def check_unused_app_imports(target_files: list[Path] | None = None) -> list[str]:
    """Flag unused top-level imports in app/**/*.py (skipping __init__.py and explicit '# noqa' re-exports)."""
    app_dir = REPO_ROOT / "app"
    if not app_dir.exists():
        return []
    if target_files is not None:
        py_files = [
            p for p in target_files
            if p.suffix == ".py" and app_dir in p.resolve().parents and p.name != "__init__.py"
        ]
    else:
        py_files = [p for p in app_dir.rglob("*.py") if p.is_file() and p.name != "__init__.py"]

    errors: list[str] = []
    for path in sorted(py_files):
        source = path.read_text(encoding="utf-8", errors="replace")
        lines = source.splitlines()
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError:
            continue

        used_names: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                used_names.add(node.id)
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                used_names.add(node.value.id)
            elif isinstance(node, ast.Assign):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name) and tgt.id == "__all__" and isinstance(node.value, (ast.List, ast.Tuple)):
                        for elt in node.value.elts:
                            if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                used_names.add(elt.value)

        rel = path.relative_to(REPO_ROOT)
        for stmt in tree.body:
            if not isinstance(stmt, (ast.Import, ast.ImportFrom)):
                continue
            if isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__":
                continue
            stmt_line = lines[stmt.lineno - 1] if 0 < stmt.lineno <= len(lines) else ""
            if "# noqa" in stmt_line:
                continue
            for alias in stmt.names:
                if alias.name == "*":
                    continue
                bound = alias.asname or alias.name.split(".", 1)[0]
                if bound.startswith("_"):
                    continue
                if bound not in used_names:
                    errors.append(f"{rel}:{stmt.lineno}: unused import '{bound}'")
    return errors


def check_version_lockstep() -> list[str]:
    """Verify APP_VERSION in app/config.py matches app/main.py, README.md heading, and CHANGELOG.md top entry."""
    config_path = REPO_ROOT / "app" / "config.py"
    main_path = REPO_ROOT / "app" / "main.py"
    readme_path = REPO_ROOT / "README.md"
    changelog_path = REPO_ROOT / "CHANGELOG.md"
    if not config_path.exists():
        return []
    m_cfg = re.search(r'^APP_VERSION\s*=\s*["\']([^"\']+)["\']', config_path.read_text(encoding="utf-8"), re.MULTILINE)
    if not m_cfg:
        return ["app/config.py: missing APP_VERSION constant"]
    app_ver = m_cfg.group(1).strip()
    errors: list[str] = []

    if main_path.exists():
        main_src = main_path.read_text(encoding="utf-8")
        if "version=APP_VERSION" not in main_src and f'version="{app_ver}"' not in main_src:
            errors.append(f"app/main.py: FastAPI version does not match APP_VERSION ({app_ver})")

    if readme_path.exists():
        first_heading = next((ln for ln in readme_path.read_text(encoding="utf-8").splitlines() if ln.startswith("# ")), "")
        if f"v{app_ver}" not in first_heading:
            errors.append(f"README.md: top heading does not mention v{app_ver} (found: {first_heading!r})")

    if changelog_path.exists():
        m_cl = re.search(r"^##\s+\[v([0-9]+\.[0-9]+\.[0-9]+)\]", changelog_path.read_text(encoding="utf-8"), re.MULTILINE)
        if not m_cl or m_cl.group(1) != app_ver:
            found = m_cl.group(1) if m_cl else "none"
            errors.append(f"CHANGELOG.md: top version entry is v{found}, expected v{app_ver}")

    return errors


def main() -> int:
    staged_only = "--staged" in sys.argv[1:]
    files = collect_target_files(staged_only=staged_only)
    errors = check_files(files)
    tests_dir = (REPO_ROOT / "tests").resolve()
    should_check_harness = (
        (not staged_only)
        or any(
            p.resolve() in HARNESS_TRIGGER_PATHS
            or (p.suffix == ".py" and p.name.startswith("test_") and p.resolve().parent == tests_dir)
            for p in files
        )
    )
    if should_check_harness:
        errors.extend(check_harness_hygiene())
    should_check_inline_js = (not staged_only) or any(p.resolve() in INLINE_SCRIPT_TRIGGER_PATHS for p in files)
    if should_check_inline_js:
        errors.extend(check_index_section_anchors())
        errors.extend(check_inline_script_syntax())
    errors.extend(check_unused_app_imports(files if staged_only else None))
    errors.extend(check_adr_references())
    errors.extend(check_markdown_image_links())
    errors.extend(check_version_lockstep())
    if errors:
        print("Repo hygiene check failed:")
        for err in errors:
            print(f"  - {err}")
        return 1
    scope = "staged files" if staged_only else ".scratch/ + harness + section anchors + imports + ADR + doc images + inline JS"
    print(f"Repo hygiene check passed ({scope}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
