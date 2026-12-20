<p align="center"><img src="docs/assets/brand/banner.png" alt="codegraph" width="100%"></p>

<!-- vet-brand-kit:start -->
<p align="center">
  <img src="docs/assets/brand/logo.svg" alt="CodeGraph logo" width="60" height="60">
</p>

<p align="center">
  <a href="https://muhib-karim.github.io/codegraph/"><img src="docs/assets/brand/btn-site.svg" alt="Live Site"></a>
  <a href="#usage"><img src="docs/assets/brand/btn-quickstart.svg" alt="Quickstart"></a>
  <a href="#architecture"><img src="docs/assets/brand/btn-architecture.svg" alt="Queries"></a>
  <a href="SECURITY.md"><img src="docs/assets/brand/btn-security.svg" alt="Security"></a>
</p>
<!-- vet-brand-kit:end -->


# codegraph

[![CI](https://github.com/muhib-karim/codegraph/actions/workflows/ci.yml/badge.svg)](https://github.com/muhib-karim/codegraph/actions/workflows/ci.yml)
[![CodeQL](https://github.com/muhib-karim/codegraph/actions/workflows/codeql.yml/badge.svg)](https://github.com/muhib-karim/codegraph/actions/workflows/codeql.yml)
[![Pages](https://github.com/muhib-karim/codegraph/actions/workflows/pages.yml/badge.svg)](https://muhib-karim.github.io/codegraph/)
[![Latest Release](https://img.shields.io/github/v/release/muhib-karim/codegraph?style=for-the-badge&color=F6B13E&label=Release)](https://github.com/muhib-karim/codegraph/releases/latest)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-3776ab)
![Languages](https://img.shields.io/badge/indexes-Python%20%7C%20Java%20%7C%20TypeScript%20%7C%20JavaScript-0f766e)
![Typed](https://img.shields.io/badge/mypy-strict-2a6db2)
[![License](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)
[![Evaluation](https://img.shields.io/badge/eval-74%20labelled%20questions-0f766e)](#evaluation)
[![Cite](https://img.shields.io/badge/cite-CITATION.cff-informational)](CITATION.cff)
[![GitHub Stars](https://img.shields.io/github/stars/muhib-karim/codegraph?style=for-the-badge&color=FBBF24&label=Stars)](https://github.com/muhib-karim/codegraph/stargazers)
[![GitHub Forks](https://img.shields.io/github/forks/muhib-karim/codegraph?style=for-the-badge&color=38BDF8&label=Forks)](https://github.com/muhib-karim/codegraph/network/members)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-Support-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=071222&labelColor=0B192E)](https://buymeacoffee.com/muhib.karim)

**Website and live demo: [muhib-karim.github.io/codegraph](https://muhib-karim.github.io/codegraph/)** ·
Docs: [MCP setup](docs/MCP.md) · [Benchmark](bench/README.md) · [Design](DESIGN.md) ·
[Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

codegraph answers structural questions about a Python, Java, TypeScript or
JavaScript codebase: where a symbol is defined, who calls it, what it calls,
what inherits from it, what looks unused and what a change might affect. It is
for developers and coding agents that need checkable evidence before they
rename, delete or refactor code. Every answer is a symbol identity plus a
`file:line` citation that you can open and verify.

Text search is the usual tool for these questions, and it is not enough. It
matches names in comments and in unrelated classes. It cannot follow an import
or tell two overloads apart. codegraph parses the code with Tree-sitter,
resolves names into an embedded graph database and answers with graph queries.
Each relationship carries a confidence tag. There is no LLM in the answer path.

[![The codegraph Pages demo: a graph of the test fixtures with the impact of `scale` highlighted and its cited call sites listed](docs/assets/demo.png)](https://muhib-karim.github.io/codegraph/)

*The [Pages demo](https://muhib-karim.github.io/codegraph/) runs in the browser
from a bundled index of this repository's test fixtures; no backend.*

| Question | CLI | MCP tool | Evidence |
|---|---|---|---|
| Which symbols match a name? | `search` | `search` | Declaration |
| Where is this symbol defined? | | `find_symbol` | Declaration |
| Who calls or references it? | `callers` | `callers` | Call or value-reference site |
| What does it call? | `callees` | `callees` | Call site, plus target declaration |
| What might a change affect? | `impact` (alias `blast`) | `impact` (alias `blast_radius`) | Reverse call, reference or inheritance site |
| Which classes inherit from it? | `inherits` | `inherits` | Class declaring the inheritance edge |
| What appears unused? | `dead-code` | `dead_code` | Candidate declaration |
| Is this snapshot current? | `stats` (stored metadata) | `index_status` (SHA-256 staleness) | File starts and coverage counts |


<!-- vet-poster:start -->
<p align="center">
  <img src="docs/assets/brand/poster.png" alt="CodeGraph architecture overview" width="100%">
</p>
<!-- vet-poster:end -->

## Install

Use Python 3.11 or 3.12.

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install "codegraph[mcp] @ git+https://github.com/muhib-karim/codegraph"
```

From a checkout, `pip install -e '.[dev,mcp]'` also installs the test and lint
tools. The core install does not need the MCP SDK. Indexing and queries never
execute repository source code.

## Usage

```sh
codegraph index path/to/repo               # writes path/to/repo/.codegraph/graph.lbug
codegraph search scale --repo path/to/repo
codegraph callers make --repo path/to/repo
codegraph callees main --repo path/to/repo
codegraph impact src/util.ts --repo path/to/repo --depth 2
codegraph inherits Shape --repo path/to/repo
codegraph dead-code --repo path/to/repo --confidence likely
codegraph explore --repo path/to/repo      # read-only loopback explorer
```

A captured session against the committed `mini` fixture, after indexing:

```text
$ codegraph callers make --repo tests/fixtures/mini
app.py:6	main	function	exact	1	app.py:5
app.py:10	main	function	exact	1	app.py:5
$ codegraph inherits Shape --repo tests/fixtures/mini
pkg/shapes.py:15	Circle	class	exact	1
pkg/shapes.py:23	Ring	class	exact	2
$ codegraph dead-code --repo tests/fixtures/mini --confidence likely
decoys.py:8	_unused_helper	function	likely
pkg/shapes.py:28	_orphan	function	likely
src/demo/Dog.java:5	Dog.unusedField	field	likely
src/demo/Dog.java:14	Dog.bark	method	likely
src/demo/Dog.java:16	Dog.neverCalled	method	likely
```

Each row is tab-separated: citation, symbol, kind, confidence, then traversal
depth where it applies. For `callers` and `impact` the last column is the
caller's own declaration; for `callees` it is the target's declaration.

Useful options:

- `--json` prints machine-readable output; `--db PATH` selects a custom database.
- A symbol can be a bare name, a qualified name, or a full `path::qualname/arity` ID.
- `--in FILE` picks the definition in one file when a name is ambiguous.
- `--scope PREFIX` keeps only results under a path prefix.
- `--limit N` and `--cursor C` page through `callers`, `callees` and `blast`/`impact` with keyset cursors (see Pagination below).

The exit code is 0 for a completed query, including an empty result. It is 2
for an unknown target and 1 for a database or operational error. Indexing builds
a staging snapshot and replaces the database atomically (`os.replace`), so a
reader that opened the old snapshot keeps a complete old graph until it reopens;
new connections see the complete new graph.

### Pagination

`callers`, `callees` and `impact`/`blast` accept `--limit N` and `--cursor C`.
A page returns `next_cursor` in `--json` output (text output prints
`# next cursor: ...` on stderr); pass it back as `--cursor` to continue after
the last row of the previous page:

```sh
codegraph callers make --repo tests/fixtures/mini --limit 1 --json
codegraph callers make --repo tests/fixtures/mini --limit 1 --cursor CURSOR --json
```

Cursors are keyset positions in the query's deterministic order, so a page
stays stable when rows before the cursor are added or removed between requests.
`callers` covers incoming calls and value references; `impact`/`blast` walks
reverse calls, references and inheritance up to `--depth N` (default 3, 0 =
unbounded), printing the `file:line` citation and the depth for every affected
site.

### Languages

| Language | Extensions | Resolved |
|---|---|---|
| Python | `.py` | scopes, imports, `self`/`super`, constructed locals and attributes, arity |
| Java | `.java` | packages, imports, declared types, overloads by arity, `this`/`super`, method references |
| TypeScript | `.ts` `.tsx` `.mts` `.cts` | ES imports, re-export barrels, default exports, classes, interfaces, enums, parameter properties, typed and constructed locals, JSX components |
| JavaScript | `.js` `.jsx` `.mjs` `.cjs` | ES imports, CommonJS `require`/`module.exports`, classes, arrow functions |

Relative JS/TS specifiers resolve in Node/TypeScript order (`./x` tries
`x.ts`, `x.tsx`, ... then `x/index.*`; `./x.js` also finds `x.ts`).

Bare specifiers resolve inside the repository when the repository's config
maps them (read at index time):

- `tsconfig.json`/`jsconfig.json`: `compilerOptions.paths` (exact and `*`
  wildcard patterns, multiple targets tried in order), `compilerOptions.baseUrl`
  lookups and relative `extends` chains. The nearest config whose directory
  contains the importing file applies; `baseUrl` stays anchored to the config
  that declared it, and a child config overrides `paths`/`baseUrl`.
- Workspace `package.json`: `exports` subpath maps with `*` patterns and
  `types`/`import`/`require`/`default` conditions, falling back to
  `types`/`module`/`main` (and `index.*`) when there is no `exports`.
- `node_modules` is not indexed, so third-party packages stay external.

## MCP server

Install the `mcp` extra and index your repository. Then add this JSON to the
configuration of an MCP-capable agent that supports stdio servers, replacing
the two absolute paths. The test suite parses this exact snippet and runs its
command through the official SDK client.

```json
{
  "mcpServers": {
    "codegraph": {
      "command": "/absolute/path/to/codegraph/.venv/bin/codegraph",
      "args": ["mcp", "--repo", "/absolute/path/to/repo"]
    }
  }
}
```

Claude Code:

```sh
claude mcp add codegraph -- /absolute/path/to/codegraph/.venv/bin/codegraph mcp --repo /absolute/path/to/repo
```

Codex CLI (`~/.codex/config.toml`):

```toml
[mcp_servers.codegraph]
command = "/absolute/path/to/codegraph/.venv/bin/codegraph"
args = ["mcp", "--repo", "/absolute/path/to/repo"]
```

[docs/MCP.md](docs/MCP.md) has the full tool reference. In short: the server
exposes `index_status`, `search`, `find_symbol`, `callers`, `callees`,
`impact`, `blast_radius`, `inherits` and `dead_code`, and opens the database
read-only. It offers no raw query language, no write operations and no way for
a client to choose a different repository. Path arguments must name indexed
paths inside the stored repository root; traversal, absolute paths and
symlinks that point outside are rejected with a tool error.

An agent should call `index_status` first. It reports parser coverage and
whether the snapshot is stale, by comparing SHA-256 content hashes and listing
added and deleted files. Responses include `results`, `total`, `truncated`,
`next_offset` and, for `callers`/`callees`/`inherits`/`impact`/`blast_radius`,
`next_cursor` when more rows exist; tools accept `limit` (1 to 100), `offset`
and a keyset `cursor` (pass `next_cursor` back). Traversal depth is 1 to 10. Definitions have confidence `exact`; relationship results keep the
tag stored on the graph edge. An empty answer is an empty result list, never an
invented citation. Stdout carries only the protocol. See the
[MCP specification](https://modelcontextprotocol.io/specification).

## Architecture

```mermaid
flowchart LR
    R[Repository] --> D[discover.py<br/>walk + classify]
    D --> PY[extract_python.py]
    D --> JV[extract_java.py]
    D --> TS[extract_ts.py<br/>TS / TSX / JS]
    PY & JV & TS --> FI[FileInfo records<br/>symbols, calls, refs,<br/>imports, bases, types]
    FI --> RS[resolve.py<br/>bases, imports, calls, refs<br/>+ confidence tags]
    RS --> ST[store.py<br/>CSV bulk load]
    ST --> G[(LadybugDB<br/>embedded graph)]
    G --> Q[queries.py]
    Q --> CLI[cli.py]
    Q --> SV[service.py<br/>path guards, paging]
    SV --> MCP[mcp_server.py<br/>stdio]
    Q --> EX[explorer<br/>loopback HTTP]
    SV --> EV[evaluation.py<br/>74 labelled questions]
    SV --> BN[bench/run.py<br/>CI benchmark]
    G --> SITE[scripts/build_site.py<br/>Pages demo JSON]
```

Indexing runs in two passes. Pass 1 parses each file on its own and records
declarations, imports, base classes, call sites, value references and simple
type facts. Pass 2 sees the whole repository: it resolves bases first (so
inherited members can be found), then imports, calls and references, and tags
every edge `exact` or `heuristic` with a reason. Calls into the standard
library or third-party packages are counted, not stored. The graph schema is
unchanged since 1.0.0.

## Benchmark

The `benchmark` CI job clones three pinned public repositories, indexes each in
a fresh process and times the query paths the MCP server uses. The table is
copied unchanged from one CI run; see [bench/README.md](bench/README.md) for the
method and how to run it yourself.

Runner: GitHub Actions · ubuntu24 20261018.339.1 · Linux 7.0.0-1017-azure · x86_64 · 4 CPUs · Python 3.12.15. Date (UTC): 2026-10-22. codegraph 1.1.0, commit b3daafac4283, run 39707970318.

| Repository | Ref | Parsed files | Parsed LOC | Symbols | Edges | Index (s) | Peak RSS (MB) | callers | callees | impact | search |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| requests (Python) | `v2.32.3` | 36 | 11209 | 928 | 946 | 0.41 | 123.7 | 4.91 ms | 4.12 ms | 15.28 ms | 2.83 ms |
| zod (TypeScript) | `v3.23.8` | 170 | 30994 | 1717 | 7275 | 0.87 | 127.0 | 8.32 ms | 8.06 ms | 14.01 ms | 2.14 ms |
| gson (Java) | `gson-parent-2.11.0` | 249 | 53021 | 5757 | 27395 | 1.51 | 156.4 | 116.26 ms | 21.23 ms | 181.14 ms | 6.98 ms |

Query columns are medians of 20 runs after a warm-up, with limit 100. Targets
are chosen from each graph (the most-called function or method, and the
function with the most outgoing calls), not hand-picked. Numbers from other
machines are not comparable.

### Optional native Rust accelerator (`codegraph_fast`)

For larger repositories and repeated queries (MCP server, local explorer, multi-hop impact, and dead-code scans), an optional PyO3/maturin Rust crate lives in [`rust/codegraph_fast/`](rust/codegraph_fast/). When built and installed, `codegraph` loads it transparently via `codegraph/accel.py`; when absent—or when `CODEGRAPH_DISABLE_RUST=1` is set—it falls back to a behavior-identical indexed pure-Python CSR engine.

Accelerated subsystems:
- **Rayon parallel file walker, LOC counter & SHA-256 hasher** (`walk_and_hash`, `hash_files`, `prescan_identifiers`), pruning ignored directories and symlinks across all CPU cores.
- **Compressed Sparse Row (CSR) graph engine** (`GraphEngine`) for `resolve_symbol`, `callers`, `callees`, `inherits`, `blast`/`impact`, `dead_code`, and `search`, replacing per-hop and N+1 Cypher scans with O(1) CSR adjacency slices and O(log N) binary-search prefix scans.
- **Iterative Tarjan SCC & dead-island detection** (`tarjan_scc`, `dead_islands`) to find mutually-recursive dead cycles that single-hop in-degree checks miss.

Build from source (requires Rust toolchain and `maturin`):

```sh
maturin build --release -m rust/codegraph_fast/Cargo.toml
pip install rust/codegraph_fast/target/wheels/codegraph_fast-*.whl
```

Reproducible benchmark (`python benchmarks/bench_rust_accel.py` on Linux x86_64, 8 vCPUs, Python 3.13.18; synthetic multi-language repo with 1,503 files, 6,611 symbols, 5,403 edges):

| Operation | Baseline (serial / Cypher) | Optimized Python (`CODEGRAPH_DISABLE_RUST=1`) | Rust `codegraph_fast` | Speedup vs Baseline |
|---|---:|---:|---:|---:|
| `walk_and_hash` (1,503 files) | 35.302 ms | 25.112 ms | 6.167 ms | **5.72x** |
| `callers` (depth 2) | 10.411 ms | 2.340 ms | 2.437 ms | **4.27x** |
| `blast` / `impact` (depth 3) | 9.080 ms | 0.019 ms | 0.013 ms | **698.46x** |
| `dead_code` (full scan) | 130.956 ms | 7.329 ms | 3.072 ms | **42.63x** |
| `search` (ranked substring) | 2.297 ms | 2.121 ms | 1.013 ms | **2.27x** |
| `tarjan_scc` (cycle detection) | 8.648 ms | 8.648 ms | 0.550 ms | **15.72x** |
| `GraphService.status` (SHA-256) | 87.981 ms | 87.981 ms | 73.314 ms | **1.20x** |

## Evaluation

```sh
codegraph eval
```

The command indexes the three labelled fixture repositories (`mini`,
`workflow` and the TypeScript/JavaScript `workflow_ts`) into temporary
databases. It then runs 74 hand-labelled questions through two retrievers, the
graph and a text-search baseline, and scores both. It writes
[a Markdown report](eval/reports/latest.md) and
[the full JSON evidence](eval/reports/latest.json). The report records the
exact command and SHA-256 hashes of the question file and every fixture file.
No network, external harness, browser or model is needed.

The questions cover callers, inheritance, unused candidates, change impact and
symbol lookup in Python (32 questions), Java (18), TypeScript (12) and
JavaScript (12). Labels follow the fixture source and the intended language
behavior. Some questions involve runtime
dispatch and same-arity overloads that the resolver cannot answer correctly;
they stay in the set and count as failures. Each expected answer has a symbol
ID and a `file:line` citation. [The label policy](eval/README.md) documents
the semantics, empty-answer conventions, confidence breakdowns and how to
extend the suite.

The baseline is whole-word text search. It borrows declaration spans from the
index only to map each hit to the same symbol IDs; it never reads resolved
edges. Matches in comments and strings count, which is what the decoys test.
It does no transitive traversal, type resolution or import binding. Both
retrievers get the same question arguments, and neither sees the expected
answers.

Actual overall results from `codegraph eval` (macro averages; hit@5):

| Retriever | Precision | Recall | F1 | MRR | hit@5 | Citation accuracy |
|---|---:|---:|---:|---:|---:|---:|
| Graph | 0.9054 | 0.8959 | 0.8904 | 0.9155 | 0.9155 | 0.9054 |
| Text baseline | 0.7658 | 0.8507 | 0.7588 | 0.8333 | 0.9577 | 0.7703 |

By language (F1 and citation accuracy; the report has every metric):

| Language | Questions | Graph F1 | Text F1 | Graph citation accuracy | Text citation accuracy |
|---|---:|---:|---:|---:|---:|
| Python | 32 | 0.9271 | 0.8187 | 0.9375 | 0.8021 |
| Java | 18 | 0.8704 | 0.7574 | 0.8889 | 0.7778 |
| TypeScript | 12 | 0.8796 | 0.5710 | 0.9167 | 0.6389 |
| JavaScript | 12 | 0.8333 | 0.7889 | 0.8333 | 0.8056 |

How to read the table:

- Precision, recall and F1 compare distinct symbol IDs.
- MRR and hit@5 use the first relevant result in the tool's deterministic
  output order (file and line, with `likely` dead-code candidates first). There
  is no learned relevance score.
- Citation accuracy is the share of returned `(symbol, file, line)` tuples that
  match a labelled tuple.
- MRR and hit@5 read the same ranked list per question, so they match
  whenever the first relevant result is either ranked first or missing from
  the top 5. That is why the graph row shows 0.9155 for both.
- Three questions have an empty expected answer. They are excluded from MRR
  and hit@5.

The baseline has the higher hit@5 because it returns broader matches. The graph
returns fewer decoys but misses edges that only exist at runtime. These are
results on small fixtures written for this project. They are not a claim about
performance on arbitrary repositories.

## Design decisions

- **No LLM in answers.** Every result traces back to a stored declaration or
  edge. Queries are deterministic, so the evaluation is reproducible.
- **Confidence tags are part of the evidence.** `exact` means a static binding
  under the resolver's rules; it does not prove the runtime target. `heuristic`
  marks unique-name guesses, arity mismatches and ambiguous overloads. The
  dead-code tags `likely` and `possible` classify candidates. Neither means a
  symbol is safe to delete.
- **Embedded graph database.** Typed relationships and reverse traversal work
  without a database server. LadybugDB stores the snapshot locally. The process
  uses a 64 MiB buffer pool and two database worker threads; this is not a cap
  on total memory.
- **Small dependency surface.** The parser adapters, resolver, queries and
  explorer live in this repository. Tree-sitter, the database and the optional
  MCP SDK are ordinary dependencies.
- **One binding model for dynamic languages.** TypeScript and JavaScript
  imports (ES modules, CommonJS `require`, default exports and re-export
  barrels) are mapped onto the same lexical binding path the resolver uses for
  Python, so all four languages answer the same questions the same way.

[DESIGN.md](DESIGN.md) records the original contracts, and
[the v1 addendum](docs/DESIGN-v1.md) describes the interfaces added in 1.0.0.
[docs/MCP.md](docs/MCP.md) covers MCP client setup.
The other files in `docs/` are historical design notes. Some refer to external
evaluation artifacts that are not part of this repository.

## Limitations

- Reflection, framework registration, dynamic attributes and runtime dispatch
  are only partly handled. In JS/TS, receivers whose type comes from a call
  result or a library are matched by unique name (`heuristic`) or not at all.
- Java overloads are resolved by arity, not by argument types. JavaScript calls
  are not arity-checked, because the language allows any argument count;
  TypeScript calls are checked against declared parameters.
- Calls across language boundaries are not resolved. TS/JS monorepo resolution
  covers repo-local `tsconfig` `paths`/`baseUrl` and workspace package
  `exports`/`main`; `node_modules`, TypeScript project references and path
  mappings that point outside the repository stay external.
- A bare name prefers an exact qualified-name match, so a top-level function
  can hide methods with the same name. Use a qualified name or full ID instead.
- A dead-code result is an unused candidate under local analysis. It is not
  proof that the code is unreachable. Exported JS/TS symbols are `possible`.
- The evaluation fixtures are small and were written for this project. They
  are not an independent benchmark.
- Indexing replaces the snapshot atomically; an already-open reader keeps the
  old complete snapshot until it reconnects, so long-lived servers should be
  reopened to see a rebuild.
- The explorer and the freshness checks assume a trusted local repository.
- On syntactically invalid files, parser recovery can keep partial symbols.

## Roadmap

1. Overload resolution by argument type, and explicit candidate sets for
   dynamic dispatch.
3. ~~Atomic snapshot replacement~~ (implemented via staging DB + `os.replace`).
4. Pagination inside the database, and evaluation on larger, independently
   labelled repositories.

New languages should come with their own fixtures, query-level tests and
citation conventions.

## Tech stack

- **Language:** Python
- **Frameworks and tools:** Playwright, pytest, Ruff, mypy, Docker
- **CI:** GitHub Actions

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow. Before opening a pull request, run `make check`. Please keep each pull request focused and say how you tested it.


## Support

<p align="center">
  If <strong>codegraph</strong> saves you time, consider supporting ongoing development:
</p>
<p align="center">
  <a href="https://buymeacoffee.com/muhib.karim" target="_blank" rel="noopener noreferrer">
    <img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me a Coffee" height="48">
  </a>
</p>
## License

See [LICENSE](LICENSE).

## Citation

If you use codegraph or its evaluation set, please cite it (GitHub's "Cite this repository"
button reads [`CITATION.cff`](CITATION.cff)):

```bibtex
@software{karim_codegraph_2026,
  author  = {Karim, Muhib},
  title   = {codegraph: a cited code-structure index for Python, Java and TypeScript/JavaScript, with a labelled retrieval evaluation},
  year    = {2026},
  version = {1.2.0},
  url     = {https://github.com/muhib-karim/codegraph}
}
```

## Development

```sh
make install       # create .venv, upgrade pip/setuptools/wheel, editable install with dev and MCP extras
make check         # lint + typecheck + test: ruff, mypy --strict, pytest (coverage >= 85%)
make eval-drift    # run the evaluation and fail if the committed eval/reports no longer match
.venv/bin/python bench/run.py --local tests/fixtures/web --out /tmp/bench
.venv/bin/python scripts/build_site.py --out _site
```

`make lint`, `make typecheck`, `make test` and `make eval` run one step each.

CI calls the same `make install`, `make check` and `make eval-drift` targets.
It runs on Python 3.11 and 3.12: ruff lint and format, mypy strict over the
package and scripts, tests with at least 85% package coverage, the evaluation
(the committed report must match), gitleaks, CodeQL for Python,
JavaScript/TypeScript and workflows, a container build with a non-root smoke
test, and the benchmark. Dependabot watches pip, Actions and Docker updates.
Browser tests are optional and skip when no browser is installed.

### Container

```sh
docker build -t codegraph:1.2.0 .
docker run --rm -v "$PWD/tests/fixtures/mini:/repo" codegraph:1.2.0 index /repo
docker run --rm -v "$PWD/tests/fixtures/mini:/repo:ro" codegraph:1.2.0 callers make --repo /repo
```

The container runs as UID 10001. For indexing, the mounted repository must be
writable by that user, or pass `--user "$(id -u):$(id -g)"`. To run the MCP
server in a container, use `docker run -i` without a TTY.

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and
[CHANGELOG.md](CHANGELOG.md). License: [MIT](LICENSE).
