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
6. Inline `<script>` blocks in `app/templates/index.html` pass `node --check`,
   contain no undeclared bare identifier assignments, and have no dead top-level
   functions (unless annotated with `// @compat-alias`).
7. User-facing copy in `app/templates/index.html` and `app/routers/api.py` avoids
   non-canonical domain terms (`歌曲`, `作品`).
8. Version surfaces (`APP_VERSION`, `app/main.py`, `README.md`, `CHANGELOG.md`)
   stay in lockstep.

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

SPEC_VALID_STATUSES = VALID_STATUSES | {"implemented"}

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


def _read_status_value(path: Path, max_lines: int = 25) -> tuple[str | None, int | None]:
    text = path.read_text(encoding="utf-8", errors="replace")
    for lineno, line in enumerate(text.splitlines()[:max_lines], start=1):
        match = STATUS_LINE_RE.match(line.strip())
        if match:
            return match.group(1), lineno
    return None, None


def check_files(files: list[Path], staged_only: bool = False) -> list[str]:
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
            raw_status, lineno = _read_status_value(path)
            if raw_status and raw_status.lower() not in VALID_STATUSES:
                errors.append(
                    f"{path.relative_to(REPO_ROOT)}:{lineno}: invalid Status '{raw_status}' "
                    f"(expected one of: {', '.join(sorted(VALID_STATUSES))})"
                )
        elif len(rel.parts) == 2 and rel.parts[1] == "spec.md":
            raw_status, lineno = _read_status_value(path)
            if raw_status:
                status_val = raw_status.lower()
                if status_val not in SPEC_VALID_STATUSES:
                    errors.append(
                        f"{path.relative_to(REPO_ROOT)}:{lineno}: invalid Status '{raw_status}' "
                        f"(expected one of: {', '.join(sorted(SPEC_VALID_STATUSES))})"
                    )
                elif staged_only and status_val == "ready-for-agent":
                    issues_dir = path.parent / "issues"
                    if issues_dir.is_dir():
                        issue_statuses = [
                            (_read_status_value(issue_p)[0] or "").lower()
                            for issue_p in sorted(issues_dir.glob("*.md"))
                        ]
                        if issue_statuses and all(s in {"resolved", "wontfix"} for s in issue_statuses):
                            errors.append(
                                f"{path.relative_to(REPO_ROOT)}:{lineno}: stale Status 'ready-for-agent' "
                                "(all sibling issues are resolved/wontfix; update spec Status to 'resolved')"
                            )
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

    # 5. Verify every key returned by inspectState() is listed in the header 'State keys' block
    if "function inspectState()" in harness_text and "function dispose()" in harness_text:
        st_start = harness_text.index("function inspectState()")
        st_end = harness_text.index("function dispose()", st_start)
        fn_slice = harness_text[st_start:st_end]
        ret_idx = fn_slice.rfind("\n        return {")
        if ret_idx != -1:
            ret_end = fn_slice.find("\n        };", ret_idx)
            if ret_end != -1:
                ret_body = fn_slice[ret_idx:ret_end]
                for line in ret_body.splitlines():
                    km = re.match(r"^ {12}([a-zA-Z0-9_]+)\s*(?::|,|$)", line)
                    if km:
                        state_key = km.group(1)
                        if not re.search(rf"\b{re.escape(state_key)}\b", header_block):
                            errors.append(
                                f"tests/js_player_harness.js: inspectState() key '{state_key}' is not listed in the header 'State keys' comment"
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


_REGEX_PREFIX_CHARS = set("(,=:[!&|?{};\n")
_REGEX_PREFIX_KEYWORDS = ("return", "case", "throw", "in", "of", "typeof", "void", "delete", "new")


def _can_start_js_regex(out: list[str]) -> bool:
    """Return True if a `/` at the current position can legally start a JS RegExp literal."""
    j = len(out) - 1
    while j >= 0 and out[j] in (" ", "\t", "\r"):
        j -= 1
    if j < 0:
        return True
    prev = out[j]
    if prev in _REGEX_PREFIX_CHARS:
        return True
    if prev.isalnum() or prev in ("_", "$"):
        k = j
        while k >= 0 and (out[k].isalnum() or out[k] in ("_", "$")):
            k -= 1
        word = "".join(out[k + 1 : j + 1])
        return word in _REGEX_PREFIX_KEYWORDS
    return False


def _strip_js_comments_and_strings(src: str) -> str:
    """Strip JS comments, quoted strings, regex bodies, and static template text while preserving `${...}` code and line numbers."""
    out: list[str] = []
    i, n = 0, len(src)
    # Stack of brace depths for active template-literal `${ ... }` interpolations
    tpl_brace_stack: list[int] = []

    def _consume_template_body(pos: int) -> int:
        out.append("`")
        while pos < n:
            c = src[pos]
            if c == "\\" and pos + 1 < n:
                if src[pos + 1] == "\n":
                    out.append("\n")
                pos += 2
                continue
            if c == "$" and pos + 1 < n and src[pos + 1] == "{":
                out.append("` ")
                tpl_brace_stack.append(0)
                return pos + 2
            if c == "`":
                out.append("`")
                return pos + 1
            if c == "\n":
                out.append("\n")
            pos += 1
        return pos

    while i < n:
        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            while i < n and src[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (src[i] == "*" and src[i + 1] == "/"):
                if src[i] == "\n":
                    out.append("\n")
                i += 1
            i += 2
            continue
        if ch == "/" and _can_start_js_regex(out):
            # Skip JS regex literal (respecting escapes and [...] character classes)
            out.append(" /_/ ")
            i += 1
            in_class = False
            while i < n:
                rc = src[i]
                if rc == "\\" and i + 1 < n:
                    i += 2
                    continue
                if rc == "[":
                    in_class = True
                elif rc == "]":
                    in_class = False
                elif rc == "/" and not in_class:
                    i += 1
                    while i < n and src[i].isalpha():
                        i += 1
                    break
                elif rc == "\n":
                    out.append("\n")
                    i += 1
                    break
                i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(quote)
            i += 1
            while i < n and src[i] != quote:
                if src[i] == "\\" and i + 1 < n:
                    if src[i + 1] == "\n":
                        out.append("\n")
                    i += 2
                    continue
                if src[i] == "\n":
                    out.append("\n")
                i += 1
            out.append(quote)
            i += 1
            continue
        if ch == "`":
            i = _consume_template_body(i + 1)
            continue
        if ch == "{" and tpl_brace_stack:
            tpl_brace_stack[-1] += 1
            out.append(ch)
            i += 1
            continue
        if ch == "}" and tpl_brace_stack:
            if tpl_brace_stack[-1] == 0:
                tpl_brace_stack.pop()
                out.append(" ")
                i = _consume_template_body(i + 1)
                continue
            tpl_brace_stack[-1] -= 1
            out.append(ch)
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


JS_KNOWN_GLOBALS = {
    "window", "document", "console", "location", "history", "navigator",
    "localStorage", "sessionStorage", "audio", "event", "onerror", "onmessage",
}


def check_inline_script_semantics(html_text: str | None = None, harness_text: str | None = None) -> list[str]:
    """Catch undeclared bare identifier assignments and dead top-level functions in index.html inline <script>."""
    if html_text is None:
        if not INDEX_HTML_PATH.exists():
            return []
        html_text = INDEX_HTML_PATH.read_text(encoding="utf-8", errors="replace")
    if harness_text is None:
        harness_text = HARNESS_JS_PATH.read_text(encoding="utf-8", errors="replace") if HARNESS_JS_PATH.exists() else ""

    bodies: list[tuple[int, str]] = []
    for m in INLINE_SCRIPT_RE.finditer(html_text):
        attrs = m.group("attrs") or ""
        if re.search(r"\bsrc\s*=", attrs, re.IGNORECASE):
            continue
        body = m.group("body") or ""
        if not body.strip():
            continue
        start_line = html_text[: m.start("body")].count("\n") + 1
        bodies.append((start_line, body))

    if not bodies:
        return []

    errors: list[str] = []
    corpus = html_text + "\n" + harness_text
    declared: set[str] = set()

    cleaned_blocks: list[tuple[int, str, str]] = []
    for start_line, body in bodies:
        cleaned = _strip_js_comments_and_strings(body)
        cleaned_blocks.append((start_line, body, cleaned))
        for m in re.finditer(r"^\s*(?:async\s+)?function\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*\(", body, re.MULTILINE):
            declared.add(m.group(1))
        for m in re.finditer(r"\b(?:let|const|var)\s+([a-zA-Z_$][a-zA-Z0-9_$]*)", cleaned):
            declared.add(m.group(1))
        for m in re.finditer(r"\b(?:let|const|var)\s*[\{\[]([^\}\]]+)[\}\]]", cleaned):
            for tok in re.findall(r"[a-zA-Z_$][a-zA-Z0-9_$]*", m.group(1)):
                declared.add(tok)
        for m in re.finditer(r"(?:function(?:\s+[a-zA-Z_$][a-zA-Z0-9_$]*)?|catch)\s*\(([^)]*)\)", cleaned):
            for tok in re.findall(r"[a-zA-Z_$][a-zA-Z0-9_$]*", m.group(1)):
                declared.add(tok)
        for m in re.finditer(r"\(([^()\n]*)\)\s*=>", cleaned):
            for tok in re.findall(r"[a-zA-Z_$][a-zA-Z0-9_$]*", m.group(1)):
                declared.add(tok)
        for m in re.finditer(r"\b([a-zA-Z_$][a-zA-Z0-9_$]*)\s*=>", cleaned):
            declared.add(m.group(1))

    for start_line, body, cleaned in cleaned_blocks:
        body_lines = body.splitlines()
        cleaned_lines = cleaned.splitlines()
        # Track brace depth per line to identify true top-level `let` state declarations
        brace_depth = 0
        top_level_lets: list[tuple[str, int]] = []
        for idx, clean_line in enumerate(cleaned_lines):
            raw_line = body_lines[idx] if idx < len(body_lines) else ""
            if brace_depth == 0 and "@compat-alias" not in raw_line:
                let_m = re.match(r"^\s*let\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\b", clean_line)
                if let_m:
                    top_level_lets.append((let_m.group(1), start_line + idx))
            brace_depth = max(0, brace_depth + clean_line.count("{") - clean_line.count("}"))

        for idx, raw_line in enumerate(body_lines):
            fn_m = re.match(r"^\s*(?:async\s+)?function\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*\(", raw_line)
            if fn_m and "@compat-alias" not in raw_line:
                fn_name = fn_m.group(1)
                if len(re.findall(rf"\b{re.escape(fn_name)}\b", corpus)) <= 1:
                    errors.append(
                        f"app/templates/index.html:{start_line + idx}: unused inline function '{fn_name}' "
                        "(remove dead code or mark intentional alias with '// @compat-alias')"
                    )

        # Strip HTML comments and JS comments from script bodies to count genuine reads of top-level `let` vars
        all_cleaned_js = "\n".join(c for _, _, c in cleaned_blocks)
        html_outside_scripts = INLINE_SCRIPT_RE.sub("", html_text)
        read_corpus = all_cleaned_js + "\n" + html_outside_scripts + "\n" + harness_text
        for var_name, decl_lineno in top_level_lets:
            # Count every occurrence in read_corpus excluding its `let <var>` declaration and bare LHS `<var> = ...` writes
            total_hits = len(re.findall(rf"\b{re.escape(var_name)}\b", read_corpus))
            decl_hits = len(re.findall(rf"^\s*let\s+{re.escape(var_name)}\b", all_cleaned_js, re.MULTILINE))
            bare_assign_hits = len(
                re.findall(rf"^\s*{re.escape(var_name)}\s*=(?!=|>)", all_cleaned_js, re.MULTILINE)
            )
            if total_hits - decl_hits - bare_assign_hits <= 0:
                errors.append(
                    f"app/templates/index.html:{decl_lineno}: unused/write-only top-level variable '{var_name}' "
                    "(remove dead state or mark intentional alias with '// @compat-alias')"
                )

        # Catch eager async IIFE chained onto a serialization promise (runs concurrently instead of queuing)
        for iife_m in re.finditer(
            r"\b(?:const|let)\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*=\s*\(\s*async\s*\(\s*\)\s*=>",
            cleaned,
        ):
            iife_var = iife_m.group(1)
            if re.search(rf"\.then\s*\(\s*\(\s*\)\s*=>\s*{re.escape(iife_var)}\b", cleaned[iife_m.end():]):
                lineno = start_line + cleaned[: iife_m.start()].count("\n")
                errors.append(
                    f"app/templates/index.html:{lineno}: eager async IIFE '{iife_var}' chained via .then() "
                    "starts executing immediately instead of serializing (pass a deferred task function to .then())"
                )

        for idx, clean_line in enumerate(cleaned_lines):
            assign_m = re.match(r"^\s*([a-zA-Z_$][a-zA-Z0-9_$]*)\s*(?:\+|-|\*|\/)?=(?!=|>)", clean_line)
            if assign_m:
                ident = assign_m.group(1)
                if ident not in declared and ident not in JS_KNOWN_GLOBALS:
                    errors.append(
                        f"app/templates/index.html:{start_line + idx}: assignment to undeclared identifier '{ident}'"
                    )
    return errors


BANNED_GLOSSARY_TERMS = ("歌曲", "作品")
BANNED_DOC_GLOSSARY_TERMS = ("專輯頁面",)
WORKER_JS_PATH = REPO_ROOT / "app" / "static" / "audio_analyzer_worker.js"
MOBILE_HTML_PATH = REPO_ROOT / "app" / "templates" / "mobile.html"
MOBILE_JS_PATHS = (
    REPO_ROOT / "app" / "static" / "mobile_core.js",
    REPO_ROOT / "app" / "static" / "mobile.js",
    REPO_ROOT / "app" / "static" / "mobile-sw.js",
)
ACTIVE_DOC_GLOSSARY_PATHS = (
    REPO_ROOT / "CHANGELOG.md",
    REPO_ROOT / "README.md",
    REPO_ROOT / "docs" / "UPGRADE.md",
)


def check_mobile_js_hygiene() -> list[str]:
    """Run `node --check` on Mobile Companion JS files and verify auto-analysis preserves desktop locks."""
    errors: list[str] = []
    node_bin = shutil.which("node")
    for path in MOBILE_JS_PATHS:
        if not path.exists():
            continue
        rel = path.relative_to(REPO_ROOT)
        if node_bin:
            res = subprocess.run([node_bin, "--check", str(path)], capture_output=True, text=True)
            if res.returncode != 0:
                detail = (res.stderr or res.stdout or "syntax error").strip().splitlines()[:4]
                errors.append(f"{rel}: failed `node --check`: " + " | ".join(detail))
        if path.name == "mobile.js":
            src = path.read_text(encoding="utf-8", errors="replace")
            if "/analysis" in src and "is_auto: true" not in src:
                errors.append(
                    f"{rel}: calls track analysis endpoint without 'is_auto: true' "
                    "(must preserve desktop bpm_locked/key_locked overrides)"
                )
    return errors


def check_worker_js_semantics(worker_text: str | None = None) -> list[str]:
    """Catch dead declared functions inside app/static/audio_analyzer_worker.js."""
    if worker_text is None:
        if not WORKER_JS_PATH.exists():
            return []
        worker_text = WORKER_JS_PATH.read_text(encoding="utf-8", errors="replace")
    errors: list[str] = []
    lines = worker_text.splitlines()
    for idx, line in enumerate(lines, start=1):
        m = re.match(r"^\s*(?:async\s+)?function\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", line)
        if not m or "@compat-alias" in line:
            continue
        fn_name = m.group(1)
        occurrences = len(re.findall(rf"\b{re.escape(fn_name)}\b", worker_text))
        if occurrences <= 1:
            errors.append(
                f"app/static/audio_analyzer_worker.js:{idx}: unused function '{fn_name}' "
                "(remove dead code or mark intentional alias with '// @compat-alias')"
            )
    return errors


def check_domain_glossary_copy(target_sources: list[tuple[str, str]] | None = None) -> list[str]:
    """Ensure UI/API copy and active docs use canonical '發行'/'單曲' instead of banned synonyms."""
    errors: list[str] = []
    if target_sources is None:
        sources: list[tuple[str, str]] = []
        for path in (INDEX_HTML_PATH, MOBILE_HTML_PATH, REPO_ROOT / "app" / "static" / "mobile.js", REPO_ROOT / "app" / "routers" / "api.py"):
            if path.exists():
                sources.append((str(path.relative_to(REPO_ROOT)), path.read_text(encoding="utf-8", errors="replace")))
        doc_sources: list[tuple[str, str]] = []
        for path in ACTIVE_DOC_GLOSSARY_PATHS:
            if path.exists():
                doc_sources.append((str(path.relative_to(REPO_ROOT)), path.read_text(encoding="utf-8", errors="replace")))
    else:
        sources = target_sources
        doc_sources = []

    for label, text in doc_sources:
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("<!--") or "noqa-glossary" in line:
                continue
            for term in BANNED_DOC_GLOSSARY_TERMS:
                if term in line:
                    errors.append(
                        f"{label}:{lineno}: non-canonical domain term '{term}' in active doc "
                        "(use canonical '發行頁面' per CONTEXT.md)"
                    )
    for label, text in sources:
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(("//", "#", "<!--")) or "noqa-glossary" in line:
                continue
            for term in BANNED_GLOSSARY_TERMS:
                if term in line:
                    errors.append(
                        f"{label}:{lineno}: non-canonical domain term '{term}' in UI/API copy "
                        "(use canonical '發行' or '單曲' per CONTEXT.md)"
                    )
    return errors


def check_unused_app_imports(target_files: list[Path] | None = None) -> list[str]:
    """Flag unused top-level imports in app/**/*.py (and staged tests/test_*.py), skipping __init__.py and '# noqa'."""
    app_dir = REPO_ROOT / "app"
    tests_dir = REPO_ROOT / "tests"
    if not app_dir.exists():
        return []
    if target_files is not None:
        py_files = [
            p for p in target_files
            if p.suffix == ".py" and (
                (app_dir in p.resolve().parents and p.name != "__init__.py")
                or (p.resolve().parent == tests_dir.resolve() and p.name.startswith("test_"))
            )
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
    errors = check_files(files, staged_only=staged_only)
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
        errors.extend(check_inline_script_semantics())
    should_check_worker_js = (not staged_only) or any(p.resolve() in {WORKER_JS_PATH.resolve(), Path(__file__).resolve()} for p in files)
    if should_check_worker_js:
        errors.extend(check_worker_js_semantics())
    should_check_mobile_js = (not staged_only) or any(
        p.resolve() in {mp.resolve() for mp in MOBILE_JS_PATHS} | {Path(__file__).resolve()}
        for p in files
    )
    if should_check_mobile_js:
        errors.extend(check_mobile_js_hygiene())
    errors.extend(check_domain_glossary_copy())
    errors.extend(check_unused_app_imports(files if staged_only else None))
    errors.extend(check_adr_references())
    errors.extend(check_markdown_image_links())
    errors.extend(check_version_lockstep())
    if errors:
        print("Repo hygiene check failed:")
        for err in errors:
            print(f"  - {err}")
        return 1
    scope = "staged files" if staged_only else ".scratch/ + harness + section anchors + imports + ADR + doc images + inline JS + glossary + version"
    print(f"Repo hygiene check passed ({scope}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
