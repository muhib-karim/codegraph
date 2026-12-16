---
version: alpha
name: CodeGraph Monograph
description: >-
  Dark precision engineering instrument monograph for codegraph — both the static
  GitHub Pages showcase (site/) and the local read-only graph explorer (codegraph/web/).
  Grounded in matte obsidian graphite surfaces, 1px structural hairlines, tabular
  monospace file:line citations, and a single functional teal signal. Zero radial
  glow blobs, zero gradient-clip headings, zero badge dumps.
colors:
  ground: "#0b0d10"
  surface: "#111419"
  raised: "#171b22"
  canvas: "#0d1014"
  hairline: "#232934"
  hairline-strong: "#323b4a"
  ink: "#eef2f6"
  ink-secondary: "#a3b0be"
  ink-muted: "#707e8e"
  primary: "#2dd4bf"
  on-primary: "#061513"
  primary-hover: "#5eead4"
  primary-deep: "#0f2e2b"
  lang-python: "#7aa2f7"
  lang-java: "#e09f67"
  lang-typescript: "#2dd4bf"
  lang-javascript: "#d8c26b"
  heuristic: "#dfb05c"
  heuristic-bg: "#2d2312"
  inherits: "#9d8ce0"
  inherits-bg: "#241e35"
typography:
  display-xl:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: 48px
    fontWeight: 600
    lineHeight: 1.06
    letterSpacing: -1.4px
  heading-lg:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: 28px
    fontWeight: 600
    lineHeight: 1.18
    letterSpacing: -0.6px
  heading-md:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: 18px
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: -0.2px
  body-lg:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.6
    letterSpacing: 0px
  body-md:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 1.55
    letterSpacing: 0px
  label-sm:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 1.4
    letterSpacing: 0.1px
  mono-code:
    fontFamily: "JetBrains Mono, ui-monospace, 'SF Mono', Menlo, Consolas, monospace"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 1.6
    letterSpacing: 0px
  mono-tabular:
    fontFamily: "JetBrains Mono, ui-monospace, 'SF Mono', Menlo, Consolas, monospace"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 1.45
    letterSpacing: 0px
    fontFeature: "tnum"
  mono-meta:
    fontFamily: "JetBrains Mono, ui-monospace, 'SF Mono', Menlo, Consolas, monospace"
    fontSize: 11px
    fontWeight: 500
    lineHeight: 1.35
    letterSpacing: 0.2px
rounded:
  none: 0px
  xs: 4px
  sm: 6px
  md: 8px
  lg: 10px
spacing:
  xs: 4px
  sm: 8px
  md: 12px
  lg: 16px
  xl: 24px
  xxl: 32px
  section: 64px
  gutter: 48px
motion:
  state-change:
    duration: 150ms
    delay: 0ms
    timingFunction: "cubic-bezier(0.16, 1, 0.3, 1)"
  edge-reveal:
    duration: 450ms
    delay: 0ms
    timingFunction: "cubic-bezier(0.16, 1, 0.3, 1)"
components:
  top-bar:
    backgroundColor: "{colors.ground}"
    textColor: "{colors.ink}"
    height: 56px
    padding: "0px {spacing.gutter}"
  terminal-well:
    backgroundColor: "{colors.canvas}"
    textColor: "{colors.ink}"
    typography: "{typography.mono-code}"
    rounded: "{rounded.sm}"
    padding: "{spacing.lg}"
  inspector-panel:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.body-md}"
    rounded: "{rounded.none}"
    padding: "{spacing.lg}"
  citation-button:
    backgroundColor: "{colors.canvas}"
    textColor: "{colors.primary}"
    typography: "{typography.mono-tabular}"
    rounded: "{rounded.xs}"
    padding: "{spacing.sm} {spacing.md}"
  confidence-tag:
    backgroundColor: "{colors.primary-deep}"
    textColor: "{colors.primary-hover}"
    typography: "{typography.mono-meta}"
    rounded: "{rounded.xs}"
    padding: "2px 6px"
  evidence-table:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.mono-tabular}"
    rounded: "{rounded.sm}"
    padding: "{spacing.md}"
  footer:
    backgroundColor: "{colors.ground}"
    textColor: "{colors.ink-muted}"
    typography: "{typography.label-sm}"
    padding: "{spacing.xxl} {spacing.gutter}"
---

# codegraph · Design & Architecture Specification

## Overview

`codegraph` presents static-analysis evidence like a laboratory instrument rather than a marketing SaaS product. Both the static GitHub Pages showcase (`site/`) and the embedded loopback explorer (`codegraph/web/`) share one disciplined **dark obsidian monograph** register: flat matte graphite surfaces (`{colors.ground}` and `{colors.surface}`), continuous `1px` structural hairlines (`{colors.hairline}`), high-legibility off-white ink (`{colors.ink}`), and monospace `file:line` citations highlighted with a single restrained teal signal (`{colors.primary}`).

Every visual choice prioritizes verification over ornamentation. There are no radial background glow blobs, no CSS backdrop glass washes, no gradient-clipped display headlines, no decorative emoji, and no third-party badge bars.

## Colors

### Ground & Surface Hierarchy
- **Ground (`{colors.ground}` — `#0b0d10`):** Primary viewport background for both the static site and the explorer shell.
- **Canvas (`{colors.canvas}` — `#0d1014`):** Recessed instrument wells — graph SVG viewport, command snippets, segmented track, and source preview preformatted block.
- **Surface (`{colors.surface}` — `#111419`):** Inspector sidebars, explorer cards, table header rows, and terminal caption strips.
- **Raised (`{colors.raised}` — `#171b22`):** Interactive hover rows, active list selections, and focus containers.
- **Hairline (`{colors.hairline}` — `#232934`) & Strong Hairline (`{colors.hairline-strong}` — `#323b4a`):** `1px` solid structural boundaries separating panes, table rows, and cards.

### Ink & Functional Accent
- **Ink (`{colors.ink}` — `#eef2f6`):** Headings, primary table labels, and active symbols.
- **Secondary Ink (`{colors.ink-secondary}` — `#a3b0be`):** Prose descriptions, edge metadata, and inactive navigation links.
- **Muted Ink (`{colors.ink-muted}` — `#707e8e`):** Provenance fine print, line numbers, and footer notes.
- **Primary Signal (`{colors.primary}` — `#2dd4bf` / `{colors.primary-hover}` — `#5eead4`):** Reserved exclusively for clickable `file:line` citations, active query tabs, and highlighted focal nodes/edges in the graph.

### Semantic Graph & Confidence Tokens
- **Languages (graph nodes only):** Python (`#7aa2f7`), Java (`#e09f67`), TypeScript (`#2dd4bf`), JavaScript (`#d8c26b`).
- **Confidence & Edge Semantics:** `exact` bindings use `{colors.primary-deep}` (`#0f2e2b`) with `{colors.primary-hover}` text; `heuristic` or `possible` bindings use `{colors.heuristic-bg}` (`#2d2312`) with `{colors.heuristic}` (`#dfb05c`) text and dashed strokes; `inherits` uses `{colors.inherits-bg}` (`#241e35`) with `{colors.inherits}` (`#9d8ce0`). Every edge status carries explicit text alongside color/line-style encoding.

## Typography

- **Interface & Display:** `Inter, ui-sans-serif, system-ui, sans-serif` at weights `400`, `500`, and `600` (never `700+` or `800+`). Large hero titles tighten tracking slightly (`-1.4px` at `48px`); body and micro labels keep neutral or positive letter spacing (`0px`–`0.2px`).
- **Technical & Tabular Data:** `JetBrains Mono, ui-monospace, Menlo, monospace` with `font-variant-numeric: tabular-nums` on every benchmark cell, CLI transcript, symbol ID, line number, and `file:line` citation.
- **Case Discipline:** Sentence case across headings, sidebar subheads (`Files`, `Analyze`), and table headers.

## Layout

- **Spacing Grid:** Strict `4px` base unit (`4 / 8 / 12 / 16 / 24 / 32 / 48 / 64px`).
- **Static Site (`site/`):** Centered max-width container (`1280px`) with asymmetric editorial rhythm — left-aligned hero statement paired beside the install well, full-width interactive graph stage (`1fr 360px`) with `1px` vertical divider, asymmetric `0.8fr / 1.2fr` quickstart + terminal capture, 2-column MCP config + 4-column tool index, and full-width tabular benchmark matrices.
- **Embedded Explorer (`codegraph/web/`):** Full-viewport three-pane workbench (`264px` repository tree / `1fr` symbol & neighborhood stage / `340px` query workbench) separated solely by `1px` structural hairlines. Below `1050px`, the query workbench stacks cleanly below the two-column explorer; below `650px`, all panes stack vertically with full touch targets.

## Elevation & Depth

Depth is expressed strictly through tonal step differences (`#0b0d10` -> `#0d1014` -> `#111419` -> `#171b22`) and `1px` structural hairlines. Drop shadows, radial background glows, and `backdrop-filter` blur layers are forbidden.

## Shapes

- **Border Radius:** Tight architectural geometry — `4px` (`{rounded.xs}`) for inputs, citations, badges, and buttons; `6px` (`{rounded.sm}`) for command wells, table containers, and cards; `8px` (`{rounded.md}`) for the main graph stage and source modal. Zero full-pill (`9999px`) chrome badges.

## Motion & Micro-interaction

- Transitions act only on `color`, `background-color`, `border-color`, `stroke`, and `opacity` using `150ms cubic-bezier(0.16, 1, 0.3, 1)`.
- No ambient pulse, bounce, scale-on-hover, or layout-reflow animations.
- `@media (prefers-reduced-motion: reduce)` disables all transitions, smooth scrolling, and SVG edge draw-in animations.

## Voice & Content Strategy

- Direct, verifiable engineering prose with zero marketing adjectives or exclamation points.
- Explicit epistemic boundaries: static analysis caveats (`heuristic` vs `exact`, `dead-code` candidates vs proof, snapshot staleness) are stated plainly wherever results appear.
- Citations always follow `<repo-relative-path>:<1-based-line>`.

## Components

- **`top-bar` (`56px`):** Solid `{colors.ground}` bar with `1px` bottom hairline, geometric mark + wordmark + version tag on the left, plain sentence-case navigation links on the right (static site) or read-only snapshot status badge (explorer).
- **`stage` & `graph-wrap`:** Flat `{colors.canvas}` SVG viewport framed by `1px solid {colors.hairline}` with bottom legend and keyboard-accessible neighbor list fallback.
- **`terminal-well`:** Flat `{colors.canvas}` preformatted CLI output block with `{colors.surface}` `1px`-ruled header strip and horizontal scroll containment.
- **`evidence-table`:** Full-width `tabular-nums` data table (`{colors.surface}` header row, `1px` horizontal hairlines, left-aligned repository/operation column, right-aligned numeric metrics).
- **`footer`:** Quiet `1px` top-ruled monograph footer containing static-analysis limits, documentation links, and clean author/support links (`https://muhibkarim.me/` and `https://buymeacoffee.com/muhib.karim`). The embedded offline explorer (`codegraph/web/`) strictly forbids any external URLs or network assets.

## Do's and Don'ts

### Do
- Keep all surfaces within the matte obsidian ramp (`#0b0d10`–`#171b22`) and separate regions with `1px` `#232934` hairlines.
- Use `tabular-nums` monospace for every citation, count, latency, and benchmark figure.
- Keep `codegraph/web/` 100% offline with zero `http://` or `https://` URLs and zero `innerHTML`.
- Maintain explicit `:focus-visible` `2px` outlines (`{colors.primary}`) on every interactive control and graph node.

### Don't
- Don't add radial gradients, dot-matrix background washes, linear fade bands, or drop-shadow glows.
- Don't exceed font-weight `600` on headings or labels.
- Don't inject shields.io badge bars or high-saturation yellow pill buttons into generated sites.
- Don't use `innerHTML` or bypass escaping in `demo.js` or `app.js`.

---

## Architecture & Output Contract (v0.1 – v1.1)

codegraph turns a source repo into a code graph stored in an embedded graph
database (LadybugDB), then answers four questions with exact graph lookups and
a `file:line` citation on every answer. There is no LLM anywhere in the answer
path. This section preserves the original architectural specification alongside
[docs/DESIGN-v1.md](docs/DESIGN-v1.md) and [docs/DESIGN-v0.2-explorer.md](docs/DESIGN-v0.2-explorer.md).

### 1. Pipeline

```
repo files -> [0 discover] -> [1 definitions] -> [2 references] -> [3 load] -> graph.lbug
                                                                     |
                                   callers / inherits / dead-code / blast (Cypher)
```

0. **Discover.** Walk the repo (skip `.git`, `node_modules`, `build`, `.codegraph`,
   venvs). Every file becomes a `File` node with a language tag. Parsed languages
   cover Python (`.py`), Java (`.java`), TypeScript (`.ts/.tsx/.mts/.cts`), and
   JavaScript (`.js/.jsx/.mjs/.cjs`); every other file is recorded with `parsed=false`
   so coverage gaps are visible, never hidden.
1. **Pass 1 - definitions.** Parse each file with Tree-sitter and record, per file:
   module/package, imports, classes (incl. nested, interfaces, enums, records,
   Java anonymous classes), functions, methods, constructors, each with name,
   qualified name, line span, arity (min/max; varargs = open max), visibility,
   static flag and decorators/annotations. Also recorded, but not yet resolved:
   base-class names, call sites (callee name, receiver shape, argument count,
   splat flag), non-call references to names, and simple type facts.
2. **Pass 2 - resolution.** With the whole repo's definitions indexed, resolve
   bases first (so inherited-method lookup works), then every call site and
   reference, by **name + arity + import/scope context**. Each resolved edge
   gets a confidence tag:
   - `exact` - the target is bound by language scoping: same scope/enclosing
     scope, same file, explicit import, `self`/`this`/`super`/`cls`, a receiver
     whose declared or constructed type is a repo class, or `Type.m()` static
     access.
   - `heuristic` - receiver type unknown and exactly one repo method of that
     name with compatible arity exists in the same language; or an
     exact-scope bind whose arity does not match; or several same-arity Java
     overloads (one edge to each). The `reason` field says which.
   - Calls into the standard library / third-party code are **not** edges; they
     are counted in stats as `external`.
   - A call with an unknown receiver and zero or 2+ name candidates is dropped
     and counted as `unresolved` / `ambiguous`. No guessing beyond this.
3. **Load.** Write nodes/edges to CSV and bulk `COPY` into LadybugDB at
   `<repo>/.codegraph/graph.lbug` (or `--db`). Re-indexing rebuilds from scratch.

### 2. Graph schema (LadybugDB DDL)

```
NODE File(path STRING PK, lang STRING, loc INT64, parsed BOOLEAN, package STRING)
NODE Symbol(id STRING PK, name STRING, qualname STRING, kind STRING, lang STRING,
            file STRING, line INT64, end_line INT64, arity_min INT64, arity_max INT64,
            visibility STRING, is_static BOOLEAN, annotations STRING,
            parent_id STRING, entry_reason STRING)
NODE Meta(key STRING PK, value STRING)
REL DEFINES   (File -> Symbol)
REL CONTAINS  (Symbol -> Symbol)                  parent class/function -> member
REL CALLS     (Symbol -> Symbol, file STRING, line INT64, col INT64, confidence STRING, reason STRING)
REL REFERENCES(Symbol -> Symbol, file STRING, line INT64, col INT64, confidence STRING, reason STRING)
REL INHERITS  (Symbol -> Symbol, file STRING, line INT64, kind STRING, confidence STRING)   child -> parent
REL IMPORTS   (File -> File, line INT64, name STRING, confidence STRING)
```

### 3. Query commands (v0.1+)

| command | answers | one citation per result = |
|---|---|---|
| `callers <symbol> [--depth N]` | who calls/references the symbol (N=1 default, transitive up to N) | the **call site** `file:line` |
| `callees <symbol>` | what the symbol directly calls | the **call site** `file:line` + target definition |
| `inherits <class> [--ancestors]` | subclasses/implementors, direct and transitive (or ancestors) | the **class declaration** `file:line` |
| `dead-code [--kind K] [--confidence C]` | symbols with no incoming CALLS/REFERENCES/INHERITS and no entry reason | the **definition** `file:line` |
| `blast <file-or-symbol> [--depth N]` | everything that can break if the target changes (alias `impact`) | the **use site** `file:line` inside the impacted symbol; `def` = its definition |

### 4. Output contract (for harnesses)

Text mode: one result per line, tab-separated, sorted by `(file, line, name)`.
JSON mode (`--json`): stable key order, same sort, with `answers` projecting distinct `{file, line, symbol}` entries. Exit codes: `0` = answered (including zero results), `2` = symbol/class/file not found, `1` = usage/DB error.

### 5. Known limits & references

- Dynamic dispatch, reflection, and TypeScript `tsconfig` path aliases are treated as external or unparsed boundaries (`possible` dead-code candidates, never proof).
- Full v0 predeclared design: `docs/DESIGN-v0-predeclared-2026-09-25T1445.md`.
- Local web explorer API freeze: `docs/DESIGN-v0.2-explorer.md`.
- v1.0.0 MCP & SHA-256 freshness addendum: `docs/DESIGN-v1.md`.
