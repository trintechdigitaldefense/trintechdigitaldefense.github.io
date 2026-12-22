#!/usr/bin/env python3
"""Static production checks for the TrinTech GitHub Pages site.

Checks local links/assets, fragment targets, duplicate IDs, image alt text,
JSON-LD syntax, sitemap targets, robots.txt sitemap reference, and matching
security.txt copies. No network requests are made.
"""
from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SITE_HOST = "trintechdigitaldefense.github.io"
ERRORS: list[str] = []
WARNINGS: list[str] = []


class PageParser(HTMLParser):
    def __init__(self, path: Path):
        super().__init__(convert_charrefs=True)
        self.path = path
        self.ids: set[str] = set()
        self.links: list[tuple[str, str]] = []
        self.json_ld: list[str] = []
        self._in_json_ld = False
        self._json_ld_parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        element_id = attrs.get("id")
        if element_id:
            if element_id in self.ids:
                ERRORS.append(f"{self.path}: duplicate id={element_id!r}")
            self.ids.add(element_id)

        if tag in {"a", "link"} and attrs.get("href"):
            self.links.append(("href", attrs["href"]))
        if tag in {"img", "script", "source", "iframe"} and attrs.get("src"):
            self.links.append(("src", attrs["src"]))
        if tag == "img" and "alt" not in attrs:
            ERRORS.append(f"{self.path}: img missing alt attribute")
        if tag == "script" and attrs.get("type", "").lower() == "application/ld+json":
            self._in_json_ld = True
            self._json_ld_parts = []

    def handle_endtag(self, tag):
        if tag == "script" and self._in_json_ld:
            self.json_ld.append("".join(self._json_ld_parts))
            self._in_json_ld = False
            self._json_ld_parts = []

    def handle_data(self, data):
        if self._in_json_ld:
            self._json_ld_parts.append(data)


def resolve_local_url(source: Path, raw_url: str) -> tuple[Path | None, str]:
    parts = urlsplit(raw_url.strip())
    if parts.scheme in {"mailto", "tel", "javascript", "data", "sms"}:
        return None, ""
    if parts.netloc and parts.hostname not in {SITE_HOST, "www." + SITE_HOST}:
        return None, ""
    if parts.scheme and parts.scheme not in {"http", "https"}:
        return None, ""
    path = unquote(parts.path)
    if not path:
        target = source
    elif path.startswith("/"):
        target = ROOT / path.lstrip("/")
    else:
        target = source.parent / path
    if target.is_dir():
        target = target / "index.html"
    # GitHub Pages/Jekyll serves a .html page at both /page.html and /page.
    # Resolve that clean-URL form before reporting a missing local target.
    if not target.exists() and target.suffix == "":
        html_target = target.with_suffix(".html")
        if html_target.is_file():
            target = html_target
    return target.resolve(), unquote(parts.fragment)


def main() -> int:
    html_files = sorted(p for p in ROOT.rglob("*.html")
                        if not any(part in {".git", ".venv", "node_modules"} for part in p.parts))
    if not html_files:
        ERRORS.append("No HTML pages found")

    parsed: dict[Path, PageParser] = {}
    for page in html_files:
        parser = PageParser(page.relative_to(ROOT))
        try:
            parser.feed(page.read_text(encoding="utf-8"))
            parser.close()
        except (OSError, UnicodeError) as exc:
            ERRORS.append(f"{page.relative_to(ROOT)}: cannot read/parse HTML: {exc}")
            continue
        parsed[page.resolve()] = parser
        for block in parser.json_ld:
            try:
                json.loads(block)
            except json.JSONDecodeError as exc:
                ERRORS.append(f"{page.relative_to(ROOT)}: invalid JSON-LD: {exc}")

    for page, parser in parsed.items():
        for kind, raw in parser.links:
            target, fragment = resolve_local_url(page, raw)
            if target is None:
                continue
            if not target.exists() or not target.is_file():
                ERRORS.append(f"{page.relative_to(ROOT)}: broken local {kind} {raw!r}")
                continue
            if fragment and target.suffix.lower() in {".html", ".htm"}:
                target_parser = parsed.get(target)
                if target_parser is None:
                    target_parser = PageParser(target.relative_to(ROOT))
                    try:
                        target_parser.feed(target.read_text(encoding="utf-8"))
                        target_parser.close()
                    except OSError:
                        target_parser = None
                if target_parser and fragment not in target_parser.ids:
                    ERRORS.append(
                        f"{page.relative_to(ROOT)}: missing fragment #{fragment} in "
                        f"{target.relative_to(ROOT)} (from {raw!r})"
                    )

    sitemap = ROOT / "sitemap.xml"
    if not sitemap.exists():
        ERRORS.append("sitemap.xml is missing")
    else:
        try:
            tree = ET.parse(sitemap)
            ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
            locations = [node.text.strip() for node in tree.findall(".//sm:loc", ns) if node.text]
            if not locations:
                ERRORS.append("sitemap.xml contains no <loc> entries")
            for location in locations:
                target, _ = resolve_local_url(ROOT / "index.html", location)
                if target is not None and (not target.exists() or not target.is_file()):
                    ERRORS.append(f"sitemap target does not exist: {location}")
        except ET.ParseError as exc:
            ERRORS.append(f"sitemap.xml is invalid XML: {exc}")

    robots = ROOT / "robots.txt"
    if not robots.exists():
        ERRORS.append("robots.txt is missing")
    elif "sitemap.xml" not in robots.read_text(encoding="utf-8").lower():
        ERRORS.append("robots.txt does not reference sitemap.xml")

    root_security = ROOT / "security.txt"
    well_known_security = ROOT / ".well-known" / "security.txt"
    if not root_security.exists():
        WARNINGS.append("Root security.txt is missing")
    if not well_known_security.exists():
        ERRORS.append(".well-known/security.txt is missing")
    elif root_security.exists() and root_security.read_bytes() != well_known_security.read_bytes():
        ERRORS.append("security.txt and .well-known/security.txt differ")

    print(f"Checked {len(html_files)} HTML files.")
    print(f"Parsed {len(parsed)} pages; local links/assets and sitemap targets checked.")
    for warning in WARNINGS:
        print(f"WARNING: {warning}")
    for error in ERRORS:
        print(f"ERROR: {error}")
    print(f"Result: {len(ERRORS)} error(s), {len(WARNINGS)} warning(s).")
    return 1 if ERRORS else 0


if __name__ == "__main__":
    sys.exit(main())
