#!/usr/bin/env python3
"""Validate local Markdown links and heading anchors without network access."""

from __future__ import annotations

import argparse
import html
import os
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LINK_PATTERN = re.compile(
    r"!?\[[^\]]*\]\(\s*(?:<(?P<angle>[^>]+)>|(?P<plain>[^\s)]+))(?:\s+[^)]*)?\s*\)"
)
FENCED_CODE_PATTERN = re.compile(r"```.*?```|~~~.*?~~~", re.DOTALL)
INLINE_CODE_PATTERN = re.compile(r"`+[^`]*`+")
HEADING_PATTERN = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
EXPLICIT_ID_PATTERN = re.compile(r"\{#([^}]+)\}\s*$")
HTML_ID_PATTERN = re.compile(r"\b(?:id|name)=[\"']([^\"']+)[\"']", re.IGNORECASE)
IGNORED_DIRECTORIES = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".superpowers",
    ".venv",
    ".worktrees",
    "dist",
    "node_modules",
    "__pycache__",
}


def _markdown_source(text: str) -> str:
    without_fences = FENCED_CODE_PATTERN.sub("", text)
    return INLINE_CODE_PATTERN.sub("", without_fences)


def _heading_anchors(text: str) -> set[str]:
    anchors = {match.group(1) for match in HTML_ID_PATTERN.finditer(text)}
    counts: dict[str, int] = {}
    for line in text.splitlines():
        heading = HEADING_PATTERN.match(line)
        if not heading:
            continue
        value = heading.group(1).strip()
        explicit_id = EXPLICIT_ID_PATTERN.search(value)
        if explicit_id:
            anchors.add(explicit_id.group(1))
            value = value[: explicit_id.start()].rstrip()
        value = re.sub(r"`([^`]*)`", r"\1", html.unescape(value)).lower()
        value = re.sub(r"[^\w\- ]", "", value)
        slug = re.sub(r"[\s-]+", "-", value).strip("-")
        if slug:
            count = counts.get(slug, 0)
            anchors.add(slug if count == 0 else f"{slug}-{count}")
            counts[slug] = count + 1
    return anchors


def check_document(markdown_file: Path, repository_root: Path) -> list[str]:
    """Return missing local link or anchor errors for one Markdown file."""
    source = markdown_file.resolve()
    root = repository_root.resolve()
    relative_source = source.relative_to(root)
    text = source.read_text(encoding="utf-8")
    errors: list[str] = []

    for line_number, line in enumerate(_markdown_source(text).splitlines(), start=1):
        for match in LINK_PATTERN.finditer(line):
            destination = match.group("angle") or match.group("plain") or ""
            parsed = urlsplit(destination)
            if parsed.scheme or parsed.netloc:
                continue

            target_path = unquote(parsed.path).replace("\\", "/")
            fragment = unquote(parsed.fragment)
            if target_path.startswith("/"):
                target = (root / target_path.lstrip("/")).resolve()
            else:
                target = (source.parent / target_path).resolve() if target_path else source
            try:
                target.relative_to(root)
            except ValueError:
                errors.append(
                    f"{relative_source}:{line_number}: link escapes repository: {destination}"
                )
                continue

            if not target.exists():
                errors.append(f"{relative_source}:{line_number}: missing target: {destination}")
                continue

            if fragment and target.is_file() and target.suffix.lower() in {".md", ".markdown"}:
                anchors = _heading_anchors(target.read_text(encoding="utf-8"))
                if fragment not in anchors:
                    errors.append(f"{relative_source}:{line_number}: missing anchor: {destination}")

    return errors


def markdown_files(repository_root: Path) -> list[Path]:
    """Find tracked-scope Markdown sources while skipping generated directories."""
    files: list[Path] = []
    root = repository_root.resolve()
    for current, directories, filenames in os.walk(root):
        directories[:] = sorted(name for name in directories if name not in IGNORED_DIRECTORIES)
        files.extend(Path(current) / name for name in filenames if name.lower().endswith(".md"))
    return sorted(files)


def check_repository(repository_root: Path) -> list[str]:
    """Check every Markdown file under the repository root."""
    errors: list[str] = []
    for markdown_file in markdown_files(repository_root):
        errors.extend(check_document(markdown_file, repository_root))
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root")
    args = parser.parse_args()
    errors = check_repository(args.root)
    for error in errors:
        print(error)
    if errors:
        print(f"Found {len(errors)} broken local Markdown link(s).")
        return 1
    print(f"Validated local Markdown links in {len(markdown_files(args.root))} files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
