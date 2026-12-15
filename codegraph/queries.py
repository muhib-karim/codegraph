"""Graph queries backed by the in-memory CSR engine (Rust `codegraph_fast` or Python fallback)."""

from __future__ import annotations

from typing import Any

from . import accel

Rows = list[dict[str, Any]]

SYM_COLS = "s.id, s.qualname, s.kind, s.file, s.line, s.name, s.visibility, s.parent_id, s.entry_reason, s.lang"
CODE_KINDS = list(accel.CODE_KINDS)


class NotFound(Exception):
    pass


def _rows(conn: Any, q: str, params: dict[str, Any] | None = None) -> list[Any]:
    rows: list[Any] = conn.execute(q, params or {}).get_all()
    return rows


def _sym(row: Any) -> dict[str, Any]:
    return {"id": row[0], "qualname": row[1], "kind": row[2], "file": row[3], "line": row[4]}


def resolve_symbol(
    conn: Any,
    query: str,
    in_file: str = "",
    allow_external: bool = False,
    kinds: list[str] | None = None,
) -> list[Any]:
    """Map a user symbol string to Symbol rows. Accepts <path>::<qualname>, qualified or bare names,
    and Java fully-qualified names."""
    engine = accel.engine_from_conn(conn)
    rows: list[Any] = engine.resolve_symbol(query, in_file, allow_external, kinds)
    if rows:
        return rows
    raise NotFound(query)


def callers(
    conn: Any, query: str, in_file: str = "", depth: int = 1, scope: str = ""
) -> tuple[Rows, Rows]:
    engine = accel.engine_from_conn(conn)
    out = engine.callers(query, in_file, depth, scope)
    if out is None:
        raise NotFound(query)
    resolved: Rows = out[0]
    results: Rows = out[1]
    return resolved, results


def inherits(
    conn: Any,
    query: str,
    in_file: str = "",
    ancestors: bool = False,
    depth: int = 0,
    scope: str = "",
) -> tuple[Rows, Rows]:
    engine = accel.engine_from_conn(conn)
    out = engine.inherits(query, in_file, ancestors, depth, scope)
    if out is None:
        raise NotFound(query)
    resolved: Rows = out[0]
    results: Rows = out[1]
    return resolved, results


def dead_code(
    conn: Any, scope: str = "", kinds: list[str] | None = None, confidence: str = "all"
) -> Rows:
    engine = accel.engine_from_conn(conn)
    results: Rows = engine.dead_code(scope, kinds, confidence)
    return results


def blast(
    conn: Any, target: str, in_file: str = "", depth: int = 3, scope: str = ""
) -> tuple[Rows, Rows]:
    engine = accel.engine_from_conn(conn)
    err, resolved, results = engine.blast(target, in_file, depth, scope)
    if err is not None:
        raise NotFound(err)
    return resolved, results


def callees(conn: Any, target: str, in_file: str = "", scope: str = "") -> tuple[Rows, Rows]:
    """Direct outgoing calls: one row per (call site, target definition)."""
    engine = accel.engine_from_conn(conn)
    out = engine.callees(target, in_file, scope)
    if out is None:
        raise NotFound(target)
    resolved: Rows = out[0]
    results: Rows = out[1]
    return resolved, results


def search(conn: Any, query: str, kinds: list[str] | None = None, scope: str = "") -> Rows:
    """Case-insensitive substring search over symbol names (qualified names when the query
    contains a dot). Exact matches rank first, then prefixes, then other substrings."""
    engine = accel.engine_from_conn(conn)
    results: Rows = engine.search(query, kinds, scope)
    return results


def tarjan_scc(conn: Any) -> list[list[str]]:
    """Non-trivial strongly connected components (size >= 2) over CALLS/REFERENCES/INHERITS."""
    engine = accel.engine_from_conn(conn)
    sccs: list[list[str]] = engine.tarjan_scc()
    return sccs


def dead_islands(conn: Any, scope: str = "", kinds: list[str] | None = None) -> list[list[str]]:
    """Mutually-recursive SCCs (size >= 2) unreachable from outside or entry points."""
    engine = accel.engine_from_conn(conn)
    islands: list[list[str]] = engine.dead_islands(scope, kinds)
    return islands


def meta(conn: Any) -> dict[str, str]:
    return {k: v for k, v in _rows(conn, "MATCH (m:Meta) RETURN m.key, m.value")}
