"""Stage 3: write the resolved graph into LadybugDB (atomic bulk COPY from CSV)."""

from __future__ import annotations

import csv
import json
import os
import shutil
import tempfile
import uuid
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, Any

import ladybug as lb

from . import SCHEMA_VERSION, __version__

if TYPE_CHECKING:
    from .resolve import Graph

DDL = [
    "CREATE NODE TABLE File(path STRING, lang STRING, loc INT64, parsed BOOLEAN, package STRING, PRIMARY KEY(path))",
    "CREATE NODE TABLE Symbol(id STRING, name STRING, qualname STRING, kind STRING, lang STRING, file STRING, "
    "line INT64, end_line INT64, arity_min INT64, arity_max INT64, visibility STRING, is_static BOOLEAN, "
    "annotations STRING, parent_id STRING, entry_reason STRING, PRIMARY KEY(id))",
    "CREATE NODE TABLE Meta(key STRING, value STRING, PRIMARY KEY(key))",
    "CREATE REL TABLE DEFINES(FROM File TO Symbol)",
    "CREATE REL TABLE CONTAINS(FROM Symbol TO Symbol)",
    "CREATE REL TABLE CALLS(FROM Symbol TO Symbol, file STRING, line INT64, col INT64, confidence STRING, reason STRING)",
    "CREATE REL TABLE REFERENCES(FROM Symbol TO Symbol, file STRING, line INT64, col INT64, confidence STRING, reason STRING)",
    "CREATE REL TABLE INHERITS(FROM Symbol TO Symbol, file STRING, line INT64, kind STRING, confidence STRING)",
    "CREATE REL TABLE IMPORTS(FROM File TO File, line INT64, name STRING, confidence STRING)",
]


class GraphConnection:
    """Thin wrapper around a LadybugDB connection that caches a per-connection CSR engine."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self._cg_engine: Any = None
        self._cg_engine_rust: bool | None = None

    def _set_engine(self, engine: Any, is_rust: bool) -> None:
        self._cg_engine = engine
        self._cg_engine_rust = is_rust

    def execute(self, query: str, parameters: dict[str, Any] | None = None) -> Any:
        if parameters is None:
            return self._inner.execute(query)
        return self._inner.execute(query, parameters)

    def close(self) -> None:
        self._cg_engine = None
        self._cg_engine_rust = None
        if hasattr(self._inner, "close"):
            self._inner.close()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def _b(v: object) -> str:
    return "true" if v else "false"


def _remove_path(path: str) -> None:
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    elif os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass
    for suffix in (".wal", ".shadow"):
        side = path + suffix
        if os.path.exists(side):
            try:
                os.remove(side)
            except OSError:
                pass


def write(graph: Graph, db_path: str, meta: dict[str, Any]) -> None:
    abs_db = os.path.abspath(db_path)
    parent_dir = os.path.dirname(abs_db)
    os.makedirs(parent_dir, exist_ok=True)
    stage_db = f"{abs_db}.tmp.{os.getpid()}.{uuid.uuid4().hex[:8]}"
    tmp = tempfile.mkdtemp(prefix="codegraph-")
    try:

        def dump(name: str, rows: Iterable[Sequence[Any]], header: list[str] | None = None) -> str:
            p = os.path.join(tmp, name + ".csv")
            with open(p, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f, quoting=csv.QUOTE_MINIMAL)
                if header:
                    w.writerow(header)
                w.writerows(rows)
            return p

        files = [
            (fi.path, fi.lang, fi.loc, _b(fi.parsed), fi.package) for fi in graph.files.values()
        ]
        syms = [
            (
                s.id,
                s.name,
                s.qualname,
                s.kind,
                s.lang,
                s.file,
                s.line,
                s.end_line,
                s.arity_min,
                s.arity_max,
                s.visibility,
                _b(s.is_static),
                ",".join(s.annotations),
                s.parent_id or "",
                s.entry_reason,
            )
            for s in graph.symbols.values()
        ]
        defines = [(s.file, s.id) for s in graph.symbols.values() if s.file]
        contains = [(s.parent_id, s.id) for s in graph.symbols.values() if s.parent_id]
        calls = [(e.src, e.dst, e.file, e.line, e.col, e.confidence, e.reason) for e in graph.calls]
        refs = [(e.src, e.dst, e.file, e.line, e.col, e.confidence, e.reason) for e in graph.refs]
        inh = [(e.src, e.dst, e.file, e.line, e.kind, e.confidence) for e in graph.inherits]
        imps = sorted(set(graph.imports))
        meta_rows = [(k, v if isinstance(v, str) else json.dumps(v)) for k, v in meta.items()]
        meta_rows += [("schema_version", str(SCHEMA_VERSION)), ("codegraph_version", __version__)]

        db = lb.Database(stage_db, buffer_pool_size=64 * 1024 * 1024, max_num_threads=2)
        conn = lb.Connection(db)
        try:
            for stmt in DDL:
                conn.execute(stmt)
            for table, rows in (
                ("File", files),
                ("Symbol", syms),
                ("Meta", meta_rows),
                ("DEFINES", defines),
                ("CONTAINS", contains),
                ("CALLS", calls),
                ("REFERENCES", refs),
                ("INHERITS", inh),
                ("IMPORTS", imps),
            ):
                if rows:
                    p = dump(table, rows)
                    # Explicit dialect: auto-detection samples early rows and turns quoting off
                    # when none of them is quoted, which splits a later quoted field.
                    conn.execute(
                        f"COPY {table} FROM '{p}' "
                        "(HEADER=false, AUTO_DETECT=false, DELIM=',', QUOTE='\"', ESCAPE='\"')"
                    )
        finally:
            if hasattr(conn, "close"):
                conn.close()
            if hasattr(db, "close"):
                db.close()

        # Atomically replace the target snapshot once the staging database is flushed and closed.
        for suffix in (".wal", ".shadow"):
            if os.path.exists(stage_db + suffix):
                try:
                    os.remove(stage_db + suffix)
                except OSError:
                    pass
        if os.path.isdir(abs_db):
            shutil.rmtree(abs_db)
        os.replace(stage_db, abs_db)
        for suffix in (".wal", ".shadow"):
            if os.path.exists(abs_db + suffix):
                try:
                    os.remove(abs_db + suffix)
                except OSError:
                    pass
    except BaseException:
        _remove_path(stage_db)
        raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def connect(db_path: str, read_only: bool = True) -> tuple[Any, GraphConnection]:
    if not os.path.exists(db_path):
        raise FileNotFoundError(db_path)
    db = lb.Database(
        db_path, read_only=read_only, buffer_pool_size=64 * 1024 * 1024, max_num_threads=2
    )
    return db, GraphConnection(lb.Connection(db))
