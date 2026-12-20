"""Monorepo TS/JS resolution: tsconfig `paths`/`baseUrl` and package `exports`."""

from pathlib import Path

import pytest

from codegraph import jsconfig
from codegraph.indexer import index
from codegraph.service import GraphService

FIXTURES = Path(__file__).parent / "fixtures"
MONOREPO = FIXTURES / "monorepo"


@pytest.fixture(scope="module")
def monorepo(tmp_path_factory):
    db = tmp_path_factory.mktemp("monorepo") / "graph.lbug"
    stats = index(str(MONOREPO), str(db))
    with GraphService(str(db)) as graph:
        yield graph, stats


def rows(graph, kind, target, **kw):
    return [
        (r["citation"], r["qualname"], r["confidence"])
        for r in graph.query(kind, target, limit=100, **kw)["results"]
    ]


def test_monorepo_fixture_indexes_cleanly(monorepo):
    _, stats = monorepo
    assert stats["parse_errors"] == []
    assert stats["files_with_syntax_errors"] == []
    assert stats["parsed_by_lang"] == {"typescript": 6, "javascript": 1}
    # Every bare specifier in the fixture resolves inside the repo.
    assert stats["imports_internal"] == 9
    assert stats["resolution"].get("imports_external", 0) == 0


def test_tsconfig_paths_resolve_from_root_and_workspace_packages(monorepo):
    graph, _ = monorepo
    # "@app/util" via root tsconfig `paths` from src/app, and again from a workspace package.
    assert rows(graph, "callers", "make") == [
        ("packages/shared/src/helpers.ts:4", "help", "exact"),
        ("src/app/main.ts:8", "main", "exact"),
    ]
    # "src/app/util" via root tsconfig `baseUrl` without a path pattern.
    main_callees = rows(graph, "callees", "main")
    assert main_callees.count(("src/app/main.ts:8", "make", "exact")) == 2


def test_package_exports_conditions_and_main_fallback(monorepo):
    graph, _ = monorepo
    # "@demo/shared" exports "." -> types (missing dist file) falls through to import.
    assert ("src/app/main.ts:8", "main", "exact") in rows(graph, "callers", "tag")
    # "@demo/shared/helpers" subpath export.
    assert rows(graph, "callers", "help") == [("src/app/main.ts:8", "main", "exact")]
    assert rows(graph, "callers", "query") == [("src/app/main.ts:8", "main", "exact")]
    # "@demo/cli" has no exports map: package.json "main" resolves the entry file.
    assert rows(graph, "callers", "run") == [("src/app/main.ts:8", "main", "exact")]


def test_workspace_tsconfig_extends_overrides_base_url_and_paths(monorepo):
    graph, _ = monorepo
    # packages/api/tsconfig.json extends the root config, overrides baseUrl "src"
    # and maps "@api/*" -> "api/*".
    assert rows(graph, "callers", "load") == [
        ("packages/api/src/api/service.ts:4", "serve", "exact")
    ]
    edges = graph.conn.execute(
        "MATCH (a:File)-[r:IMPORTS]->(b:File) RETURN a.path, b.path, r.line, r.name ORDER BY a.path"
    ).get_all()
    assert ["packages/api/src/api/service.ts", "packages/api/src/api/db.ts", 1, "load"] in edges
    assert [
        "src/app/main.ts",
        "packages/shared/src/index.ts",
        3,
        "tag",
    ] in edges
    assert [
        "packages/cli/lib/main.js",
        "packages/shared/src/index.ts",
        1,
        "default",
    ] in edges


def test_export_wildcards_arrays_and_conditions():
    pkg = jsconfig.PackageConfig(
        dir="packages/ui",
        name="@demo/ui",
        exports={
            "./*": {"import": ["./dist/*.mjs", "./src/*.ts"]},
            "./icons": "./src/icons.ts",
        },
    )
    cfg = jsconfig.MonorepoConfig(packages=[pkg])
    assert cfg.resolve("app.ts", "@demo/ui/button") == [
        "packages/ui/dist/button.mjs",
        "packages/ui/src/button.ts",
    ]
    assert cfg.resolve("app.ts", "@demo/ui/icons") == ["packages/ui/src/icons.ts"]
    assert cfg.resolve("app.ts", "@demo/ui") == []
    assert cfg.resolve("app.ts", "@other/pkg") == []


def test_paths_and_baseurl_escape_attempts_are_ignored(tmp_path):
    (tmp_path / "tsconfig.json").write_text(
        '{"compilerOptions": {"baseUrl": "..", "paths": {"@x/*": ["../secret/*", "/abs/*"]}}}'
    )
    (tmp_path / "package.json").write_text(
        '{"name": "@demo/root", "exports": {".": "../outside.js"}}'
    )
    cfg = jsconfig.load(str(tmp_path))
    assert all(
        not c.startswith("..") and not c.startswith("/") for c in cfg.resolve("a.ts", "@x/b")
    )
    assert all(
        not c.startswith("..") and not c.startswith("/") for c in cfg.resolve("a.ts", "@demo/root")
    )


def test_malformed_configs_are_ignored(tmp_path):
    (tmp_path / "tsconfig.json").write_text("{not json")
    (tmp_path / "package.json").write_text("[1, 2")
    (tmp_path / "src").mkdir()
    cfg = jsconfig.load(str(tmp_path))
    assert cfg.tsconfigs == [] and cfg.packages == []
    assert cfg.resolve("src/a.ts", "@app/x") == []


def test_child_tsconfig_inherits_parent_base_url(tmp_path):
    (tmp_path / "tsconfig.base.json").write_text(
        '{"compilerOptions": {"baseUrl": ".", "paths": {"@x/*": ["lib/*"]}}}'
    )
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "tsconfig.json").write_text('{"extends": "../tsconfig.base.json"}')
    cfg = jsconfig.load(str(tmp_path))
    # Inherited baseUrl stays anchored at the declaring (root) config's directory.
    assert cfg.resolve("pkg/a.ts", "@x/b") == ["lib/b", "@x/b"]


def test_index_works_without_any_config(tmp_path):
    repo = tmp_path / "plain"
    repo.mkdir()
    (repo / "a.ts").write_text('import { b } from "@scope/pkg";\nexport const a = b;\n')
    db = tmp_path / "g.lbug"
    stats = index(str(repo), str(db))
    assert stats["imports_internal"] == 0
    assert stats["resolution"].get("imports_external", 0) == 1
