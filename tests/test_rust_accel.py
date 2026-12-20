"""Parity, corner-case, and resilience tests for the Rust/Python CSR accelerator."""

from __future__ import annotations

import os
import shutil
import threading
from pathlib import Path

import pytest

from codegraph import accel, queries, store
from codegraph.discover import SKIP_DIRS, discover, discover_and_hash
from codegraph.explorer_data import BadRequest, Explorer
from codegraph.indexer import index
from codegraph.service import GraphService

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize(
    ("fixture", "sym", "cls_sym", "search_q"),
    [
        ("mini", "make", "Shape", "area"),
        ("web", "scale", "Shape", "area"),
        ("workflow", "checkout", "BaseProcessor", "proc"),
        ("workflow_ts", "checkout", "Preview", "price"),
    ],
)
def test_rust_vs_python_full_query_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fixture: str,
    sym: str,
    cls_sym: str | None,
    search_q: str,
) -> None:
    db_path = tmp_path / f"{fixture}.lbug"
    index(str(FIXTURES / fixture), str(db_path))

    def snapshot() -> dict[str, object]:
        db, conn = store.connect(str(db_path))
        try:
            snap: dict[str, object] = {
                "resolve": queries.resolve_symbol(conn, sym),
                "callers1": queries.callers(conn, sym, depth=1),
                "callers3": queries.callers(conn, sym, depth=3),
                "callees": queries.callees(conn, sym),
                "dead_all": queries.dead_code(conn, confidence="all"),
                "dead_likely": queries.dead_code(conn, confidence="likely"),
                "dead_possible": queries.dead_code(conn, confidence="possible"),
                "search": queries.search(conn, search_q),
                "search_dot": queries.search(conn, "Circle.area"),
                "scc": queries.tarjan_scc(conn),
                "dead_islands": queries.dead_islands(conn),
            }
            if cls_sym is not None:
                snap["inherits_down"] = queries.inherits(conn, cls_sym, ancestors=False, depth=0)
                snap["inherits_up"] = queries.inherits(conn, cls_sym, ancestors=True, depth=0)
                snap["blast_cls"] = queries.blast(conn, cls_sym, depth=3)
            return snap
        finally:
            conn.close()
            db.close()

    monkeypatch.delenv("CODEGRAPH_DISABLE_RUST", raising=False)
    rust_out = snapshot()
    monkeypatch.setenv("CODEGRAPH_DISABLE_RUST", "1")
    py_out = snapshot()
    assert rust_out == py_out


def test_inherits_ancestors_and_file_blast_parity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "mini.lbug"
    index(str(FIXTURES / "mini"), str(db_path))

    def run_all() -> dict[str, object]:
        db, conn = store.connect(str(db_path))
        try:
            return {
                "anc": queries.inherits(conn, "Ring", ancestors=True, depth=0),
                "anc1": queries.inherits(conn, "Ring", ancestors=True, depth=1),
                "java_fqn": queries.resolve_symbol(conn, "demo.Dog"),
                "dot_suffix": queries.resolve_symbol(conn, "Circle.area"),
                "file_blast": queries.blast(conn, "pkg/shapes.py", depth=3),
                "scoped_callers": queries.callers(conn, "make", depth=2, scope="app.py"),
            }
        finally:
            conn.close()
            db.close()

    monkeypatch.delenv("CODEGRAPH_DISABLE_RUST", raising=False)
    r_out = run_all()
    monkeypatch.setenv("CODEGRAPH_DISABLE_RUST", "1")
    p_out = run_all()
    assert r_out == p_out


def test_walk_and_hash_parity_and_symlink_skip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "repo"
    (repo / "pkg").mkdir(parents=True)
    (repo / "node_modules").mkdir()
    (repo / "demo.egg-info").mkdir()
    (repo / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (repo / "pkg" / "b.ts").write_text("export const v = 2;", encoding="utf-8")
    (repo / "node_modules" / "skip.js").write_text("x", encoding="utf-8")
    (repo / "demo.egg-info" / "PKG-INFO").write_text("x", encoding="utf-8")
    if hasattr(os, "symlink"):
        os.symlink(repo / "a.py", repo / "link.py")

    monkeypatch.delenv("CODEGRAPH_DISABLE_RUST", raising=False)
    rust_walk = discover_and_hash(str(repo), include_parsed_bytes=True)
    rust_hashes = accel.hash_files(str(repo), ["a.py", "pkg/b.ts", "missing.py"])
    rust_scan = accel.prescan_identifiers(b"def compute_val(x):\n    return x + 1\n")

    monkeypatch.setenv("CODEGRAPH_DISABLE_RUST", "1")
    py_walk = discover_and_hash(str(repo), include_parsed_bytes=True)
    py_hashes = accel.hash_files(str(repo), ["a.py", "pkg/b.ts", "missing.py"])
    py_scan = accel.prescan_identifiers(b"def compute_val(x):\n    return x + 1\n")

    assert rust_walk == py_walk
    assert [row[0] for row in rust_walk] == ["a.py", "pkg/b.ts"]
    assert rust_hashes == py_hashes
    assert rust_hashes[2] == ("missing.py", None)
    assert rust_scan == py_scan
    assert discover(str(repo)) == [("a.py", "python"), ("pkg/b.ts", "typescript")]
    assert discover(str(tmp_path / "does-not-exist")) == []
    with pytest.raises(ValueError, match="not a directory"):
        accel.walk_and_hash(str(tmp_path / "does-not-exist"), SKIP_DIRS)


def test_tarjan_scc_and_dead_islands_parity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "cycles"
    repo.mkdir()
    (repo / "app.py").write_text(
        "def entry():\n"
        "    return live_a()\n\n"
        "def live_a():\n"
        "    return live_b()\n\n"
        "def live_b():\n"
        "    return live_a()\n\n"
        "def _dead_ping():\n"
        "    return _dead_pong()\n\n"
        "def _dead_pong():\n"
        "    return _dead_ping()\n",
        encoding="utf-8",
    )
    db_path = tmp_path / "graph.lbug"
    index(str(repo), str(db_path))

    for disable in ("0", "1"):
        monkeypatch.setenv("CODEGRAPH_DISABLE_RUST", disable)
        db, conn = store.connect(str(db_path))
        try:
            sccs = queries.tarjan_scc(conn)
            islands = queries.dead_islands(conn)
            assert ["app.py::_dead_ping/0", "app.py::_dead_pong/0"] in sccs
            assert ["app.py::live_a/0", "app.py::live_b/0"] in sccs
            assert ["app.py::_dead_ping/0", "app.py::_dead_pong/0"] in islands
            assert ["app.py::live_a/0", "app.py::live_b/0"] not in islands
        finally:
            conn.close()
            db.close()


def test_atomic_store_write_preserves_existing_db_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "graph.lbug"
    index(str(FIXTURES / "mini"), str(db_path))
    original_bytes = db_path.read_bytes()

    class BrokenGraph:
        files = {}
        symbols = {}
        calls = []
        refs = []
        inherits = []
        imports = []

    def boom(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("simulated crash during bulk load")

    monkeypatch.setattr(store.lb, "Database", boom)
    with pytest.raises(RuntimeError, match="simulated crash"):
        store.write(BrokenGraph(), str(db_path), {})  # type: ignore[arg-type]

    assert db_path.exists()
    assert db_path.read_bytes() == original_bytes
    assert not list(tmp_path.glob("graph.lbug.tmp.*"))


def test_concurrent_reader_sees_old_or_new_snapshot_never_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reader opening the DB while index() rebuilds sees a complete old or new graph."""
    repo = tmp_path / "repo"
    repo.mkdir()
    app = repo / "app.py"

    def source(callers: int) -> str:
        lines = ["def make():", "    return 1", ""]
        for i in range(callers):
            lines += ["", f"def caller_{i}():", "    return make()", ""]
        return "\n".join(lines)

    def expected_callers(text: str) -> int:
        return text.count("return make()")

    generations = [2, 6, 2, 6, 2, 6, 2, 6]
    app.write_text(source(generations[0]))
    db_path = tmp_path / "graph.lbug"
    index(str(repo), str(db_path))

    stop = threading.Event()
    anomalies: list[str] = []
    reads = 0
    reads_lock = threading.Lock()

    def reader() -> None:
        nonlocal reads
        while not stop.is_set():
            try:
                with GraphService(str(db_path)) as svc:
                    res = svc.query("callers", "make")
                rows = res["results"]
                count = len(rows)
                if count not in generations:
                    anomalies.append(f"partial snapshot: {count} caller rows")
                elif res["total"] != count:
                    anomalies.append(f"total {res['total']} != rows {count}")
                else:
                    # All rows must come from one generation of the source file.
                    cites = sorted(r["citation"] for r in rows)
                    if len(set(cites)) != count:
                        anomalies.append(f"duplicate citations: {cites}")
                    max_line = max(int(c.split(":")[1]) for c in cites)
                    expected_max = 6 + (count - 1) * 4
                    if max_line != expected_max:
                        anomalies.append(f"mixed snapshot: {cites}")
                with reads_lock:
                    reads += 1
            except Exception as e:  # a reader must never fail mid-rebuild
                anomalies.append(f"{type(e).__name__}: {e}")

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    try:
        for count in generations[1:]:
            app.write_text(source(count))
            index(str(repo), str(db_path))
    finally:
        stop.set()
        thread.join(timeout=30)
    assert reads > 0
    assert not anomalies, anomalies[:5]
    with GraphService(str(db_path)) as svc:
        final = svc.query("callers", "make")
    assert final["total"] == expected_callers(source(generations[-1]))


def test_service_prefix_and_status_both_engines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "mini"
    shutil.copytree(FIXTURES / "mini", repo)
    db_path = tmp_path / "graph.lbug"
    index(str(repo), str(db_path))

    for disable in ("0", "1"):
        monkeypatch.setenv("CODEGRAPH_DISABLE_RUST", disable)
        with GraphService(str(db_path)) as svc:
            st = svc.status()
            assert st["snapshot_stale"] is False
            res = svc.query("callers", "make", scope="app.py")
            assert res["total"] == 2
            res_pkg = svc.query("inherits", "Shape", depth=2, scope="pkg")
            assert res_pkg["total"] == 2
            with pytest.raises(ValueError, match="not in the indexed repository"):
                svc.path("nonexistent_dir", prefix=True)


def test_explorer_source_rejects_nul_byte(tmp_path: Path) -> None:
    db_path = tmp_path / "graph.lbug"
    index(str(FIXTURES / "mini"), str(db_path))
    exp = Explorer(str(db_path))
    try:
        with pytest.raises(BadRequest, match="Invalid path"):
            exp.source("app.py\x00.txt", 1, 2)
    finally:
        exp.close()
