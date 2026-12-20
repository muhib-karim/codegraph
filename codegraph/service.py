"""Typed, read-only graph boundary shared by MCP and the evaluation runner."""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from typing import Any

from . import SCHEMA_VERSION, accel, queries, store
from .discover import discover

Record = dict[str, Any]


class GraphService:
    def __init__(self, db_path: str) -> None:
        self.db, self.conn = store.connect(db_path)
        self.meta = queries.meta(self.conn)
        if self.meta.get("schema_version") != str(SCHEMA_VERSION):
            self.close()
            raise ValueError("Unsupported graph schema; rebuild the index")
        self.root = Path(self.meta["repo_root"]).resolve()
        self.files: dict[str, Record] = {
            p: {
                "file": p,
                "line": 1,
                "citation": f"{p}:1",
                "language": lang,
                "parsed": parsed,
                "loc": loc,
                "confidence": "not_applicable",
            }
            for p, lang, parsed, loc in self.conn.execute(
                "MATCH (f:File) RETURN f.path, f.lang, f.parsed, f.loc ORDER BY f.path"
            ).get_all()
        }
        # Precompute directory prefixes for O(1) scope/prefix path validation.
        self._dir_prefixes: set[str] = set()
        for p in self.files:
            idx = p.find("/")
            while idx != -1:
                self._dir_prefixes.add(p[:idx])
                idx = p.find("/", idx + 1)

    def close(self) -> None:
        self.conn.close()
        self.db.close()

    def __enter__(self) -> GraphService:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def path(self, value: str, *, prefix: bool = False) -> None:
        """Reject traversal, absolute paths, unindexed paths and symlink escapes."""
        if not value:
            return
        parts = PurePosixPath(value).parts
        if (
            len(value) > 512
            or value.startswith("/")
            or "\\" in value
            or ":" in value
            or ".." in parts
            or ".git" in parts
            or "\x00" in value
        ):
            raise ValueError("Use a path inside the indexed repository")
        normalized = value.rstrip("/")
        if not (self.root / normalized).resolve().is_relative_to(self.root):
            raise ValueError("Path escapes the indexed repository")
        if normalized not in self.files and not (prefix and normalized in self._dir_prefixes):
            raise ValueError("Path is not in the indexed repository")

    @staticmethod
    def page(rows: list[Record], limit: int, offset: int) -> Record:
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError("limit must be 1..100 and offset must be nonnegative")
        more = offset + limit < len(rows)
        return {
            "results": rows[offset : offset + limit],
            "total": len(rows),
            "next_offset": offset + limit if more else None,
            "truncated": more,
        }

    def query(
        self,
        kind: str,
        target: str = "",
        *,
        in_file: str = "",
        scope: str = "",
        depth: int = 1,
        ancestors: bool = False,
        kinds: list[str] | None = None,
        confidence: str = "all",
        limit: int = 100,
        offset: int = 0,
        cursor: str = "",
    ) -> Record:
        self.path(in_file)
        self.path(scope, prefix=True)
        if not 1 <= depth <= 10:
            raise ValueError("depth must be 1..10")
        if not 0 < len(target) <= 512 and kind != "dead-code":
            raise ValueError("A target of 1..512 characters is required")
        if kind == "search":
            pass  # a name fragment, never a path
        elif "::" in target:
            self.path(target.split("::", 1)[0])
        elif "/" in target or "\\" in target or target.startswith(".") or ":" in target:
            self.path(target)
        if kinds and any(k not in queries.CODE_KINDS for k in kinds):
            raise ValueError("Unknown symbol kind")
        if confidence not in ("all", "likely", "possible"):
            raise ValueError("Unknown dead-code confidence")
        resolved: list[Record]
        results: list[Record]
        if kind == "find":
            resolved = [queries._sym(r) for r in queries.resolve_symbol(self.conn, target, in_file)]
            results = [
                {
                    **r,
                    "symbol": r["id"],
                    "citation": f"{r['file']}:{r['line']}",
                    "confidence": "exact",
                    "reason": "definition",
                }
                for r in resolved
                if not scope
                or r["file"] == scope.rstrip("/")
                or r["file"].startswith(scope.rstrip("/") + "/")
            ]
        elif kind == "callers":
            resolved, results = queries.callers(self.conn, target, in_file, depth, scope)
        elif kind == "callees":
            resolved, results = queries.callees(self.conn, target, in_file, scope)
        elif kind == "search":
            resolved, results = [], queries.search(self.conn, target, kinds, scope)
        elif kind == "inherits":
            resolved, results = queries.inherits(
                self.conn, target, in_file, ancestors, depth, scope
            )
        elif kind in ("blast", "impact"):
            resolved, results = queries.blast(self.conn, target, in_file, depth, scope)
        elif kind == "dead-code":
            resolved, results = [], queries.dead_code(self.conn, scope, kinds, confidence)
        else:
            raise ValueError("Unknown query kind")
        # Guard stored paths as well as selectors, including post-index symlink replacement,
        # checking each distinct file once per query to avoid O(results) realpath syscalls.
        checked: set[str] = set()
        for row in results:
            fpath = row["file"]
            if fpath not in checked:
                self.path(fpath)
                checked.add(fpath)
        if cursor:
            if kind not in queries.KEYSET_KINDS:
                raise ValueError(f"{kind} does not support cursor pagination")
            paged = queries.keyset_page(kind, results, limit, cursor)
            return {
                "schema_version": SCHEMA_VERSION,
                "command": kind,
                "resolved": resolved,
                "depth": depth,
                "results": paged["results"],
                "total": paged["total"],
                "next_offset": paged["offset"] + limit if paged["truncated"] else None,
                "next_cursor": paged["next_cursor"],
                "truncated": paged["truncated"],
            }
        page = self.page(results, limit, offset)
        if kind in queries.KEYSET_KINDS and page["truncated"] and page["results"]:
            page["next_cursor"] = queries.encode_cursor(
                kind, queries.row_key(kind, page["results"][-1])
            )
        return {
            "schema_version": SCHEMA_VERSION,
            "command": kind,
            "resolved": resolved,
            "depth": depth,
            **page,
        }

    def status(self, limit: int = 100, offset: int = 0) -> Record:
        hashes: dict[str, str] = json.loads(self.meta.get("file_hashes", "{}"))
        changed_set: set[str] = set()
        to_hash: list[str] = []
        for name in hashes:
            try:
                self.path(name)
                to_hash.append(name)
            except (OSError, ValueError):
                changed_set.add(name)
        if to_hash:
            for name, digest in accel.hash_files(str(self.root), to_hash):
                if digest is None or digest != hashes[name]:
                    changed_set.add(name)
        current = {p for p, _ in discover(str(self.root))}
        added = sorted(current - self.files.keys())
        missing_set = self.files.keys() - current
        missing = sorted(missing_set)
        stale = bool(changed_set or added or missing_set) if hashes else None
        results = [
            {**r, "changed": r["file"] in changed_set, "missing": r["file"] in missing_set}
            for r in self.files.values()
        ]
        stats = json.loads(self.meta.get("stats", "{}"))
        return {
            "schema_version": SCHEMA_VERSION,
            "indexed_at": self.meta.get("indexed_at"),
            "stats": stats,
            "snapshot_stale": stale,
            "staleness_method": "sha256" if hashes else "unknown (reindex to enable hashes)",
            "changed_files": sorted(changed_set),
            "added_files": added,
            "missing_files": missing,
            "parsed_files": sum(bool(r["parsed"]) for r in results),
            "indexed_files": len(results),
            **self.page(results, limit, offset),
        }
