"""Stage 0: walk the repo and classify files."""

from __future__ import annotations

import os

from . import accel

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "build",
    "dist",
    ".codegraph",
    "__pycache__",
    ".venv",
    "venv",
    "env",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    ".gradle",
    ".idea",
    "target",
    "out",
}

LANG_BY_EXT = accel.LANG_BY_EXT
PARSED_LANGS = set(accel.PARSED_LANGS)


def discover(root: str) -> list[tuple[str, str]]:
    """Yield (relpath, lang) for every file under root, sorted."""
    if not os.path.isdir(root):
        return []
    out: list[tuple[str, str]] = []
    stack: list[tuple[str, str]] = [(root, "")]
    while stack:
        dirpath, rel_prefix = stack.pop()
        try:
            with os.scandir(dirpath) as it:
                entries = list(it)
        except OSError:
            continue
        for entry in entries:
            name = entry.name
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if name in SKIP_DIRS or name.endswith(".egg-info"):
                        continue
                    sub_rel = f"{rel_prefix}/{name}" if rel_prefix else name
                    stack.append((entry.path, sub_rel))
                elif entry.is_file(follow_symlinks=False):
                    rel = f"{rel_prefix}/{name}" if rel_prefix else name
                    ext = os.path.splitext(name)[1].lower()
                    out.append((rel, LANG_BY_EXT.get(ext, "other")))
            except OSError:
                continue
    out.sort()
    return out


def discover_and_hash(
    root: str, include_parsed_bytes: bool = False
) -> list[tuple[str, str, int, str, bytes | None]]:
    """Walk `root` and compute LOC + SHA-256 (parallel Rayon in Rust when available)."""
    return accel.walk_and_hash(root, SKIP_DIRS, include_parsed_bytes=include_parsed_bytes)
