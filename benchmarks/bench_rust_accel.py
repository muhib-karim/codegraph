#!/usr/bin/env python3
"""Reproducible benchmark: Baseline (serial walk + Cypher queries) vs Optimized Python vs Rust `codegraph_fast`.

Generates a realistic multi-language repository (Python + TypeScript) with deep call chains,
class hierarchies, dead helpers, and mutually-recursive dead islands, then benchmarks:
  1. Repository discovery + SHA-256 hashing (`walk_and_hash`)
  2. Pass-2 name/call/inheritance resolution (`Resolver.run`)
  3. Core graph queries (`callers`, `callees`, `inherits`, `impact`/blast depth 3, `dead_code`, `search`)
  4. Tarjan SCC / dead-island cycle detection (`tarjan_scc`, `dead_islands`)
  5. `GraphService.status()` SHA-256 staleness verification

Run:
    python benchmarks/bench_rust_accel.py
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import statistics
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from codegraph import accel, queries, store
from codegraph.discover import SKIP_DIRS
from codegraph.indexer import index
from codegraph.service import GraphService


def generate_synthetic_repo(root: Path, num_modules: int = 300) -> dict[str, int]:
    """Generate a realistic multi-package Python + TypeScript repository."""
    (root / "pypkg").mkdir(parents=True, exist_ok=True)
    (root / "tsapp").mkdir(parents=True, exist_ok=True)
    (root / "docs").mkdir(parents=True, exist_ok=True)

    # Core hub module
    (root / "pypkg" / "__init__.py").write_text("", encoding="utf-8")
    (root / "pypkg" / "core.py").write_text(
        "class BaseService:\n"
        "    def run(self, x):\n"
        "        return hub_dispatch(x)\n\n"
        "def hub_dispatch(x):\n"
        "    return _normalize(x)\n\n"
        "def _normalize(x):\n"
        "    return x\n",
        encoding="utf-8",
    )

    for i in range(num_modules):
        prev = f"mod_{i - 1}" if i > 0 else "core"
        prev_cls = f"Service{i - 1}" if i > 0 else "BaseService"
        body = (
            f"from .{prev} import {prev_cls}\n"
            f"from .core import hub_dispatch\n\n"
            f"class Service{i}({prev_cls if i % 6 != 0 else 'BaseService'}):\n"
            f"    def step_{i}(self, v):\n"
            f"        return hub_dispatch(v)\n"
            f"    def _unused_method_{i}(self):\n"
            f"        return {i}\n\n"
            f"def entry_{i}(v):\n"
            f"    svc = Service{i}()\n"
            f"    return svc.step_{i}(v)\n\n"
            f"def helper_{i}(v):\n"
            f"    return entry_{i}(v)\n\n"
            f"def _dead_leaf_{i}():\n"
            f"    return {i}\n\n"
            f"def _dead_cycle_a_{i}():\n"
            f"    return _dead_cycle_b_{i}()\n\n"
            f"def _dead_cycle_b_{i}():\n"
            f"    return _dead_cycle_a_{i}()\n"
        )
        (root / "pypkg" / f"mod_{i}.py").write_text(body, encoding="utf-8")

    # Add TypeScript modules + non-code files for realistic walker/hasher workload
    (root / "tsapp" / "core.ts").write_text(
        "export class BaseWidget {\n"
        "  render(x: number): number { return coreEmit(x); }\n"
        "}\n"
        "export function coreEmit(x: number): number { return x + 1; }\n",
        encoding="utf-8",
    )
    for i in range(num_modules // 2):
        (root / "tsapp" / f"widget_{i}.ts").write_text(
            f"import {{ BaseWidget, coreEmit }} from './core';\n"
            f"export class Widget{i} extends BaseWidget {{\n"
            f"  draw(n: number): number {{ return coreEmit(n); }}\n"
            f"}}\n"
            f"export function useWidget{i}(n: number): number {{\n"
            f"  const w = new Widget{i}();\n"
            f"  return w.draw(n);\n"
            f"}}\n",
            encoding="utf-8",
        )
    for i in range(num_modules):
        (root / "docs" / f"note_{i}.md").write_text(
            f"# Module {i}\n\n" + ("Documentation line.\n" * 40), encoding="utf-8"
        )

    total_files = sum(1 for p in root.rglob("*") if p.is_file())
    return {"files": total_files, "py_modules": num_modules, "ts_modules": num_modules // 2}


def _baseline_walk_and_hash(root: str) -> list[tuple[str, str, int, str]]:
    """Pre-optimization baseline: serial os.walk + per-file open + sha256."""
    out: list[tuple[str, str, int, str]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info")
        )
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            if os.path.islink(full):
                continue
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            with open(full, "rb") as fh:
                src = fh.read()
            loc = src.count(b"\n") + (0 if src.endswith(b"\n") or not src else 1)
            out.append((rel, os.path.splitext(fn)[1].lower(), loc, hashlib.sha256(src).hexdigest()))
    return sorted(out)


def _baseline_cypher_callers(conn: Any, query: str, depth: int = 1) -> int:
    """Pre-optimization baseline: direct LadybugDB Cypher per-hop callers."""
    targets = conn.execute(
        "MATCH (s:Symbol) WHERE s.kind IN $kinds AND s.qualname = $q RETURN s.id",
        {"kinds": queries.CODE_KINDS, "q": query},
    ).get_all()
    frontier = {t[0] for t in targets}
    visited = set(frontier)
    seen: set[tuple[str, str, int]] = set()
    for _ in range(depth):
        nxt: set[str] = set()
        for rel in ("CALLS", "REFERENCES"):
            rows = conn.execute(
                f"MATCH (c:Symbol)-[r:{rel}]->(t:Symbol) WHERE t.id IN $ids "
                "RETURN c.id, r.file, r.line",
                {"ids": list(frontier)},
            ).get_all()
            for cid, sf, sl in rows:
                seen.add((cid, sf, sl))
                if cid not in visited:
                    visited.add(cid)
                    nxt.add(cid)
        frontier = nxt
        if not frontier:
            break
    return len(seen)


def _baseline_cypher_blast(conn: Any, query: str, depth: int = 3) -> int:
    """Pre-optimization baseline: direct LadybugDB Cypher multi-hop blast."""
    targets = conn.execute(
        "MATCH (s:Symbol) WHERE s.kind IN $kinds AND s.qualname = $q RETURN s.id, s.kind, s.file, s.qualname",
        {"kinds": queries.CODE_KINDS, "q": query},
    ).get_all()
    start = {t[0] for t in targets}
    for tid, kind, fpath, qn in list(targets):
        if kind in ("class", "interface", "enum", "record"):
            for r in conn.execute(
                "MATCH (s:Symbol) WHERE starts_with(s.id, $pfx) RETURN s.id",
                {"pfx": f"{fpath}::{qn}."},
            ).get_all():
                start.add(r[0])
    frontier = set(start)
    visited = set(start)
    seen: set[tuple[str, str, int]] = set()
    for _ in range(depth):
        nxt: set[str] = set()
        for rel in ("CALLS", "REFERENCES", "INHERITS"):
            if rel == "INHERITS":
                q = "MATCH (c:Symbol)-[r:INHERITS]->(t:Symbol) WHERE t.id IN $ids RETURN c.id, c.file, c.line"
            else:
                q = f"MATCH (c:Symbol)-[r:{rel}]->(t:Symbol) WHERE t.id IN $ids RETURN c.id, r.file, r.line"
            for cid, sf, sl in conn.execute(q, {"ids": list(frontier)}).get_all():
                if cid in start:
                    continue
                seen.add((cid, sf, sl))
                if cid not in visited:
                    visited.add(cid)
                    nxt.add(cid)
        frontier = nxt
        if not frontier:
            break
    return len(seen)


def _baseline_cypher_dead_code(conn: Any) -> int:
    """Pre-optimization baseline: N+1 Cypher queries per candidate symbol."""
    cands = conn.execute(
        "MATCH (s:Symbol) WHERE s.kind IN $kinds AND coalesce(s.entry_reason, '') = '' "
        "AND NOT s.qualname CONTAINS '$anon' "
        "AND NOT EXISTS { MATCH (x:Symbol)-[:CALLS]->(s) WHERE x.id <> s.id } "
        "AND NOT EXISTS { MATCH (x:Symbol)-[:REFERENCES]->(s) WHERE x.id <> s.id } "
        "AND NOT EXISTS { MATCH (:Symbol)-[:INHERITS]->(s) } "
        "RETURN s.id, s.qualname, s.kind, s.file, s.parent_id",
        {"kinds": queries.CODE_KINDS},
    ).get_all()
    count = 0
    for sid, qn, kind, fpath, parent in cands:
        if kind in ("class", "interface", "enum", "record"):
            outside = conn.execute(
                "MATCH (x:Symbol)-[r:CALLS|REFERENCES]->(m:Symbol) "
                "WHERE (m.id = $id OR starts_with(m.id, $pfx)) "
                "AND NOT (x.id = $id OR starts_with(x.id, $pfx)) RETURN count(*)",
                {"id": sid, "pfx": f"{fpath}::{qn}."},
            ).get_all()
            if outside and outside[0][0] > 0:
                continue
            entry = conn.execute(
                "MATCH (m:Symbol) WHERE starts_with(m.id, $pfx) "
                "AND coalesce(m.entry_reason, '') <> '' AND m.entry_reason <> 'init-private' "
                "RETURN count(*)",
                {"pfx": f"{fpath}::{qn}."},
            ).get_all()
            if entry and entry[0][0] > 0:
                continue
        if parent:
            conn.execute("MATCH (p:Symbol {id: $id}) RETURN p.kind", {"id": parent}).get_all()
        count += 1
    return count


def _baseline_cypher_search(conn: Any, query: str) -> int:
    rows = conn.execute(
        "MATCH (s:Symbol) WHERE s.kind IN $kinds AND lower(s.name) CONTAINS $q RETURN s.id",
        {"kinds": queries.CODE_KINDS, "q": query.lower()},
    ).get_all()
    return len(rows)


def bench_ms(fn: Callable[[], Any], runs: int = 10, warmup: int = 1) -> float:
    for _ in range(warmup):
        fn()
    samples: list[float] = []
    for _ in range(runs):
        t0 = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - t0) * 1000.0)
    return round(statistics.median(samples), 3)


def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="cg-rust-bench-"))
    try:
        repo = tmp / "synth_repo"
        meta = generate_synthetic_repo(repo, num_modules=600)
        db = tmp / "graph.lbug"
        stats = index(str(repo), str(db))
        sym_count = sum(stats["symbols_by_kind"].values())
        edge_count = stats["calls"] + stats["references"] + stats["inherits"]

        results: dict[str, dict[str, float]] = {}

        # 1. Walk & hash
        base_walk = bench_ms(lambda: _baseline_walk_and_hash(str(repo)), runs=5)
        os.environ["CODEGRAPH_DISABLE_RUST"] = "1"
        py_walk = bench_ms(lambda: accel.walk_and_hash(str(repo), SKIP_DIRS, False), runs=5)
        os.environ.pop("CODEGRAPH_DISABLE_RUST", None)
        rust_walk = bench_ms(lambda: accel.walk_and_hash(str(repo), SKIP_DIRS, False), runs=5)
        results["walk_and_hash"] = {
            "baseline_ms": base_walk,
            "opt_python_ms": py_walk,
            "rust_ms": rust_walk,
            "speedup_vs_baseline": round(base_walk / max(rust_walk, 1e-6), 2),
        }

        # 2. Queries: Baseline Cypher vs Optimized Python CSR vs Rust CSR
        db_h, conn = store.connect(str(db))
        try:
            raw_conn = conn._inner
            base_callers = bench_ms(
                lambda: _baseline_cypher_callers(raw_conn, "hub_dispatch", 2), runs=7
            )
            base_blast = bench_ms(
                lambda: _baseline_cypher_blast(raw_conn, "BaseService", 3), runs=5
            )
            base_dead = bench_ms(lambda: _baseline_cypher_dead_code(raw_conn), runs=3, warmup=1)
            base_search = bench_ms(lambda: _baseline_cypher_search(raw_conn, "step"), runs=7)

            # Warm optimized Python engine
            os.environ["CODEGRAPH_DISABLE_RUST"] = "1"
            py_callers = bench_ms(lambda: queries.callers(conn, "hub_dispatch", depth=2), runs=15)
            py_blast = bench_ms(lambda: queries.blast(conn, "BaseService", depth=3), runs=15)
            py_dead = bench_ms(lambda: queries.dead_code(conn), runs=15)
            py_search = bench_ms(lambda: queries.search(conn, "step"), runs=15)
            py_scc = bench_ms(lambda: queries.tarjan_scc(conn), runs=10)

            # Warm Rust engine
            os.environ.pop("CODEGRAPH_DISABLE_RUST", None)
            rust_callers = bench_ms(lambda: queries.callers(conn, "hub_dispatch", depth=2), runs=15)
            rust_blast = bench_ms(lambda: queries.blast(conn, "BaseService", depth=3), runs=15)
            rust_dead = bench_ms(lambda: queries.dead_code(conn), runs=15)
            rust_search = bench_ms(lambda: queries.search(conn, "step"), runs=15)
            rust_scc = bench_ms(lambda: queries.tarjan_scc(conn), runs=10)

            results["callers_depth2"] = {
                "baseline_ms": base_callers,
                "opt_python_ms": py_callers,
                "rust_ms": rust_callers,
                "speedup_vs_baseline": round(base_callers / max(rust_callers, 1e-6), 2),
            }
            results["blast_depth3"] = {
                "baseline_ms": base_blast,
                "opt_python_ms": py_blast,
                "rust_ms": rust_blast,
                "speedup_vs_baseline": round(base_blast / max(rust_blast, 1e-6), 2),
            }
            results["dead_code"] = {
                "baseline_ms": base_dead,
                "opt_python_ms": py_dead,
                "rust_ms": rust_dead,
                "speedup_vs_baseline": round(base_dead / max(rust_dead, 1e-6), 2),
            }
            results["search"] = {
                "baseline_ms": base_search,
                "opt_python_ms": py_search,
                "rust_ms": rust_search,
                "speedup_vs_baseline": round(base_search / max(rust_search, 1e-6), 2),
            }
            results["tarjan_scc"] = {
                "baseline_ms": py_scc,
                "opt_python_ms": py_scc,
                "rust_ms": rust_scc,
                "speedup_vs_baseline": round(py_scc / max(rust_scc, 1e-6), 2),
            }
        finally:
            conn.close()
            db_h.close()

        # 3. GraphService.status() SHA-256 staleness check
        os.environ["CODEGRAPH_DISABLE_RUST"] = "1"
        with GraphService(str(db)) as svc:
            py_status = bench_ms(svc.status, runs=5)
        os.environ.pop("CODEGRAPH_DISABLE_RUST", None)
        with GraphService(str(db)) as svc:
            rust_status = bench_ms(svc.status, runs=5)
        results["service_status_sha256"] = {
            "baseline_ms": py_status,
            "opt_python_ms": py_status,
            "rust_ms": rust_status,
            "speedup_vs_baseline": round(py_status / max(rust_status, 1e-6), 2),
        }

        summary = {
            "env": {
                "python": platform.python_version(),
                "cpus": os.cpu_count(),
                "arch": platform.machine(),
                "rust_active": accel.using_rust(),
            },
            "dataset": {
                **meta,
                "symbols": sym_count,
                "edges": edge_count,
            },
            "benchmarks": results,
        }
        print(json.dumps(summary, indent=2))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
