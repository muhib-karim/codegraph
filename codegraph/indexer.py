"""Orchestrates stages 0-3."""

from __future__ import annotations

import datetime as _dt
import os
import subprocess
import time
from collections import Counter
from typing import Any

from . import extract_java, extract_python, extract_ts, jsconfig, store
from .discover import PARSED_LANGS, discover_and_hash
from .model import FileInfo
from .resolve import Graph, Resolver

EXTRACTORS = {
    "python": extract_python.extract,
    "java": extract_java.extract,
    "javascript": extract_ts.extract,
    "typescript": extract_ts.extract,
}


def build(root: str) -> tuple[Graph, list[str]]:
    files: dict[str, FileInfo] = {}
    errors: list[str] = []
    for rel, lang, loc, digest, src in discover_and_hash(root, include_parsed_bytes=True):
        if lang in PARSED_LANGS:
            try:
                if src is None:
                    with open(os.path.join(root, rel), "rb") as fh:
                        src = fh.read()
                files[rel] = EXTRACTORS[lang](rel, src)
                files[rel].content_hash = digest
                continue
            except Exception as e:  # keep indexing; record the failure
                errors.append(f"{rel}: {type(e).__name__}: {e}")
        files[rel] = FileInfo(path=rel, lang=lang, loc=loc, parsed=False, content_hash=digest)
    graph = Resolver(files, jsconfig.load(root)).run()
    return graph, errors


def git_head(root: str) -> str:
    try:
        return subprocess.run(
            ["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10
        ).stdout.strip()
    except Exception:
        return ""


def index(root: str, db_path: str) -> dict[str, Any]:
    t0 = time.time()
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        # os.walk yields nothing for a missing path, which would "index" an empty repo
        # and create <root>/.codegraph for a mistyped name
        raise NotADirectoryError(root)
    graph, errors = build(root)
    langs = Counter(fi.lang for fi in graph.files.values())
    parsed = Counter(fi.lang for fi in graph.files.values() if fi.parsed)
    kinds = Counter(s.kind for s in graph.symbols.values())
    stats = {
        "files": len(graph.files),
        "files_by_lang": dict(langs),
        "parsed_by_lang": dict(parsed),
        "unparsed_code_files": sorted(
            p
            for p, fi in graph.files.items()
            if not fi.parsed and fi.lang in ("kotlin", "shell", "smali", "go", "rust", "c", "cpp")
        ),
        "symbols_by_kind": dict(kinds),
        "calls": len(graph.calls),
        "references": len(graph.refs),
        "inherits": len(graph.inherits),
        "imports_internal": len(set(graph.imports)),
        "resolution": dict(graph.stats),
        "parse_errors": errors,
        "files_with_syntax_errors": sorted(p for p, fi in graph.files.items() if fi.syntax_error),
    }
    meta = {
        "repo_root": root,
        "repo_commit": git_head(root),
        "indexed_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "stats": stats,
        "file_hashes": {p: fi.content_hash for p, fi in graph.files.items()},
    }
    store.write(graph, db_path, meta)
    stats["seconds"] = round(time.time() - t0, 2)
    return stats
