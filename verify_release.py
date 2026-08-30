#!/usr/bin/env python3
"""Verify release hashes and fail on known private-surface markers."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "SHA256SUMS"
TEXT_SUFFIXES = {".md", ".py", ".json", ".jsonl", ".txt", ".sh", ".yaml", ".yml"}
FORBIDDEN = (
    re.compile(r"/Users/"),
    re.compile(r"\\Users\\"),
    re.compile(r"\bcornada\b", re.IGNORECASE),
    re.compile(r"taraspustovoy", re.IGNORECASE),
    re.compile(r"\b(Dima|Sasha|Slava)\b"),
    re.compile(r"(?:^|/)Downloads(?:/|$)"),
    re.compile(r"(?:^|/)History(?:/|$)"),
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    expected = {}
    for line in MANIFEST.read_text().splitlines():
        digest, relative = line.split("  ", 1)
        expected[relative] = digest

    actual_paths = sorted(
        path.relative_to(ROOT).as_posix()
        for path in ROOT.rglob("*")
        if path.is_file()
        and ".git" not in path.parts
        and path.name != MANIFEST.name
        and "__pycache__" not in path.parts
        and path.suffix != ".pyc"
    )
    if set(actual_paths) != set(expected):
        raise SystemExit("release file set differs from SHA256SUMS")
    for relative in actual_paths:
        if sha256(ROOT / relative) != expected[relative]:
            raise SystemExit(f"checksum mismatch: {relative}")

    scan_roots = (ROOT / "method", ROOT / "results")
    for scan_root in scan_roots:
        for path in scan_root.rglob("*"):
            if not path.is_file() or path.suffix not in TEXT_SUFFIXES:
                continue
            text = path.read_text(errors="replace")
            for pattern in FORBIDDEN:
                if pattern.search(text):
                    raise SystemExit(
                        f"private-surface marker {pattern.pattern!r} in "
                        f"{path.relative_to(ROOT)}"
                    )

    print(f"PASS: {len(actual_paths)} files match manifest; privacy scan clean")


if __name__ == "__main__":
    main()
