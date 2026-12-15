"""Optional native Rust accelerator (`codegraph_fast`) with pure-Python fallback.

Set `CODEGRAPH_DISABLE_RUST=1` to force the optimized pure-Python engine.
Both implementations share identical query semantics, ordering, and error behavior.
"""

from __future__ import annotations

import bisect
import hashlib
import importlib
import os
import re
from collections import defaultdict
from typing import Any

CODE_KINDS: tuple[str, ...] = (
    "class",
    "interface",
    "enum",
    "record",
    "function",
    "method",
    "constructor",
    "field",
    "variable",
)
CLASSLIKE = frozenset(("class", "interface", "enum", "record"))
PARSED_LANGS = frozenset(("python", "java", "javascript", "typescript"))

LANG_BY_EXT: dict[str, str] = {
    ".py": "python",
    ".java": "java",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".sh": "shell",
    ".smali": "smali",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".go": "go",
    ".rs": "rust",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".md": "markdown",
    ".json": "json",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".xml": "xml",
    ".toml": "toml",
    ".tsv": "tsv",
    ".txt": "text",
}

_IDENT_RE = re.compile(rb"[A-Za-z_$][A-Za-z0-9_$]{1,127}")
_MAX_INLINE_BYTES = 16 * 1024 * 1024

_RUST_MOD: Any | None = None
try:
    _RUST_MOD = importlib.import_module("codegraph_fast")
except ImportError:  # pragma: no cover - exercised when wheel is absent
    _RUST_MOD = None


def rust_disabled() -> bool:
    """Return True when CODEGRAPH_DISABLE_RUST explicitly forces the Python engine."""
    return os.environ.get("CODEGRAPH_DISABLE_RUST", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def using_rust() -> bool:
    """Return True when the native `codegraph_fast` extension is loaded and active."""
    return _RUST_MOD is not None and not rust_disabled()


def _count_loc(data: bytes) -> int:
    if not data:
        return 0
    return data.count(b"\n") + (0 if data.endswith(b"\n") else 1)


def _matches_scope(file: str, scope: str) -> bool:
    if not scope:
        return True
    s = scope.rstrip("/")
    return file == s or file.startswith(s + "/")


def walk_and_hash(
    root: str,
    skip_dirs: set[str],
    include_parsed_bytes: bool = False,
) -> list[tuple[str, str, int, str, bytes | None]]:
    """Walk `root`, skip ignored dirs and symlinks, and compute (rel, lang, loc, sha256, bytes)."""
    if using_rust():
        assert _RUST_MOD is not None
        res: list[tuple[str, str, int, str, bytes | None]] = _RUST_MOD.walk_and_hash(
            root, sorted(skip_dirs), include_parsed_bytes
        )
        return res

    if not os.path.isdir(root):
        raise ValueError(f"not a directory: {root}")

    out: list[tuple[str, str, int, str, bytes | None]] = []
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
                    if name in skip_dirs or name.endswith(".egg-info"):
                        continue
                    sub_rel = f"{rel_prefix}/{name}" if rel_prefix else name
                    stack.append((entry.path, sub_rel))
                elif entry.is_file(follow_symlinks=False):
                    rel = f"{rel_prefix}/{name}" if rel_prefix else name
                    ext = os.path.splitext(name)[1].lower()
                    lang = LANG_BY_EXT.get(ext, "other")
                    try:
                        with open(entry.path, "rb") as fh:
                            src = fh.read()
                    except OSError:
                        continue
                    loc = _count_loc(src)
                    digest = hashlib.sha256(src).hexdigest()
                    blob = (
                        src
                        if include_parsed_bytes
                        and lang in PARSED_LANGS
                        and len(src) <= _MAX_INLINE_BYTES
                        else None
                    )
                    out.append((rel, lang, loc, digest, blob))
            except OSError:
                continue
    out.sort(key=lambda item: item[0])
    return out


def hash_files(root: str, paths: list[str]) -> list[tuple[str, str | None]]:
    """Hash a list of repo-relative paths in parallel (Rust) or serially (Python fallback)."""
    if using_rust():
        assert _RUST_MOD is not None
        res: list[tuple[str, str | None]] = _RUST_MOD.hash_files(root, paths)
        return res

    out: list[tuple[str, str | None]] = []
    for rel in paths:
        full = os.path.join(root, rel)
        try:
            with open(full, "rb") as fh:
                digest: str | None = hashlib.sha256(fh.read()).hexdigest()
        except OSError:
            digest = None
        out.append((rel, digest))
    return out


def prescan_identifiers(src: bytes) -> tuple[int, list[str]]:
    """Fast LOC count and sorted unique identifier pre-scan."""
    if using_rust():
        assert _RUST_MOD is not None
        loc, idents = _RUST_MOD.prescan_identifiers(src)
        return int(loc), list(idents)

    loc = _count_loc(src)
    idents_set = {m.group(0).decode("ascii") for m in _IDENT_RE.finditer(src)}
    return loc, sorted(idents_set)


FileRow = tuple[str, str, int, bool, str]
SymRow = tuple[str, str, str, str, int, str, str, str, str, str]
EdgeRow = tuple[str, str, str, int, str, str]
_AdjEdge = tuple[int, int, str, int, str, str]


class PyGraphEngine:
    """Optimized pure-Python indexed graph engine with 100% parity to `codegraph_fast.GraphEngine`."""

    def __init__(
        self,
        files: list[FileRow],
        symbols: list[SymRow],
        calls: list[EdgeRow],
        refs: list[EdgeRow],
        inherits: list[EdgeRow],
    ) -> None:
        self.files: dict[str, FileRow] = {f[0]: f for f in files}
        self.symbols: list[SymRow] = symbols
        n = len(symbols)
        self.name_lower: list[str] = [s[5].lower() for s in symbols]
        self.qualname_lower: list[str] = [s[1].lower() for s in symbols]

        self.id_to_idx: dict[str, int] = {}
        self.by_qualname: defaultdict[str, list[int]] = defaultdict(list)
        self.by_name: defaultdict[str, list[int]] = defaultdict(list)
        self.by_last_qseg: defaultdict[str, list[int]] = defaultdict(list)
        self.by_java_fqn: defaultdict[str, list[int]] = defaultdict(list)
        self.by_file: defaultdict[str, list[int]] = defaultdict(list)

        id_pairs: list[tuple[str, int]] = []
        for idx, s in enumerate(symbols):
            sid, qn, _kind, fpath, _ln, name, _vis, _pid, _entry, lang = s
            self.id_to_idx[sid] = idx
            id_pairs.append((sid, idx))
            self.by_qualname[qn].append(idx)
            self.by_name[name].append(idx)
            if "." in qn:
                self.by_last_qseg[qn.rsplit(".", 1)[1]].append(idx)
            if fpath:
                self.by_file[fpath].append(idx)
            if lang == "java":
                fi = self.files.get(fpath)
                if fi and fi[4]:
                    self.by_java_fqn[f"{fi[4]}.{qn}"].append(idx)

        id_pairs.sort(key=lambda pair: pair[0])
        self._id_keys: list[str] = [p[0] for p in id_pairs]
        self._id_idxs: list[int] = [p[1] for p in id_pairs]

        self.calls_in: list[list[_AdjEdge]] = [[] for _ in range(n)]
        self.calls_out: list[list[_AdjEdge]] = [[] for _ in range(n)]
        self.refs_in: list[list[_AdjEdge]] = [[] for _ in range(n)]
        self.refs_out: list[list[_AdjEdge]] = [[] for _ in range(n)]
        self.inherits_in: list[list[_AdjEdge]] = [[] for _ in range(n)]
        self.inherits_out: list[list[_AdjEdge]] = [[] for _ in range(n)]

        self._load_edges(calls, self.calls_in, self.calls_out)
        self._load_edges(refs, self.refs_in, self.refs_out)
        self._load_edges(inherits, self.inherits_in, self.inherits_out)

    def _load_edges(
        self,
        raw: list[EdgeRow],
        adj_in: list[list[_AdjEdge]],
        adj_out: list[list[_AdjEdge]],
    ) -> None:
        id_map = self.id_to_idx
        for src_id, dst_id, fpath, ln, conf, reason in raw:
            src = id_map.get(src_id)
            dst = id_map.get(dst_id)
            if src is not None and dst is not None:
                rec = (src, dst, fpath, ln, conf, reason)
                adj_in[dst].append(rec)
                adj_out[src].append(rec)
        for lst in adj_in:
            if len(lst) > 1:
                lst.sort(key=lambda e: (e[0], e[2], e[3], e[1]))
        for lst in adj_out:
            if len(lst) > 1:
                lst.sort(key=lambda e: (e[2], e[3], e[1]))

    def _prefix_indices(self, prefix: str) -> list[int]:
        pos = bisect.bisect_left(self._id_keys, prefix)
        out: list[int] = []
        keys = self._id_keys
        idxs = self._id_idxs
        total = len(keys)
        while pos < total and keys[pos].startswith(prefix):
            out.append(idxs[pos])
            pos += 1
        return out

    @staticmethod
    def _sym_dict(s: SymRow) -> dict[str, Any]:
        return {"id": s[0], "qualname": s[1], "kind": s[2], "file": s[3], "line": s[4]}

    def _filter_sort(self, cands: list[int], kind_set: set[str], in_file: str) -> list[int]:
        syms = self.symbols
        seen: set[int] = set()
        kept: list[int] = []
        for idx in cands:
            if idx in seen:
                continue
            s = syms[idx]
            if s[2] in kind_set and (not in_file or s[3] == in_file):
                seen.add(idx)
                kept.append(idx)
        kept.sort(key=lambda i: (syms[i][3], syms[i][4], syms[i][0]))
        return kept

    def _resolve_indices(
        self,
        query: str,
        in_file: str,
        allow_external: bool,
        kinds: list[str] | None,
    ) -> list[int]:
        kind_set = set(kinds) if kinds is not None else set(CODE_KINDS)
        if kinds is None and allow_external:
            kind_set.add("external")

        if "::" in query:
            slash_pfx = query + "/"
            at_pfx = query + "@"
            cands = [
                idx
                for idx in self._prefix_indices(query)
                if self.symbols[idx][0] == query
                or self.symbols[idx][0].startswith(slash_pfx)
                or self.symbols[idx][0].startswith(at_pfx)
            ]
            return self._filter_sort(cands, kind_set, in_file)

        v = self.by_qualname.get(query)
        if v:
            res = self._filter_sort(v, kind_set, in_file)
            if res:
                return res

        if "." in query:
            dot_q = "." + query
            last_seg = query.rsplit(".", 1)[1]
            v2 = self.by_last_qseg.get(last_seg)
            if v2:
                matching = [idx for idx in v2 if self.symbols[idx][1].endswith(dot_q)]
                res = self._filter_sort(matching, kind_set, in_file)
                if res:
                    return res
            v3 = self.by_java_fqn.get(query)
            if v3:
                res = self._filter_sort(v3, kind_set, in_file)
                if res:
                    return res
        else:
            v4 = self.by_name.get(query)
            if v4:
                res = self._filter_sort(v4, kind_set, in_file)
                if res:
                    return res

        return []

    def resolve_symbol(
        self,
        query: str,
        in_file: str,
        allow_external: bool,
        kinds: list[str] | None,
    ) -> list[SymRow]:
        idxs = self._resolve_indices(query, in_file, allow_external, kinds)
        return [self.symbols[i] for i in idxs]

    def callers(
        self, query: str, in_file: str, depth: int, scope: str
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]] | None:
        targets = self._resolve_indices(query, in_file, False, None)
        if not targets:
            return None
        syms = self.symbols
        frontier = sorted(set(targets))
        visited = set(frontier)
        seen_sites: set[tuple[int, str, int]] = set()
        results: list[dict[str, Any]] = []
        for d in range(1, max(depth, 1) + 1):
            nxt: list[int] = []
            for edge_label, adj in (("call", self.calls_in), ("ref", self.refs_in)):
                for tid in frontier:
                    t_id = syms[tid][0]
                    for cid, _dst, sf, sl, conf, reason in adj[tid]:
                        key = (cid, sf, sl)
                        if key in seen_sites:
                            continue
                        seen_sites.add(key)
                        csym = syms[cid]
                        cite = f"{sf}:{sl}"
                        results.append(
                            {
                                "citation": cite,
                                "file": sf,
                                "line": sl,
                                "symbol": csym[0],
                                "qualname": csym[1],
                                "kind": csym[2],
                                "edge": edge_label,
                                "confidence": conf,
                                "reason": reason,
                                "depth": d,
                                "via": cite,
                                "target": t_id,
                                "def": f"{csym[3]}:{csym[4]}",
                            }
                        )
                        if cid not in visited:
                            visited.add(cid)
                            nxt.append(cid)
            if not nxt:
                break
            nxt.sort()
            frontier = nxt
        if scope:
            results = [r for r in results if _matches_scope(r["file"], scope)]
        results.sort(key=lambda r: (r["file"], r["line"], r["qualname"], r["depth"]))
        return [self._sym_dict(syms[i]) for i in targets], results

    def callees(
        self, target: str, in_file: str, scope: str
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]] | None:
        targets = self._resolve_indices(target, in_file, False, None)
        if not targets:
            return None
        syms = self.symbols
        results: list[dict[str, Any]] = []
        for sid in targets:
            caller_id = syms[sid][0]
            for _src, dst, sf, sl, conf, reason in self.calls_out[sid]:
                if not _matches_scope(sf, scope):
                    continue
                tsym = syms[dst]
                results.append(
                    {
                        "symbol": tsym[0],
                        "qualname": tsym[1],
                        "kind": tsym[2],
                        "file": sf,
                        "line": sl,
                        "citation": f"{sf}:{sl}",
                        "def": f"{tsym[3]}:{tsym[4]}",
                        "confidence": conf,
                        "reason": reason,
                        "caller": caller_id,
                        "edge": "call",
                    }
                )
        results.sort(key=lambda r: (r["file"], r["line"], r["symbol"]))
        return [self._sym_dict(syms[i]) for i in targets], results

    def inherits(
        self, query: str, in_file: str, ancestors: bool, depth: int, scope: str
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]] | None:
        inh_kinds = ["class", "interface", "enum", "record", "external"]
        targets = self._resolve_indices(query, in_file, True, inh_kinds)
        if not targets:
            return None
        syms = self.symbols
        frontier = sorted(set(targets))
        visited = set(frontier)
        results: list[dict[str, Any]] = []
        other_key = "declared_by" if ancestors else "parent"
        d = 0
        while frontier and (depth <= 0 or d < depth):
            d += 1
            nxt: list[int] = []
            for nid in frontier:
                if ancestors:
                    for src, dst, _ef, _el, conf, rk in self.inherits_out[nid]:
                        c, p = syms[src], syms[dst]
                        results.append(
                            {
                                "citation": f"{c[3]}:{c[4]}",
                                "file": c[3],
                                "line": c[4],
                                "symbol": p[0],
                                "qualname": p[1],
                                "kind": p[2],
                                "relation": rk,
                                "confidence": conf,
                                "depth": d,
                                other_key: c[1],
                            }
                        )
                        if dst not in visited:
                            visited.add(dst)
                            nxt.append(dst)
                else:
                    for src, dst, _ef, _el, conf, rk in self.inherits_in[nid]:
                        c, p = syms[src], syms[dst]
                        results.append(
                            {
                                "citation": f"{c[3]}:{c[4]}",
                                "file": c[3],
                                "line": c[4],
                                "symbol": c[0],
                                "qualname": c[1],
                                "kind": c[2],
                                "relation": rk,
                                "confidence": conf,
                                "depth": d,
                                other_key: p[1],
                            }
                        )
                        if src not in visited:
                            visited.add(src)
                            nxt.append(src)
            nxt.sort()
            frontier = nxt
        if scope:
            results = [r for r in results if _matches_scope(r["file"], scope)]
        results.sort(key=lambda r: (r["file"], r["line"], r["qualname"], r["depth"]))
        return [self._sym_dict(syms[i]) for i in targets], results

    def blast(
        self, target: str, in_file: str, depth: int, scope: str
    ) -> tuple[str | None, list[dict[str, Any]], list[dict[str, Any]]]:
        syms = self.symbols
        t_norm = target.rstrip("/")
        fi = self.files.get(t_norm)
        if fi is not None:
            targets = [i for i in self.by_file.get(t_norm, []) if syms[i][2] != "module"]
            if not targets and not fi[3]:
                return f"{target} (file not parsed at v0.1)", [], []
        else:
            targets = self._resolve_indices(target, in_file, False, None)
            if not targets:
                return target, [], []
            extra: list[int] = []
            for t in targets:
                s = syms[t]
                if s[2] in CLASSLIKE:
                    extra.extend(self._prefix_indices(f"{s[3]}::{s[1]}."))
            targets = targets + extra

        start = set(targets)
        frontier: list[tuple[int, bool]] = [(i, False) for i in sorted(start)]
        visited = set(start)
        seen: set[tuple[int, str, int]] = set()
        results: list[dict[str, Any]] = []
        d = 0
        while frontier and (depth <= 0 or d < depth):
            d += 1
            nxt: list[tuple[int, bool]] = []
            for edge_label, adj, is_inh in (
                ("call", self.calls_in, False),
                ("ref", self.refs_in, False),
                ("inherits", self.inherits_in, True),
            ):
                for tid, tid_heur in frontier:
                    t_id = syms[tid][0]
                    for cid, _dst, ef, el, conf, _reason in adj[tid]:
                        if cid in start:
                            continue
                        csym = syms[cid]
                        sf, sl = (csym[3], csym[4]) if is_inh else (ef, el)
                        path_heur = tid_heur or conf == "heuristic"
                        path_conf = "heuristic" if path_heur else "exact"
                        key = (cid, sf, sl)
                        if key not in seen:
                            seen.add(key)
                            cite = f"{sf}:{sl}"
                            results.append(
                                {
                                    "citation": cite,
                                    "file": sf,
                                    "line": sl,
                                    "symbol": csym[0],
                                    "qualname": csym[1],
                                    "kind": csym[2],
                                    "edge": edge_label,
                                    "confidence": path_conf,
                                    "depth": d,
                                    "via": cite,
                                    "target": t_id,
                                    "def": f"{csym[3]}:{csym[4]}",
                                }
                            )
                        if cid not in visited:
                            visited.add(cid)
                            nxt.append((cid, path_heur))
            nxt.sort(key=lambda pair: pair[0])
            frontier = nxt

        if scope:
            results = [r for r in results if _matches_scope(r["file"], scope)]
        results.sort(key=lambda r: (r["file"], r["line"], r["qualname"], r["depth"]))
        return None, [self._sym_dict(syms[i]) for i in targets], results

    def dead_code(
        self, scope: str, kinds: list[str] | None, confidence: str
    ) -> list[dict[str, Any]]:
        kind_set = set(kinds) if kinds is not None else set(CODE_KINDS)
        syms = self.symbols
        results: list[dict[str, Any]] = []
        for idx, s in enumerate(syms):
            sid, qn, kind, fpath, ln, _name, vis, parent_id, entry_reason, _lang = s
            if kind not in kind_set or entry_reason or "$anon" in qn:
                continue
            if not _matches_scope(fpath, scope):
                continue
            if any(e[0] != idx for e in self.calls_in[idx]):
                continue
            if any(e[0] != idx for e in self.refs_in[idx]):
                continue
            if self.inherits_in[idx]:
                continue

            if kind in CLASSLIKE:
                pfx = f"{fpath}::{qn}."
                members = self._prefix_indices(pfx)
                has_outside = False
                for midx in [idx, *members]:
                    if any(
                        e[0] != idx and not syms[e[0]][0].startswith(pfx)
                        for e in self.calls_in[midx]
                    ) or any(
                        e[0] != idx and not syms[e[0]][0].startswith(pfx)
                        for e in self.refs_in[midx]
                    ):
                        has_outside = True
                        break
                if has_outside:
                    continue
                if any(syms[m][8] and syms[m][8] != "init-private" for m in members):
                    continue

            parent_idx = self.id_to_idx.get(parent_id) if parent_id else None
            parent_kind = syms[parent_idx][2] if parent_idx is not None else ""
            likely = vis == "private" or parent_kind in ("function", "method")
            dc = "likely" if likely else "possible"
            if confidence != "all" and dc != confidence:
                continue
            results.append(
                {
                    "citation": f"{fpath}:{ln}",
                    "file": fpath,
                    "line": ln,
                    "symbol": sid,
                    "qualname": qn,
                    "kind": kind,
                    "confidence": "exact",
                    "dead_confidence": dc,
                    "visibility": vis,
                }
            )
        results.sort(
            key=lambda r: (r["dead_confidence"] != "likely", r["file"], r["line"], r["qualname"])
        )
        return results

    def search(self, query: str, kinds: list[str] | None, scope: str) -> list[dict[str, Any]]:
        q = query.lower()
        use_qual = "." in q
        kind_set = set(kinds) if kinds is not None else set(CODE_KINDS)
        hay_list = self.qualname_lower if use_qual else self.name_lower
        syms = self.symbols
        matched: list[tuple[int, str, int, str, int]] = []
        for idx, s in enumerate(syms):
            if s[2] not in kind_set or not _matches_scope(s[3], scope):
                continue
            hay = hay_list[idx]
            if q in hay:
                rank = 0 if hay == q else (1 if hay.startswith(q) else 2)
                matched.append((rank, s[3], s[4], s[0], idx))
        matched.sort()
        return [
            {
                **self._sym_dict(syms[idx]),
                "symbol": syms[idx][0],
                "name": syms[idx][5],
                "lang": syms[idx][9],
                "citation": f"{syms[idx][3]}:{syms[idx][4]}",
                "confidence": "exact",
                "reason": "name-match",
            }
            for _rank, _f, _ln, _sid, idx in matched
        ]

    def tarjan_scc(self) -> list[list[str]]:
        """Iterative Tarjan's strongly connected components (size >= 2)."""
        n = len(self.symbols)
        index_counter = 1
        indices = [0] * n
        lowlink = [0] * n
        on_stack = [False] * n
        t_stack: list[int] = []
        sccs: list[list[int]] = []

        for start in range(n):
            if indices[start] != 0:
                continue
            indices[start] = lowlink[start] = index_counter
            index_counter += 1
            t_stack.append(start)
            on_stack[start] = True
            work: list[list[int]] = [[start, 0, 0]]

            while work:
                frame = work[-1]
                v, phase, pos = frame[0], frame[1], frame[2]
                nxt_node: int | None = None
                while phase < 3:
                    edges = (
                        self.calls_out[v]
                        if phase == 0
                        else (self.refs_out[v] if phase == 1 else self.inherits_out[v])
                    )
                    if pos < len(edges):
                        nxt_node = edges[pos][1]
                        frame[1] = phase
                        frame[2] = pos + 1
                        break
                    phase += 1
                    pos = 0
                    frame[1] = phase
                    frame[2] = 0

                if nxt_node is not None:
                    w = nxt_node
                    if indices[w] == 0:
                        indices[w] = lowlink[w] = index_counter
                        index_counter += 1
                        t_stack.append(w)
                        on_stack[w] = True
                        work.append([w, 0, 0])
                    elif on_stack[w]:
                        if indices[w] < lowlink[v]:
                            lowlink[v] = indices[w]
                else:
                    work.pop()
                    if work:
                        parent = work[-1][0]
                        if lowlink[v] < lowlink[parent]:
                            lowlink[parent] = lowlink[v]
                    if lowlink[v] == indices[v]:
                        comp: list[int] = []
                        while t_stack:
                            w = t_stack.pop()
                            on_stack[w] = False
                            comp.append(w)
                            if w == v:
                                break
                        if len(comp) >= 2:
                            sccs.append(comp)

        out = [sorted(self.symbols[i][0] for i in comp) for comp in sccs]
        out.sort()
        return out

    def dead_islands(self, scope: str = "", kinds: list[str] | None = None) -> list[list[str]]:
        """Mutually-recursive SCCs (size >= 2) with no external incoming edges or entry points."""
        kind_set = set(kinds) if kinds is not None else set(CODE_KINDS)
        syms = self.symbols
        islands: list[list[str]] = []
        for comp_ids in self.tarjan_scc():
            idxs = [self.id_to_idx[sid] for sid in comp_ids if sid in self.id_to_idx]
            member_set = set(idxs)
            if not all(
                syms[i][2] in kind_set
                and not syms[i][8]
                and "$anon" not in syms[i][1]
                and _matches_scope(syms[i][3], scope)
                for i in idxs
            ):
                continue
            has_ext = any(
                any(e[0] not in member_set for e in self.calls_in[i])
                or any(e[0] not in member_set for e in self.refs_in[i])
                or any(e[0] not in member_set for e in self.inherits_in[i])
                for i in idxs
            )
            if not has_ext:
                islands.append(comp_ids)
        return islands


def build_engine(
    files: list[FileRow],
    symbols: list[SymRow],
    calls: list[EdgeRow],
    refs: list[EdgeRow],
    inherits: list[EdgeRow],
) -> Any:
    """Instantiate the Rust `GraphEngine` if enabled, else `PyGraphEngine`."""
    if using_rust():
        assert _RUST_MOD is not None
        return _RUST_MOD.GraphEngine(files, symbols, calls, refs, inherits)
    return PyGraphEngine(files, symbols, calls, refs, inherits)


def engine_from_conn(conn: Any) -> Any:
    """Load (and cache on `GraphConnection`) a CSR graph engine from a LadybugDB connection."""
    want_rust = using_rust()
    cached = getattr(conn, "_cg_engine", None)
    if cached is not None and getattr(conn, "_cg_engine_rust", None) == want_rust:
        return cached

    files_raw = conn.execute(
        "MATCH (f:File) RETURN f.path, f.lang, f.loc, f.parsed, f.package"
    ).get_all()
    syms_raw = conn.execute(
        "MATCH (s:Symbol) RETURN s.id, s.qualname, s.kind, s.file, s.line, s.name, "
        "s.visibility, s.parent_id, s.entry_reason, s.lang"
    ).get_all()
    calls_raw = conn.execute(
        "MATCH (a:Symbol)-[r:CALLS]->(b:Symbol) "
        "RETURN a.id, b.id, r.file, r.line, r.confidence, r.reason"
    ).get_all()
    refs_raw = conn.execute(
        "MATCH (a:Symbol)-[r:REFERENCES]->(b:Symbol) "
        "RETURN a.id, b.id, r.file, r.line, r.confidence, r.reason"
    ).get_all()
    inh_raw = conn.execute(
        "MATCH (a:Symbol)-[r:INHERITS]->(b:Symbol) "
        "RETURN a.id, b.id, r.file, r.line, r.confidence, r.kind"
    ).get_all()

    files: list[FileRow] = [
        (str(r[0] or ""), str(r[1] or ""), int(r[2] or 0), bool(r[3]), str(r[4] or ""))
        for r in files_raw
    ]
    symbols: list[SymRow] = [
        (
            str(r[0] or ""),
            str(r[1] or ""),
            str(r[2] or ""),
            str(r[3] or ""),
            int(r[4] or 0),
            str(r[5] or ""),
            str(r[6] or ""),
            str(r[7] or ""),
            str(r[8] or ""),
            str(r[9] or ""),
        )
        for r in syms_raw
    ]
    calls: list[EdgeRow] = [
        (
            str(r[0] or ""),
            str(r[1] or ""),
            str(r[2] or ""),
            int(r[3] or 0),
            str(r[4] or ""),
            str(r[5] or ""),
        )
        for r in calls_raw
    ]
    refs: list[EdgeRow] = [
        (
            str(r[0] or ""),
            str(r[1] or ""),
            str(r[2] or ""),
            int(r[3] or 0),
            str(r[4] or ""),
            str(r[5] or ""),
        )
        for r in refs_raw
    ]
    inherits: list[EdgeRow] = [
        (
            str(r[0] or ""),
            str(r[1] or ""),
            str(r[2] or ""),
            int(r[3] or 0),
            str(r[4] or ""),
            str(r[5] or ""),
        )
        for r in inh_raw
    ]

    engine = build_engine(files, symbols, calls, refs, inherits)
    setter = getattr(conn, "_set_engine", None)
    if setter is not None:
        setter(engine, want_rust)
    return engine
