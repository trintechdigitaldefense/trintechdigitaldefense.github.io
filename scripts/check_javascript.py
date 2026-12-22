#!/usr/bin/env python3
"""Validate external local and inline JavaScript without network access."""
from __future__ import annotations

import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
ERRORS: list[str] = []
JSON_TYPES = {"application/ld+json", "application/json", "importmap"}


class ScriptParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.current = None
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        if tag != "script":
            return
        attrs = dict(attrs)
        self.current = {
            "src": attrs.get("src"),
            "type": attrs.get("type", "").strip().lower(),
            "parts": [],
        }

    def handle_data(self, data):
        if self.current is not None and not self.current["src"]:
            self.current["parts"].append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.current is not None:
            self.scripts.append(self.current)
            self.current = None


def run_node_check(path: Path, label: str):
    try:
        result = subprocess.run(
            ["node", "--check", str(path)],
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        ERRORS.append("Node.js is not installed on this runner")
        raise SystemExit(1)
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        ERRORS.append(f"{label}: {detail}")


def resolve_local_script(page: Path, src: str) -> Path | None:
    parts = urlsplit(src.strip())
    if parts.scheme or parts.netloc:
        return None
    path = unquote(parts.path)
    if not path:
        return None
    target = ROOT / path.lstrip("/") if path.startswith("/") else page.parent / path
    return target.resolve()


def main() -> int:
    js_files = sorted(
        p for p in ROOT.rglob("*.js")
        if not any(part in {".git", ".venv", "node_modules"} for part in p.parts)
    )
    for js_file in js_files:
        run_node_check(js_file, str(js_file.relative_to(ROOT)))

    inline_count = 0
    html_files = sorted(ROOT.rglob("*.html"))
    with tempfile.TemporaryDirectory(prefix="trintech-js-check-") as tmp:
        tmp_root = Path(tmp)
        for page in html_files:
            parser = ScriptParser()
            try:
                parser.feed(page.read_text(encoding="utf-8"))
                parser.close()
            except (OSError, UnicodeError) as exc:
                ERRORS.append(f"{page.relative_to(ROOT)}: cannot parse HTML scripts: {exc}")
                continue

            for index, block in enumerate(parser.scripts):
                script_type = block["type"]
                if script_type in JSON_TYPES or (script_type and "javascript" not in script_type and script_type not in {"module", "text/ecmascript", "application/ecmascript"}):
                    continue
                if block["src"]:
                    target = resolve_local_script(page, block["src"])
                    if target is not None:
                        if not target.is_file():
                            ERRORS.append(f"{page.relative_to(ROOT)}: missing local script {block['src']!r}")
                        elif target.suffix.lower() in {".js", ".mjs", ".cjs"}:
                            run_node_check(target, f"{page.relative_to(ROOT)}: {block['src']}")
                    continue
                source = "".join(block["parts"])
                if not source.strip():
                    continue
                suffix = ".mjs" if script_type == "module" else ".js"
                temp_file = tmp_root / f"inline-{inline_count}{suffix}"
                temp_file.write_text(source, encoding="utf-8")
                run_node_check(temp_file, f"{page.relative_to(ROOT)} inline script #{index + 1}")
                inline_count += 1

    print(f"Checked {len(js_files)} JavaScript files and {inline_count} inline scripts.")
    for error in ERRORS:
        print(f"ERROR: {error}")
    print(f"Result: {len(ERRORS)} JavaScript error(s).")
    return 1 if ERRORS else 0


if __name__ == "__main__":
    sys.exit(main())
