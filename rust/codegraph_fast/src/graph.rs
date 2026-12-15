//! High-performance CSR (Compressed Sparse Row) graph engine for codegraph queries,
//! multi-hop impact/blast radius, dead-code detection, and iterative Tarjan SCC.

use std::collections::{HashMap, HashSet};

pub const CODE_KINDS: &[&str] = &[
    "class",
    "interface",
    "enum",
    "record",
    "function",
    "method",
    "constructor",
    "field",
    "variable",
];

pub const CLASSLIKE: &[&str] = &["class", "interface", "enum", "record"];

#[inline]
pub fn is_classlike(kind: &str) -> bool {
    matches!(kind, "class" | "interface" | "enum" | "record")
}

#[derive(Debug, Clone)]
pub struct FileRec {
    pub path: String,
    pub lang: String,
    pub loc: i64,
    pub parsed: bool,
    pub package: String,
}

#[derive(Debug, Clone)]
pub struct SymbolRec {
    pub id: String,
    pub qualname: String,
    pub kind: String,
    pub file: String,
    pub line: i64,
    pub name: String,
    pub visibility: String,
    pub parent_id: String,
    pub entry_reason: String,
    pub lang: String,
    pub name_lower: String,
    pub qualname_lower: String,
}

#[derive(Debug, Clone)]
pub struct EdgeRec {
    pub src: u32,
    pub dst: u32,
    pub file: String,
    pub line: i64,
    pub confidence: String,
    pub reason_or_kind: String,
}

/// Compressed Sparse Row adjacency storage for zero-overhead graph traversals.
#[derive(Debug, Clone, Default)]
pub struct CsrEdges {
    pub offsets: Vec<usize>,
    pub edges: Vec<EdgeRec>,
}

impl CsrEdges {
    pub fn build(num_nodes: usize, mut raw: Vec<EdgeRec>, key_by_dst: bool) -> Self {
        let mut counts = vec![0usize; num_nodes];
        for e in &raw {
            let k = if key_by_dst { e.dst as usize } else { e.src as usize };
            if k < num_nodes {
                counts[k] += 1;
            }
        }
        let mut offsets = vec![0usize; num_nodes + 1];
        for i in 0..num_nodes {
            offsets[i + 1] = offsets[i] + counts[i];
        }
        let total = offsets[num_nodes];
        let mut edges: Vec<Option<EdgeRec>> = vec![None; total];
        let mut cursors = offsets[..num_nodes].to_vec();
        for e in raw.drain(..) {
            let k = if key_by_dst { e.dst as usize } else { e.src as usize };
            if k < num_nodes {
                let pos = cursors[k];
                cursors[k] += 1;
                edges[pos] = Some(e);
            }
        }
        let mut flat: Vec<EdgeRec> = edges.into_iter().flatten().collect();
        // Deterministically sort each node's slice for reproducible edge selection.
        for i in 0..num_nodes {
            let slice = &mut flat[offsets[i]..offsets[i + 1]];
            if key_by_dst {
                slice.sort_by(|a, b| {
                    a.src
                        .cmp(&b.src)
                        .then_with(|| a.file.cmp(&b.file))
                        .then_with(|| a.line.cmp(&b.line))
                        .then_with(|| a.dst.cmp(&b.dst))
                });
            } else {
                slice.sort_by(|a, b| {
                    a.file
                        .cmp(&b.file)
                        .then_with(|| a.line.cmp(&b.line))
                        .then_with(|| a.dst.cmp(&b.dst))
                });
            }
        }
        Self {
            offsets,
            edges: flat,
        }
    }

    #[inline]
    pub fn slice(&self, node: u32) -> &[EdgeRec] {
        let idx = node as usize;
        if idx + 1 >= self.offsets.len() {
            return &[];
        }
        &self.edges[self.offsets[idx]..self.offsets[idx + 1]]
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CallerHit {
    pub file: String,
    pub line: i64,
    pub symbol: String,
    pub qualname: String,
    pub kind: String,
    pub edge: &'static str,
    pub confidence: String,
    pub reason: String,
    pub depth: i64,
    pub target: String,
    pub def_file: String,
    pub def_line: i64,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CalleeHit {
    pub symbol: String,
    pub qualname: String,
    pub kind: String,
    pub file: String,
    pub line: i64,
    pub def_file: String,
    pub def_line: i64,
    pub confidence: String,
    pub reason: String,
    pub caller: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct InheritHit {
    pub file: String,
    pub line: i64,
    pub symbol: String,
    pub qualname: String,
    pub kind: String,
    pub relation: String,
    pub confidence: String,
    pub depth: i64,
    pub other: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct BlastHit {
    pub file: String,
    pub line: i64,
    pub symbol: String,
    pub qualname: String,
    pub kind: String,
    pub edge: &'static str,
    pub confidence: &'static str,
    pub depth: i64,
    pub target: String,
    pub def_file: String,
    pub def_line: i64,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct DeadCodeHit {
    pub file: String,
    pub line: i64,
    pub symbol: String,
    pub qualname: String,
    pub kind: String,
    pub dead_confidence: &'static str,
    pub visibility: String,
}

#[derive(Debug, Clone)]
pub struct CsrGraph {
    pub files: HashMap<String, FileRec>,
    pub symbols: Vec<SymbolRec>,
    pub id_to_idx: HashMap<String, u32>,
    /// Sorted by `SymbolRec.id` for O(log N) prefix queries (`::` and class member subtrees).
    pub id_sorted: Vec<(String, u32)>,
    pub by_qualname: HashMap<String, Vec<u32>>,
    pub by_name: HashMap<String, Vec<u32>>,
    pub by_last_qseg: HashMap<String, Vec<u32>>,
    pub by_java_fqn: HashMap<String, Vec<u32>>,
    pub by_file: HashMap<String, Vec<u32>>,
    pub calls_in: CsrEdges,
    pub calls_out: CsrEdges,
    pub refs_in: CsrEdges,
    pub refs_out: CsrEdges,
    pub inherits_in: CsrEdges,
    pub inherits_out: CsrEdges,
}

#[inline]
fn matches_scope(file: &str, scope: &str) -> bool {
    if scope.is_empty() {
        return true;
    }
    let s = scope.trim_end_matches('/');
    file == s || (file.len() > s.len() && file.starts_with(s) && file.as_bytes()[s.len()] == b'/')
}

impl CsrGraph {
    #[allow(clippy::too_many_arguments)]
    pub fn build(
        files_in: Vec<FileRec>,
        symbols_in: Vec<SymbolRec>,
        calls_raw: Vec<(String, String, String, i64, String, String)>,
        refs_raw: Vec<(String, String, String, i64, String, String)>,
        inherits_raw: Vec<(String, String, String, i64, String, String)>,
    ) -> Self {
        let mut files: HashMap<String, FileRec> = HashMap::with_capacity(files_in.len());
        for f in files_in {
            files.insert(f.path.clone(), f);
        }

        let n = symbols_in.len();
        let mut id_to_idx: HashMap<String, u32> = HashMap::with_capacity(n);
        let mut id_sorted: Vec<(String, u32)> = Vec::with_capacity(n);
        let mut by_qualname: HashMap<String, Vec<u32>> = HashMap::with_capacity(n);
        let mut by_name: HashMap<String, Vec<u32>> = HashMap::with_capacity(n);
        let mut by_last_qseg: HashMap<String, Vec<u32>> = HashMap::with_capacity(n);
        let mut by_java_fqn: HashMap<String, Vec<u32>> = HashMap::new();
        let mut by_file: HashMap<String, Vec<u32>> = HashMap::with_capacity(files.len());

        for (i, s) in symbols_in.iter().enumerate() {
            let idx = i as u32;
            id_to_idx.insert(s.id.clone(), idx);
            id_sorted.push((s.id.clone(), idx));
            by_qualname.entry(s.qualname.clone()).or_default().push(idx);
            by_name.entry(s.name.clone()).or_default().push(idx);
            if let Some((_, last)) = s.qualname.rsplit_once('.') {
                by_last_qseg.entry(last.to_string()).or_default().push(idx);
            }
            if !s.file.is_empty() {
                by_file.entry(s.file.clone()).or_default().push(idx);
            }
            if s.lang == "java" {
                if let Some(fi) = files.get(&s.file) {
                    if !fi.package.is_empty() {
                        let fqn = format!("{}.{}", fi.package, s.qualname);
                        by_java_fqn.entry(fqn).or_default().push(idx);
                    }
                }
            }
        }
        id_sorted.sort_by(|a, b| a.0.cmp(&b.0));

        let map_edges = |raw: Vec<(String, String, String, i64, String, String)>| -> Vec<EdgeRec> {
            let mut out = Vec::with_capacity(raw.len());
            for (src_id, dst_id, file, line, conf, reason) in raw {
                if let (Some(&src), Some(&dst)) = (id_to_idx.get(&src_id), id_to_idx.get(&dst_id)) {
                    out.push(EdgeRec {
                        src,
                        dst,
                        file,
                        line,
                        confidence: conf,
                        reason_or_kind: reason,
                    });
                }
            }
            out
        };

        let call_edges = map_edges(calls_raw);
        let ref_edges = map_edges(refs_raw);
        let inh_edges = map_edges(inherits_raw);

        let calls_in = CsrEdges::build(n, call_edges.clone(), true);
        let calls_out = CsrEdges::build(n, call_edges, false);
        let refs_in = CsrEdges::build(n, ref_edges.clone(), true);
        let refs_out = CsrEdges::build(n, ref_edges, false);
        let inherits_in = CsrEdges::build(n, inh_edges.clone(), true);
        let inherits_out = CsrEdges::build(n, inh_edges, false);

        Self {
            files,
            symbols: symbols_in,
            id_to_idx,
            id_sorted,
            by_qualname,
            by_name,
            by_last_qseg,
            by_java_fqn,
            by_file,
            calls_in,
            calls_out,
            refs_in,
            refs_out,
            inherits_in,
            inherits_out,
        }
    }

    fn prefix_range(&self, prefix: &str) -> &[(String, u32)] {
        let start = self
            .id_sorted
            .partition_point(|(id, _)| id.as_str() < prefix);
        let mut end = start;
        while end < self.id_sorted.len() && self.id_sorted[end].0.starts_with(prefix) {
            end += 1;
        }
        &self.id_sorted[start..end]
    }

    fn filter_and_sort_indices(
        &self,
        candidates: &[u32],
        kinds: &HashSet<&str>,
        in_file: &str,
    ) -> Vec<u32> {
        let mut out: Vec<u32> = candidates
            .iter()
            .copied()
            .filter(|&idx| {
                let s = &self.symbols[idx as usize];
                kinds.contains(s.kind.as_str()) && (in_file.is_empty() || s.file == in_file)
            })
            .collect();
        out.sort_by(|&a, &b| {
            let sa = &self.symbols[a as usize];
            let sb = &self.symbols[b as usize];
            sa.file
                .cmp(&sb.file)
                .then_with(|| sa.line.cmp(&sb.line))
                .then_with(|| sa.id.cmp(&sb.id))
        });
        out.dedup();
        out
    }

    pub fn resolve_symbol(
        &self,
        query: &str,
        in_file: &str,
        allow_external: bool,
        kinds: Option<&[String]>,
    ) -> Vec<u32> {
        let mut kind_set: HashSet<&str> = HashSet::new();
        if let Some(ks) = kinds {
            for k in ks {
                kind_set.insert(k.as_str());
            }
        } else {
            for &k in CODE_KINDS {
                kind_set.insert(k);
            }
            if allow_external {
                kind_set.insert("external");
            }
        }

        if query.contains("::") {
            let slash_pfx = format!("{query}/");
            let at_pfx = format!("{query}@");
            let mut cands = Vec::new();
            for (id, idx) in self.prefix_range(query) {
                if id == query || id.starts_with(&slash_pfx) || id.starts_with(&at_pfx) {
                    cands.push(*idx);
                }
            }
            return self.filter_and_sort_indices(&cands, &kind_set, in_file);
        }

        // Try 1: exact qualname
        if let Some(v) = self.by_qualname.get(query) {
            let res = self.filter_and_sort_indices(v, &kind_set, in_file);
            if !res.is_empty() {
                return res;
            }
        }

        if query.contains('.') {
            // Try 2: qualname ends with ".<query>"
            let dot_q = format!(".{query}");
            let last_seg = query.rsplit('.').next().unwrap_or(query);
            if let Some(v) = self.by_last_qseg.get(last_seg) {
                let matching: Vec<u32> = v
                    .iter()
                    .copied()
                    .filter(|&idx| self.symbols[idx as usize].qualname.ends_with(&dot_q))
                    .collect();
                let res = self.filter_and_sort_indices(&matching, &kind_set, in_file);
                if !res.is_empty() {
                    return res;
                }
            }
            // Try 3: Java FQN (package + '.' + qualname)
            if let Some(v) = self.by_java_fqn.get(query) {
                let res = self.filter_and_sort_indices(v, &kind_set, in_file);
                if !res.is_empty() {
                    return res;
                }
            }
        } else if let Some(v) = self.by_name.get(query) {
            // Try 2 (no dot): bare name
            let res = self.filter_and_sort_indices(v, &kind_set, in_file);
            if !res.is_empty() {
                return res;
            }
        }

        Vec::new()
    }

    pub fn callers(
        &self,
        query: &str,
        in_file: &str,
        depth: i64,
        scope: &str,
    ) -> Option<(Vec<u32>, Vec<CallerHit>)> {
        let targets = self.resolve_symbol(query, in_file, false, None);
        if targets.is_empty() {
            return None;
        }
        let mut frontier: Vec<u32> = targets.clone();
        frontier.sort_unstable();
        frontier.dedup();
        let mut visited: HashSet<u32> = frontier.iter().copied().collect();
        let mut seen_sites: HashSet<(u32, &str, i64)> = HashSet::new();
        let mut results: Vec<CallerHit> = Vec::new();

        let max_d = depth.max(1);
        for d in 1..=max_d {
            let mut nxt: Vec<u32> = Vec::new();
            // Process CALLS before REFERENCES to match exact queries.py precedence.
            for (rel_label, csr) in [("call", &self.calls_in), ("ref", &self.refs_in)] {
                for &tid in &frontier {
                    for e in csr.slice(tid) {
                        let cid = e.src;
                        let key = (cid, e.file.as_str(), e.line);
                        if !seen_sites.insert(key) {
                            continue;
                        }
                        let csym = &self.symbols[cid as usize];
                        let tsym = &self.symbols[tid as usize];
                        results.push(CallerHit {
                            file: e.file.clone(),
                            line: e.line,
                            symbol: csym.id.clone(),
                            qualname: csym.qualname.clone(),
                            kind: csym.kind.clone(),
                            edge: rel_label,
                            confidence: e.confidence.clone(),
                            reason: e.reason_or_kind.clone(),
                            depth: d,
                            target: tsym.id.clone(),
                            def_file: csym.file.clone(),
                            def_line: csym.line,
                        });
                        if visited.insert(cid) {
                            nxt.push(cid);
                        }
                    }
                }
            }
            if nxt.is_empty() {
                break;
            }
            nxt.sort_unstable();
            frontier = nxt;
        }

        if !scope.is_empty() {
            results.retain(|r| matches_scope(&r.file, scope));
        }
        results.sort_by(|a, b| {
            a.file
                .cmp(&b.file)
                .then_with(|| a.line.cmp(&b.line))
                .then_with(|| a.qualname.cmp(&b.qualname))
                .then_with(|| a.depth.cmp(&b.depth))
        });
        Some((targets, results))
    }

    pub fn callees(
        &self,
        target: &str,
        in_file: &str,
        scope: &str,
    ) -> Option<(Vec<u32>, Vec<CalleeHit>)> {
        let targets = self.resolve_symbol(target, in_file, false, None);
        if targets.is_empty() {
            return None;
        }
        let mut results: Vec<CalleeHit> = Vec::new();
        for &sid in &targets {
            let caller_id = &self.symbols[sid as usize].id;
            for e in self.calls_out.slice(sid) {
                if !matches_scope(&e.file, scope) {
                    continue;
                }
                let tsym = &self.symbols[e.dst as usize];
                results.push(CalleeHit {
                    symbol: tsym.id.clone(),
                    qualname: tsym.qualname.clone(),
                    kind: tsym.kind.clone(),
                    file: e.file.clone(),
                    line: e.line,
                    def_file: tsym.file.clone(),
                    def_line: tsym.line,
                    confidence: e.confidence.clone(),
                    reason: e.reason_or_kind.clone(),
                    caller: caller_id.clone(),
                });
            }
        }
        results.sort_by(|a, b| {
            a.file
                .cmp(&b.file)
                .then_with(|| a.line.cmp(&b.line))
                .then_with(|| a.symbol.cmp(&b.symbol))
        });
        Some((targets, results))
    }

    pub fn inherits(
        &self,
        query: &str,
        in_file: &str,
        ancestors: bool,
        depth: i64,
        scope: &str,
    ) -> Option<(Vec<u32>, Vec<InheritHit>)> {
        let inh_kinds: Vec<String> = ["class", "interface", "enum", "record", "external"]
            .iter()
            .map(|s| (*s).to_string())
            .collect();
        let targets = self.resolve_symbol(query, in_file, true, Some(&inh_kinds));
        if targets.is_empty() {
            return None;
        }
        let mut frontier: Vec<u32> = targets.clone();
        frontier.sort_unstable();
        frontier.dedup();
        let mut visited: HashSet<u32> = frontier.iter().copied().collect();
        let mut results: Vec<InheritHit> = Vec::new();
        let mut d: i64 = 0;

        while !frontier.is_empty() && (depth <= 0 || d < depth) {
            d += 1;
            let mut nxt: Vec<u32> = Vec::new();
            for &nid in &frontier {
                if ancestors {
                    for e in self.inherits_out.slice(nid) {
                        let c = &self.symbols[e.src as usize];
                        let p = &self.symbols[e.dst as usize];
                        results.push(InheritHit {
                            file: c.file.clone(),
                            line: c.line,
                            symbol: p.id.clone(),
                            qualname: p.qualname.clone(),
                            kind: p.kind.clone(),
                            relation: e.reason_or_kind.clone(),
                            confidence: e.confidence.clone(),
                            depth: d,
                            other: c.qualname.clone(),
                        });
                        if visited.insert(e.dst) {
                            nxt.push(e.dst);
                        }
                    }
                } else {
                    for e in self.inherits_in.slice(nid) {
                        let c = &self.symbols[e.src as usize];
                        let p = &self.symbols[e.dst as usize];
                        results.push(InheritHit {
                            file: c.file.clone(),
                            line: c.line,
                            symbol: c.id.clone(),
                            qualname: c.qualname.clone(),
                            kind: c.kind.clone(),
                            relation: e.reason_or_kind.clone(),
                            confidence: e.confidence.clone(),
                            depth: d,
                            other: p.qualname.clone(),
                        });
                        if visited.insert(e.src) {
                            nxt.push(e.src);
                        }
                    }
                }
            }
            nxt.sort_unstable();
            frontier = nxt;
        }

        if !scope.is_empty() {
            results.retain(|r| matches_scope(&r.file, scope));
        }
        results.sort_by(|a, b| {
            a.file
                .cmp(&b.file)
                .then_with(|| a.line.cmp(&b.line))
                .then_with(|| a.qualname.cmp(&b.qualname))
                .then_with(|| a.depth.cmp(&b.depth))
        });
        Some((targets, results))
    }

    pub fn blast(
        &self,
        target: &str,
        in_file: &str,
        depth: i64,
        scope: &str,
    ) -> Result<(Vec<u32>, Vec<BlastHit>), String> {
        let t_norm = target.trim_end_matches('/');
        let targets: Vec<u32> = if let Some(fi) = self.files.get(t_norm) {
            let rows: Vec<u32> = self
                .by_file
                .get(t_norm)
                .map(|v| {
                    v.iter()
                        .copied()
                        .filter(|&idx| self.symbols[idx as usize].kind != "module")
                        .collect()
                })
                .unwrap_or_default();
            if rows.is_empty() && !fi.parsed {
                return Err(format!("{target} (file not parsed at v0.1)"));
            }
            rows
        } else {
            let mut base = self.resolve_symbol(target, in_file, false, None);
            if base.is_empty() {
                return Err(target.to_string());
            }
            let mut extra = Vec::new();
            for &t in &base {
                let sym = &self.symbols[t as usize];
                if is_classlike(&sym.kind) {
                    let pfx = format!("{}::{}.", sym.file, sym.qualname);
                    for (_, idx) in self.prefix_range(&pfx) {
                        extra.push(*idx);
                    }
                }
            }
            base.extend(extra);
            base
        };

        let start: HashSet<u32> = targets.iter().copied().collect();
        let mut frontier: Vec<(u32, bool)> = start.iter().map(|&id| (id, false)).collect();
        frontier.sort_unstable_by_key(|&(id, _)| id);
        let mut visited: HashSet<u32> = start.clone();
        let mut seen: HashSet<(u32, &str, i64)> = HashSet::new();
        let mut results: Vec<BlastHit> = Vec::new();
        let mut d: i64 = 0;

        while !frontier.is_empty() && (depth <= 0 || d < depth) {
            d += 1;
            let mut nxt: Vec<(u32, bool)> = Vec::new();
            for (rel_label, csr, is_inh) in [
                ("call", &self.calls_in, false),
                ("ref", &self.refs_in, false),
                ("inherits", &self.inherits_in, true),
            ] {
                for &(tid, tid_heur) in &frontier {
                    for e in csr.slice(tid) {
                        let cid = e.src;
                        if start.contains(&cid) {
                            continue;
                        }
                        let csym = &self.symbols[cid as usize];
                        let tsym = &self.symbols[tid as usize];
                        let (sf, sl) = if is_inh {
                            (csym.file.as_str(), csym.line)
                        } else {
                            (e.file.as_str(), e.line)
                        };
                        let path_heur = tid_heur || e.confidence == "heuristic";
                        let path_conf = if path_heur { "heuristic" } else { "exact" };
                        if seen.insert((cid, sf, sl)) {
                            results.push(BlastHit {
                                file: sf.to_string(),
                                line: sl,
                                symbol: csym.id.clone(),
                                qualname: csym.qualname.clone(),
                                kind: csym.kind.clone(),
                                edge: rel_label,
                                confidence: path_conf,
                                depth: d,
                                target: tsym.id.clone(),
                                def_file: csym.file.clone(),
                                def_line: csym.line,
                            });
                        }
                        if visited.insert(cid) {
                            nxt.push((cid, path_heur));
                        }
                    }
                }
            }
            nxt.sort_unstable_by_key(|&(id, _)| id);
            frontier = nxt;
        }

        if !scope.is_empty() {
            results.retain(|r| matches_scope(&r.file, scope));
        }
        results.sort_by(|a, b| {
            a.file
                .cmp(&b.file)
                .then_with(|| a.line.cmp(&b.line))
                .then_with(|| a.qualname.cmp(&b.qualname))
                .then_with(|| a.depth.cmp(&b.depth))
        });
        Ok((targets, results))
    }

    pub fn dead_code(
        &self,
        scope: &str,
        kinds: Option<&[String]>,
        confidence: &str,
    ) -> Vec<DeadCodeHit> {
        let mut kind_set: HashSet<&str> = HashSet::new();
        if let Some(ks) = kinds {
            for k in ks {
                kind_set.insert(k.as_str());
            }
        } else {
            for &k in CODE_KINDS {
                kind_set.insert(k);
            }
        }

        let mut results: Vec<DeadCodeHit> = Vec::new();
        for (i, s) in self.symbols.iter().enumerate() {
            let idx = i as u32;
            if !kind_set.contains(s.kind.as_str())
                || !s.entry_reason.is_empty()
                || s.qualname.contains("$anon")
            {
                continue;
            }
            if !matches_scope(&s.file, scope) {
                continue;
            }
            if self.calls_in.slice(idx).iter().any(|e| e.src != idx) {
                continue;
            }
            if self.refs_in.slice(idx).iter().any(|e| e.src != idx) {
                continue;
            }
            if !self.inherits_in.slice(idx).is_empty() {
                continue;
            }

            if is_classlike(&s.kind) {
                let pfx = format!("{}::{}.", s.file, s.qualname);
                let members = self.prefix_range(&pfx);
                let has_outside = std::iter::once(idx)
                    .chain(members.iter().map(|&(_, midx)| midx))
                    .any(|midx| {
                        let check_in = |csr: &CsrEdges| {
                            csr.slice(midx).iter().any(|e| {
                                e.src != idx
                                    && !self.symbols[e.src as usize].id.starts_with(&pfx)
                            })
                        };
                        check_in(&self.calls_in) || check_in(&self.refs_in)
                    });
                if has_outside {
                    continue;
                }
                let has_entry = members.iter().any(|&(_, midx)| {
                    let m = &self.symbols[midx as usize];
                    !m.entry_reason.is_empty() && m.entry_reason != "init-private"
                });
                if has_entry {
                    continue;
                }
            }

            let parent_kind = if s.parent_id.is_empty() {
                ""
            } else {
                self.id_to_idx
                    .get(&s.parent_id)
                    .map(|&pi| self.symbols[pi as usize].kind.as_str())
                    .unwrap_or("")
            };
            let likely =
                s.visibility == "private" || parent_kind == "function" || parent_kind == "method";
            let dc = if likely { "likely" } else { "possible" };
            if confidence != "all" && dc != confidence {
                continue;
            }
            results.push(DeadCodeHit {
                file: s.file.clone(),
                line: s.line,
                symbol: s.id.clone(),
                qualname: s.qualname.clone(),
                kind: s.kind.clone(),
                dead_confidence: dc,
                visibility: s.visibility.clone(),
            });
        }

        results.sort_by(|a, b| {
            (a.dead_confidence != "likely")
                .cmp(&(b.dead_confidence != "likely"))
                .then_with(|| a.file.cmp(&b.file))
                .then_with(|| a.line.cmp(&b.line))
                .then_with(|| a.qualname.cmp(&b.qualname))
        });
        results
    }

    pub fn search(&self, query: &str, kinds: Option<&[String]>, scope: &str) -> Vec<u32> {
        let q = query.to_ascii_lowercase();
        let use_qual = q.contains('.');
        let mut kind_set: HashSet<&str> = HashSet::new();
        if let Some(ks) = kinds {
            for k in ks {
                kind_set.insert(k.as_str());
            }
        } else {
            for &k in CODE_KINDS {
                kind_set.insert(k);
            }
        }

        let mut matched: Vec<(u8, u32)> = Vec::new();
        for (i, s) in self.symbols.iter().enumerate() {
            if !kind_set.contains(s.kind.as_str()) || !matches_scope(&s.file, scope) {
                continue;
            }
            let hay = if use_qual {
                &s.qualname_lower
            } else {
                &s.name_lower
            };
            if hay.contains(&q) {
                let rank = if hay == &q {
                    0u8
                } else if hay.starts_with(&q) {
                    1u8
                } else {
                    2u8
                };
                matched.push((rank, i as u32));
            }
        }

        matched.sort_by(|&(ra, ia), &(rb, ib)| {
            let sa = &self.symbols[ia as usize];
            let sb = &self.symbols[ib as usize];
            ra.cmp(&rb)
                .then_with(|| sa.file.cmp(&sb.file))
                .then_with(|| sa.line.cmp(&sb.line))
                .then_with(|| sa.id.cmp(&sb.id))
        });
        matched.into_iter().map(|(_, idx)| idx).collect()
    }

    /// Iterative Tarjan's strongly connected components over CALLS | REFERENCES | INHERITS.
    /// Returns all non-trivial SCCs (size >= 2) as sorted symbol-ID lists.
    pub fn tarjan_scc(&self) -> Vec<Vec<String>> {
        let n = self.symbols.len();
        let mut index_counter: u32 = 1;
        let mut indices = vec![0u32; n];
        let mut lowlink = vec![0u32; n];
        let mut on_stack = vec![false; n];
        let mut tarjan_stack: Vec<u32> = Vec::new();
        let mut sccs: Vec<Vec<u32>> = Vec::new();

        // Build neighbor iterator index per call frame: (node, phase 0..3, offset_in_slice)
        let mut work: Vec<(u32, u8, usize)> = Vec::new();

        for start in 0..n {
            if indices[start] != 0 {
                continue;
            }
            indices[start] = index_counter;
            lowlink[start] = index_counter;
            index_counter += 1;
            tarjan_stack.push(start as u32);
            on_stack[start] = true;
            work.push((start as u32, 0, 0));

            while let Some((v, phase, pos)) = work.last_mut() {
                let v_id = *v;
                let next_neighbor = match *phase {
                    0 => {
                        let sl = self.calls_out.slice(v_id);
                        if *pos < sl.len() {
                            let w = sl[*pos].dst;
                            *pos += 1;
                            Some(w)
                        } else {
                            *phase = 1;
                            *pos = 0;
                            continue;
                        }
                    }
                    1 => {
                        let sl = self.refs_out.slice(v_id);
                        if *pos < sl.len() {
                            let w = sl[*pos].dst;
                            *pos += 1;
                            Some(w)
                        } else {
                            *phase = 2;
                            *pos = 0;
                            continue;
                        }
                    }
                    2 => {
                        let sl = self.inherits_out.slice(v_id);
                        if *pos < sl.len() {
                            let w = sl[*pos].dst;
                            *pos += 1;
                            Some(w)
                        } else {
                            *phase = 3;
                            *pos = 0;
                            continue;
                        }
                    }
                    _ => None,
                };

                if let Some(w) = next_neighbor {
                    let wu = w as usize;
                    if indices[wu] == 0 {
                        indices[wu] = index_counter;
                        lowlink[wu] = index_counter;
                        index_counter += 1;
                        tarjan_stack.push(w);
                        on_stack[wu] = true;
                        work.push((w, 0, 0));
                    } else if on_stack[wu] {
                        let vu = v_id as usize;
                        lowlink[vu] = lowlink[vu].min(indices[wu]);
                    }
                } else {
                    let finished = work.pop().unwrap().0;
                    let fu = finished as usize;
                    if let Some(&(parent, _, _)) = work.last() {
                        let pu = parent as usize;
                        lowlink[pu] = lowlink[pu].min(lowlink[fu]);
                    }
                    if lowlink[fu] == indices[fu] {
                        let mut comp = Vec::new();
                        while let Some(w) = tarjan_stack.pop() {
                            on_stack[w as usize] = false;
                            comp.push(w);
                            if w == finished {
                                break;
                            }
                        }
                        if comp.len() >= 2 {
                            sccs.push(comp);
                        }
                    }
                }
            }
        }

        let mut out: Vec<Vec<String>> = sccs
            .into_iter()
            .map(|comp| {
                let mut ids: Vec<String> = comp
                    .into_iter()
                    .map(|idx| self.symbols[idx as usize].id.clone())
                    .collect();
                ids.sort();
                ids
            })
            .collect();
        out.sort();
        out
    }

    /// Mutually-recursive dead islands: SCCs of size >= 2 with no entry points and no incoming
    /// CALLS/REFERENCES/INHERITS edges from outside the SCC.
    pub fn dead_islands(&self, scope: &str, kinds: Option<&[String]>) -> Vec<Vec<String>> {
        let mut kind_set: HashSet<&str> = HashSet::new();
        if let Some(ks) = kinds {
            for k in ks {
                kind_set.insert(k.as_str());
            }
        } else {
            for &k in CODE_KINDS {
                kind_set.insert(k);
            }
        }

        let mut islands = Vec::new();
        for comp_ids in self.tarjan_scc() {
            let idxs: Vec<u32> = comp_ids
                .iter()
                .filter_map(|id| self.id_to_idx.get(id).copied())
                .collect();
            let member_set: HashSet<u32> = idxs.iter().copied().collect();
            let valid_members = idxs.iter().all(|&idx| {
                let s = &self.symbols[idx as usize];
                kind_set.contains(s.kind.as_str())
                    && s.entry_reason.is_empty()
                    && !s.qualname.contains("$anon")
                    && matches_scope(&s.file, scope)
            });
            if !valid_members {
                continue;
            }
            let has_external_in = idxs.iter().any(|&idx| {
                self.calls_in.slice(idx).iter().any(|e| !member_set.contains(&e.src))
                    || self.refs_in.slice(idx).iter().any(|e| !member_set.contains(&e.src))
                    || self.inherits_in.slice(idx).iter().any(|e| !member_set.contains(&e.src))
            });
            if !has_external_in {
                islands.push(comp_ids);
            }
        }
        islands
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[allow(clippy::too_many_arguments)]
    fn sym(id: &str, qn: &str, kind: &str, file: &str, line: i64, name: &str, vis: &str, parent: &str, entry: &str, lang: &str) -> SymbolRec {
        SymbolRec {
            id: id.to_string(),
            qualname: qn.to_string(),
            kind: kind.to_string(),
            file: file.to_string(),
            line,
            name: name.to_string(),
            visibility: vis.to_string(),
            parent_id: parent.to_string(),
            entry_reason: entry.to_string(),
            lang: lang.to_string(),
            name_lower: name.to_ascii_lowercase(),
            qualname_lower: qn.to_ascii_lowercase(),
        }
    }

    fn build_sample_graph() -> CsrGraph {
        let files = vec![
            FileRec { path: "app.py".into(), lang: "python".into(), loc: 20, parsed: true, package: "".into() },
            FileRec { path: "pkg/shapes.py".into(), lang: "python".into(), loc: 30, parsed: true, package: "".into() },
            FileRec { path: "src/Demo.java".into(), lang: "java".into(), loc: 20, parsed: true, package: "com.acme".into() },
        ];
        let symbols = vec![
            sym("app.py::main", "main", "function", "app.py", 5, "main", "public", "app.py::<module>", "main", "python"),
            sym("pkg/shapes.py::Shape", "Shape", "class", "pkg/shapes.py", 1, "Shape", "public", "pkg/shapes.py::<module>", "", "python"),
            sym("pkg/shapes.py::Circle", "Circle", "class", "pkg/shapes.py", 10, "Circle", "public", "pkg/shapes.py::<module>", "", "python"),
            sym("pkg/shapes.py::Ring", "Ring", "class", "pkg/shapes.py", 20, "Ring", "public", "pkg/shapes.py::<module>", "", "python"),
            sym("pkg/shapes.py::Circle.area", "Circle.area", "method", "pkg/shapes.py", 12, "area", "public", "pkg/shapes.py::Circle", "", "python"),
            sym("pkg/shapes.py::_dead", "_dead", "function", "pkg/shapes.py", 28, "_dead", "private", "pkg/shapes.py::<module>", "", "python"),
            sym("pkg/shapes.py::ping", "ping", "function", "pkg/shapes.py", 30, "ping", "private", "pkg/shapes.py::<module>", "", "python"),
            sym("pkg/shapes.py::pong", "pong", "function", "pkg/shapes.py", 35, "pong", "private", "pkg/shapes.py::<module>", "", "python"),
            sym("src/Demo.java::Demo", "Demo", "class", "src/Demo.java", 3, "Demo", "public", "src/Demo.java::<module>", "", "java"),
        ];
        let calls = vec![
            ("app.py::main".into(), "pkg/shapes.py::Circle.area".into(), "app.py".into(), 7, "exact".into(), "typed-local".into()),
            ("pkg/shapes.py::ping".into(), "pkg/shapes.py::pong".into(), "pkg/shapes.py".into(), 31, "exact".into(), "same-file".into()),
            ("pkg/shapes.py::pong".into(), "pkg/shapes.py::ping".into(), "pkg/shapes.py".into(), 36, "exact".into(), "same-file".into()),
        ];
        let refs = vec![
            ("app.py::main".into(), "pkg/shapes.py::Circle.area".into(), "app.py".into(), 7, "exact".into(), "ref-same-line".into()),
        ];
        let inherits = vec![
            ("pkg/shapes.py::Circle".into(), "pkg/shapes.py::Shape".into(), "pkg/shapes.py".into(), 10, "exact".into(), "extends".into()),
            ("pkg/shapes.py::Ring".into(), "pkg/shapes.py::Circle".into(), "pkg/shapes.py".into(), 20, "exact".into(), "extends".into()),
        ];
        CsrGraph::build(files, symbols, calls, refs, inherits)
    }

    #[test]
    fn test_resolve_and_java_fqn() {
        let g = build_sample_graph();
        let r = g.resolve_symbol("com.acme.Demo", "", false, None);
        assert_eq!(r.len(), 1);
        assert_eq!(g.symbols[r[0] as usize].id, "src/Demo.java::Demo");
        let r2 = g.resolve_symbol("Circle.area", "", false, None);
        assert_eq!(r2.len(), 1);
    }

    #[test]
    fn test_callers_precedence_and_callees() {
        let g = build_sample_graph();
        let (_, hits) = g.callers("Circle.area", "", 2, "").unwrap();
        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0].edge, "call"); // CALLS takes precedence over REFERENCES on same line
        let (_, out) = g.callees("main", "", "").unwrap();
        assert_eq!(out.len(), 1);
        assert_eq!(out[0].qualname, "Circle.area");
    }

    #[test]
    fn test_inherits_transitive() {
        let g = build_sample_graph();
        let (_, desc) = g.inherits("Shape", "", false, 0, "").unwrap();
        assert_eq!(desc.len(), 2);
        assert_eq!(desc[0].qualname, "Circle");
        assert_eq!(desc[1].qualname, "Ring");
        let (_, anc) = g.inherits("Ring", "", true, 0, "").unwrap();
        assert_eq!(anc.len(), 2);
    }

    #[test]
    fn test_blast_class_includes_members() {
        let g = build_sample_graph();
        let (_, hits) = g.blast("Circle", "", 3, "").unwrap();
        let syms: HashSet<&str> = hits.iter().map(|h| h.symbol.as_str()).collect();
        assert!(syms.contains("app.py::main"));
        assert!(syms.contains("pkg/shapes.py::Ring"));
    }

    #[test]
    fn test_dead_code_and_tarjan_dead_islands() {
        let g = build_sample_graph();
        let dead = g.dead_code("", None, "likely");
        assert_eq!(dead.len(), 1);
        assert_eq!(dead[0].qualname, "_dead");
        // Circle is live because Circle.area is called from outside!
        let all_dead = g.dead_code("", None, "all");
        assert!(!all_dead.iter().any(|d| d.qualname == "Circle"));

        // Tarjan SCC catches ping <-> pong dead island!
        let sccs = g.tarjan_scc();
        assert_eq!(sccs.len(), 1);
        assert_eq!(sccs[0], vec!["pkg/shapes.py::ping", "pkg/shapes.py::pong"]);
        let islands = g.dead_islands("", None);
        assert_eq!(islands, sccs);
    }

    #[test]
    fn test_search_ranking() {
        let g = build_sample_graph();
        let res = g.search("area", None, "");
        assert_eq!(res.len(), 1);
        assert_eq!(g.symbols[res[0] as usize].qualname, "Circle.area");
    }

    #[test]
    fn test_cyclic_inheritance_and_blast_heuristic_propagation() {
        let files = vec![
            FileRec { path: "a.py".into(), lang: "python".into(), loc: 10, parsed: true, package: "".into() },
            FileRec { path: "b.py".into(), lang: "python".into(), loc: 10, parsed: true, package: "".into() },
        ];
        let symbols = vec![
            sym("a.py::A", "A", "class", "a.py", 1, "A", "public", "a.py::<module>", "", "python"),
            sym("b.py::B", "B", "class", "b.py", 1, "B", "public", "b.py::<module>", "", "python"),
            sym("a.py::f1", "f1", "function", "a.py", 5, "f1", "public", "a.py::<module>", "", "python"),
            sym("b.py::f2", "f2", "function", "b.py", 5, "f2", "public", "b.py::<module>", "", "python"),
            sym("b.py::f3", "f3", "function", "b.py", 8, "f3", "public", "b.py::<module>", "", "python"),
        ];
        let calls = vec![
            ("b.py::f2".into(), "a.py::f1".into(), "b.py".into(), 6, "heuristic".into(), "unique-name".into()),
            ("b.py::f3".into(), "b.py::f2".into(), "b.py".into(), 9, "exact".into(), "same-file".into()),
        ];
        let inherits = vec![
            ("a.py::A".into(), "b.py::B".into(), "a.py".into(), 1, "exact".into(), "extends".into()),
            ("b.py::B".into(), "a.py::A".into(), "b.py".into(), 1, "exact".into(), "extends".into()),
        ];
        let g = CsrGraph::build(files, symbols, calls, vec![], inherits);
        // Cyclic inheritance terminates cleanly
        let (_, desc) = g.inherits("A", "", false, 0, "").unwrap();
        assert_eq!(desc.len(), 2);
        // Heuristic confidence propagates across multi-hop blast
        let (_, hits) = g.blast("f1", "", 3, "").unwrap();
        assert_eq!(hits.len(), 2);
        assert!(hits.iter().all(|h| h.confidence == "heuristic"));
        // Scope filtering
        let (_, scoped) = g.blast("f1", "", 3, "a.py").unwrap();
        assert!(scoped.is_empty());
    }

    #[test]
    fn test_self_recursion_is_still_dead_and_unparsed_file_blast_errors() {
        let files = vec![
            FileRec { path: "u.go".into(), lang: "go".into(), loc: 5, parsed: false, package: "".into() },
            FileRec { path: "rec.py".into(), lang: "python".into(), loc: 10, parsed: true, package: "".into() },
        ];
        let symbols = vec![
            sym("rec.py::fact", "fact", "function", "rec.py", 1, "fact", "private", "rec.py::<module>", "", "python"),
        ];
        let calls = vec![
            ("rec.py::fact".into(), "rec.py::fact".into(), "rec.py".into(), 2, "exact".into(), "same-file".into()),
        ];
        let g = CsrGraph::build(files, symbols, calls, vec![], vec![]);
        let dead = g.dead_code("", None, "likely");
        assert_eq!(dead.len(), 1);
        assert_eq!(dead[0].qualname, "fact");
        let err = g.blast("u.go", "", 3, "").unwrap_err();
        assert!(err.contains("not parsed"));
    }
}
