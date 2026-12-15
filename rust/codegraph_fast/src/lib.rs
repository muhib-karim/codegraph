//! Native Rust accelerator for codegraph.

pub mod graph;
pub mod walk;

#[cfg(feature = "extension-module")]
mod py_bindings {
    use crate::graph::{CsrGraph, FileRec, SymbolRec};
    use crate::walk;
    use pyo3::exceptions::PyValueError;
    use pyo3::intern;
    use pyo3::prelude::*;
    use pyo3::types::{PyBytes, PyDict, PyList, PyTuple};
    use std::collections::HashSet;
    use std::path::Path;

    type FileTuple = (String, String, i64, bool, String);
    type SymbolTuple = (
        String,
        String,
        String,
        String,
        i64,
        String,
        String,
        String,
        String,
        String,
    );
    type EdgeTuple = (String, String, String, i64, String, String);

    fn sym_to_dict<'py>(py: Python<'py>, s: &SymbolRec) -> PyResult<Bound<'py, PyDict>> {
        let d = PyDict::new(py);
        d.set_item(intern!(py, "id"), &s.id)?;
        d.set_item(intern!(py, "qualname"), &s.qualname)?;
        d.set_item(intern!(py, "kind"), &s.kind)?;
        d.set_item(intern!(py, "file"), &s.file)?;
        d.set_item(intern!(py, "line"), s.line)?;
        Ok(d)
    }

    fn sym_to_row<'py>(py: Python<'py>, s: &SymbolRec) -> PyResult<Bound<'py, PyTuple>> {
        PyTuple::new(
            py,
            [
                s.id.clone().into_pyobject(py)?.into_any(),
                s.qualname.clone().into_pyobject(py)?.into_any(),
                s.kind.clone().into_pyobject(py)?.into_any(),
                s.file.clone().into_pyobject(py)?.into_any(),
                s.line.into_pyobject(py)?.into_any(),
                s.name.clone().into_pyobject(py)?.into_any(),
                s.visibility.clone().into_pyobject(py)?.into_any(),
                s.parent_id.clone().into_pyobject(py)?.into_any(),
                s.entry_reason.clone().into_pyobject(py)?.into_any(),
                s.lang.clone().into_pyobject(py)?.into_any(),
            ],
        )
    }

    #[pyclass]
    pub struct GraphEngine {
        inner: CsrGraph,
    }

    #[pymethods]
    impl GraphEngine {
        #[new]
        fn new(
            files: Vec<FileTuple>,
            symbols: Vec<SymbolTuple>,
            calls: Vec<EdgeTuple>,
            refs: Vec<EdgeTuple>,
            inherits: Vec<EdgeTuple>,
        ) -> Self {
            let file_recs = files
                .into_iter()
                .map(|(path, lang, loc, parsed, package)| FileRec {
                    path,
                    lang,
                    loc,
                    parsed,
                    package,
                })
                .collect();
            let sym_recs = symbols
                .into_iter()
                .map(
                    |(id, qualname, kind, file, line, name, visibility, parent_id, entry_reason, lang)| {
                        let name_lower = name.to_ascii_lowercase();
                        let qualname_lower = qualname.to_ascii_lowercase();
                        SymbolRec {
                            id,
                            qualname,
                            kind,
                            file,
                            line,
                            name,
                            visibility,
                            parent_id,
                            entry_reason,
                            lang,
                            name_lower,
                            qualname_lower,
                        }
                    },
                )
                .collect();
            Self {
                inner: CsrGraph::build(file_recs, sym_recs, calls, refs, inherits),
            }
        }

        fn resolve_symbol<'py>(
            &self,
            py: Python<'py>,
            query: &str,
            in_file: &str,
            allow_external: bool,
            kinds: Option<Vec<String>>,
        ) -> PyResult<Bound<'py, PyList>> {
            let idxs = self
                .inner
                .resolve_symbol(query, in_file, allow_external, kinds.as_deref());
            let out = PyList::empty(py);
            for idx in idxs {
                out.append(sym_to_row(py, &self.inner.symbols[idx as usize])?)?;
            }
            Ok(out)
        }

        fn callers<'py>(
            &self,
            py: Python<'py>,
            query: &str,
            in_file: &str,
            depth: i64,
            scope: &str,
        ) -> PyResult<Option<(Bound<'py, PyList>, Bound<'py, PyList>)>> {
            let Some((targets, hits)) = self.inner.callers(query, in_file, depth, scope) else {
                return Ok(None);
            };
            let res_targets = PyList::empty(py);
            for idx in targets {
                res_targets.append(sym_to_dict(py, &self.inner.symbols[idx as usize])?)?;
            }
            let res_hits = PyList::empty(py);
            for h in hits {
                let d = PyDict::new(py);
                let cite = format!("{}:{}", h.file, h.line);
                d.set_item(intern!(py, "citation"), &cite)?;
                d.set_item(intern!(py, "file"), &h.file)?;
                d.set_item(intern!(py, "line"), h.line)?;
                d.set_item(intern!(py, "symbol"), &h.symbol)?;
                d.set_item(intern!(py, "qualname"), &h.qualname)?;
                d.set_item(intern!(py, "kind"), &h.kind)?;
                d.set_item(intern!(py, "edge"), h.edge)?;
                d.set_item(intern!(py, "confidence"), &h.confidence)?;
                d.set_item(intern!(py, "reason"), &h.reason)?;
                d.set_item(intern!(py, "depth"), h.depth)?;
                d.set_item(intern!(py, "via"), &cite)?;
                d.set_item(intern!(py, "target"), &h.target)?;
                d.set_item(intern!(py, "def"), format!("{}:{}", h.def_file, h.def_line))?;
                res_hits.append(d)?;
            }
            Ok(Some((res_targets, res_hits)))
        }

        fn callees<'py>(
            &self,
            py: Python<'py>,
            target: &str,
            in_file: &str,
            scope: &str,
        ) -> PyResult<Option<(Bound<'py, PyList>, Bound<'py, PyList>)>> {
            let Some((targets, hits)) = self.inner.callees(target, in_file, scope) else {
                return Ok(None);
            };
            let res_targets = PyList::empty(py);
            for idx in targets {
                res_targets.append(sym_to_dict(py, &self.inner.symbols[idx as usize])?)?;
            }
            let res_hits = PyList::empty(py);
            for h in hits {
                let d = PyDict::new(py);
                d.set_item(intern!(py, "symbol"), &h.symbol)?;
                d.set_item(intern!(py, "qualname"), &h.qualname)?;
                d.set_item(intern!(py, "kind"), &h.kind)?;
                d.set_item(intern!(py, "file"), &h.file)?;
                d.set_item(intern!(py, "line"), h.line)?;
                d.set_item(intern!(py, "citation"), format!("{}:{}", h.file, h.line))?;
                d.set_item(intern!(py, "def"), format!("{}:{}", h.def_file, h.def_line))?;
                d.set_item(intern!(py, "confidence"), &h.confidence)?;
                d.set_item(intern!(py, "reason"), &h.reason)?;
                d.set_item(intern!(py, "caller"), &h.caller)?;
                d.set_item(intern!(py, "edge"), intern!(py, "call"))?;
                res_hits.append(d)?;
            }
            Ok(Some((res_targets, res_hits)))
        }

        fn inherits<'py>(
            &self,
            py: Python<'py>,
            query: &str,
            in_file: &str,
            ancestors: bool,
            depth: i64,
            scope: &str,
        ) -> PyResult<Option<(Bound<'py, PyList>, Bound<'py, PyList>)>> {
            let Some((targets, hits)) =
                self.inner.inherits(query, in_file, ancestors, depth, scope)
            else {
                return Ok(None);
            };
            let res_targets = PyList::empty(py);
            for idx in targets {
                res_targets.append(sym_to_dict(py, &self.inner.symbols[idx as usize])?)?;
            }
            let other_key = if ancestors {
                intern!(py, "declared_by")
            } else {
                intern!(py, "parent")
            };
            let res_hits = PyList::empty(py);
            for h in hits {
                let d = PyDict::new(py);
                d.set_item(intern!(py, "citation"), format!("{}:{}", h.file, h.line))?;
                d.set_item(intern!(py, "file"), &h.file)?;
                d.set_item(intern!(py, "line"), h.line)?;
                d.set_item(intern!(py, "symbol"), &h.symbol)?;
                d.set_item(intern!(py, "qualname"), &h.qualname)?;
                d.set_item(intern!(py, "kind"), &h.kind)?;
                d.set_item(intern!(py, "relation"), &h.relation)?;
                d.set_item(intern!(py, "confidence"), &h.confidence)?;
                d.set_item(intern!(py, "depth"), h.depth)?;
                d.set_item(other_key, &h.other)?;
                res_hits.append(d)?;
            }
            Ok(Some((res_targets, res_hits)))
        }

        fn blast<'py>(
            &self,
            py: Python<'py>,
            target: &str,
            in_file: &str,
            depth: i64,
            scope: &str,
        ) -> PyResult<(Option<String>, Bound<'py, PyList>, Bound<'py, PyList>)> {
            match self.inner.blast(target, in_file, depth, scope) {
                Err(msg) => Ok((Some(msg), PyList::empty(py), PyList::empty(py))),
                Ok((targets, hits)) => {
                    let res_targets = PyList::empty(py);
                    for idx in targets {
                        res_targets.append(sym_to_dict(py, &self.inner.symbols[idx as usize])?)?;
                    }
                    let res_hits = PyList::empty(py);
                    for h in hits {
                        let d = PyDict::new(py);
                        let cite = format!("{}:{}", h.file, h.line);
                        d.set_item(intern!(py, "citation"), &cite)?;
                        d.set_item(intern!(py, "file"), &h.file)?;
                        d.set_item(intern!(py, "line"), h.line)?;
                        d.set_item(intern!(py, "symbol"), &h.symbol)?;
                        d.set_item(intern!(py, "qualname"), &h.qualname)?;
                        d.set_item(intern!(py, "kind"), &h.kind)?;
                        d.set_item(intern!(py, "edge"), h.edge)?;
                        d.set_item(intern!(py, "confidence"), h.confidence)?;
                        d.set_item(intern!(py, "depth"), h.depth)?;
                        d.set_item(intern!(py, "via"), &cite)?;
                        d.set_item(intern!(py, "target"), &h.target)?;
                        d.set_item(intern!(py, "def"), format!("{}:{}", h.def_file, h.def_line))?;
                        res_hits.append(d)?;
                    }
                    Ok((None, res_targets, res_hits))
                }
            }
        }

        fn dead_code<'py>(
            &self,
            py: Python<'py>,
            scope: &str,
            kinds: Option<Vec<String>>,
            confidence: &str,
        ) -> PyResult<Bound<'py, PyList>> {
            let hits = self.inner.dead_code(scope, kinds.as_deref(), confidence);
            let out = PyList::empty(py);
            for h in hits {
                let d = PyDict::new(py);
                d.set_item(intern!(py, "citation"), format!("{}:{}", h.file, h.line))?;
                d.set_item(intern!(py, "file"), &h.file)?;
                d.set_item(intern!(py, "line"), h.line)?;
                d.set_item(intern!(py, "symbol"), &h.symbol)?;
                d.set_item(intern!(py, "qualname"), &h.qualname)?;
                d.set_item(intern!(py, "kind"), &h.kind)?;
                d.set_item(intern!(py, "confidence"), intern!(py, "exact"))?;
                d.set_item(intern!(py, "dead_confidence"), h.dead_confidence)?;
                d.set_item(intern!(py, "visibility"), &h.visibility)?;
                out.append(d)?;
            }
            Ok(out)
        }

        fn search<'py>(
            &self,
            py: Python<'py>,
            query: &str,
            kinds: Option<Vec<String>>,
            scope: &str,
        ) -> PyResult<Bound<'py, PyList>> {
            let idxs = self.inner.search(query, kinds.as_deref(), scope);
            let out = PyList::empty(py);
            for idx in idxs {
                let s = &self.inner.symbols[idx as usize];
                let d = sym_to_dict(py, s)?;
                d.set_item(intern!(py, "symbol"), &s.id)?;
                d.set_item(intern!(py, "name"), &s.name)?;
                d.set_item(intern!(py, "lang"), &s.lang)?;
                d.set_item(intern!(py, "citation"), format!("{}:{}", s.file, s.line))?;
                d.set_item(intern!(py, "confidence"), intern!(py, "exact"))?;
                d.set_item(intern!(py, "reason"), intern!(py, "name-match"))?;
                out.append(d)?;
            }
            Ok(out)
        }

        fn tarjan_scc(&self) -> Vec<Vec<String>> {
            self.inner.tarjan_scc()
        }

        fn dead_islands(&self, scope: &str, kinds: Option<Vec<String>>) -> Vec<Vec<String>> {
            self.inner.dead_islands(scope, kinds.as_deref())
        }
    }

    #[pyfunction]
    #[pyo3(signature = (root, skip_dirs, include_parsed_bytes=false))]
    fn walk_and_hash<'py>(
        py: Python<'py>,
        root: &str,
        skip_dirs: Vec<String>,
        include_parsed_bytes: bool,
    ) -> PyResult<Bound<'py, PyList>> {
        let skip: HashSet<String> = skip_dirs.into_iter().collect();
        let scanned = py
            .allow_threads(|| walk::walk_and_hash(Path::new(root), &skip, include_parsed_bytes))
            .map_err(PyValueError::new_err)?;
        let out = PyList::empty(py);
        for f in scanned {
            let content_obj: PyObject = match f.content {
                Some(bytes) => PyBytes::new(py, &bytes).into_any().unbind(),
                None => py.None(),
            };
            let tup = PyTuple::new(
                py,
                [
                    f.rel_path.into_pyobject(py)?.into_any(),
                    f.lang.into_pyobject(py)?.into_any(),
                    f.loc.into_pyobject(py)?.into_any(),
                    f.sha256.into_pyobject(py)?.into_any(),
                    content_obj.into_bound(py),
                ],
            )?;
            out.append(tup)?;
        }
        Ok(out)
    }

    #[pyfunction]
    fn hash_files(py: Python<'_>, root: &str, paths: Vec<String>) -> Vec<(String, Option<String>)> {
        py.allow_threads(|| walk::hash_files(Path::new(root), &paths))
    }

    #[pyfunction]
    fn prescan_identifiers(src: &[u8]) -> (usize, Vec<String>) {
        walk::prescan_identifiers(src)
    }

    #[pymodule]
    fn codegraph_fast(m: &Bound<'_, PyModule>) -> PyResult<()> {
        m.add_class::<GraphEngine>()?;
        m.add_function(wrap_pyfunction!(walk_and_hash, m)?)?;
        m.add_function(wrap_pyfunction!(hash_files, m)?)?;
        m.add_function(wrap_pyfunction!(prescan_identifiers, m)?)?;
        Ok(())
    }
}
