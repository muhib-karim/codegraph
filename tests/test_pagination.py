"""Keyset pagination for callers, callees, references and impact (CLI, service and MCP)."""

import json
from pathlib import Path

import pytest

from codegraph import queries
from codegraph.cli import main
from codegraph.indexer import index
from codegraph.service import GraphService

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def web_db(tmp_path_factory):
    path = tmp_path_factory.mktemp("page") / "graph.lbug"
    index(str(FIXTURES / "web"), str(path))
    return str(path)


@pytest.fixture(scope="module")
def mini_db(tmp_path_factory):
    path = tmp_path_factory.mktemp("page-mini") / "graph.lbug"
    index(str(FIXTURES / "mini"), str(path))
    return str(path)


def walk_pages(graph, kind, target, limit, **kw):
    """Collect pages by passing next_cursor back until it is None."""
    pages = []
    cursor = ""
    for _ in range(50):
        if cursor:
            page = graph.query(kind, target, limit=limit, cursor=cursor, **kw)
        else:
            page = graph.query(kind, target, limit=limit, **kw)
        pages.append(page)
        cursor = page["next_cursor"]
        if cursor is None:
            return pages
    raise AssertionError("pagination did not terminate")


def test_callers_keyset_reassembles_full_result(web_db):
    with GraphService(web_db) as graph:
        full = graph.query("callers", "make", limit=100)["results"]
        assert len(full) == 2
        pages = walk_pages(graph, "callers", "make", 1)
        assert [len(p["results"]) for p in pages] == [1, 1]
        assert [p["total"] for p in pages] == [2, 2]
        assert [p["truncated"] for p in pages] == [True, False]
        assert pages[0]["next_cursor"] and pages[1]["next_cursor"] is None
        assert pages[0]["next_offset"] == 1 and pages[1]["next_offset"] is None
        rebuilt = [row for p in pages for row in p["results"]]
        assert rebuilt == full


def test_callees_keyset_reassembles_full_result(web_db):
    with GraphService(web_db) as graph:
        full = graph.query("callees", "make", limit=100)["results"]
        assert len(full) == 3
        pages = walk_pages(graph, "callees", "make", 2)
        assert [len(p["results"]) for p in pages] == [2, 1]
        assert pages[0]["next_cursor"] and pages[1]["next_cursor"] is None
        assert [row for p in pages for row in p["results"]] == full


def test_impact_keyset_covers_reference_rows(web_db):
    with GraphService(web_db) as graph:
        full = graph.query("impact", "SCALE", depth=3, limit=100)["results"]
        assert {r["edge"] for r in full} <= {"call", "ref", "inherits"}
        assert any(r["edge"] == "ref" for r in full)
        pages = walk_pages(graph, "impact", "SCALE", 1, depth=3)
        rebuilt = [row for p in pages for row in p["results"]]
        assert rebuilt == full
        assert all(p["total"] == len(full) for p in pages)


def test_cursor_is_stable_when_earlier_rows_change(web_db):
    """Keyset paging resumes after the cursor key even if rows were inserted before it."""
    with GraphService(web_db) as graph:
        full = graph.query("callers", "make", limit=100)["results"]
    first_cursor = queries.encode_cursor("callers", queries.row_key("callers", full[0]))
    inserted = {"file": "aaa.ts", "line": 1, "qualname": "extra", "depth": 1}
    shifted = [inserted, *full]
    page = queries.keyset_page("callers", shifted, 1, first_cursor)
    assert page["results"] == [full[1]]
    assert page["truncated"] is False


def test_cursor_validation(web_db):
    with GraphService(web_db) as graph:
        with pytest.raises(ValueError, match="invalid cursor"):
            graph.query("callers", "make", cursor="!!!not-base64!!!")
        cursor = graph.query("callers", "make", limit=1)["next_cursor"]
        with pytest.raises(ValueError, match="cursor does not match this query"):
            graph.query("callees", "make", cursor=cursor)
        with pytest.raises(ValueError, match="does not support cursor pagination"):
            graph.query("search", "make", cursor=cursor)
    with pytest.raises(ValueError, match="limit must be"):
        queries.keyset_page("callers", [], 0)
    with pytest.raises(ValueError, match="does not support cursor pagination"):
        queries.keyset_page("search", [], 10)


def run(capsys, *argv):
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_cli_keyset_pagination_json_and_text(web_db, capsys):
    code, out, err = run(capsys, "callers", "make", "--db", web_db, "--limit", "1", "--json")
    assert code == 0 and err == ""
    first = json.loads(out)
    assert len(first["results"]) == 1 and first["total"] == 2 and first["truncated"] is True
    assert first["next_cursor"]
    code, out, err = run(
        capsys, "callers", "make", "--db", web_db, "--limit", "1", "--cursor", first["next_cursor"]
    )
    assert code == 0
    lines = out.splitlines()
    assert len(lines) == 1 and lines[0].startswith("src/view.tsx:4\t")
    assert err.startswith("# next cursor:") is False  # last page has no next cursor
    code, out, err = run(capsys, "callers", "make", "--db", web_db, "--limit", "1")
    assert code == 0 and len(out.splitlines()) == 1
    assert "# next cursor: " in err
    code, out, err = run(capsys, "callers", "make", "--db", web_db, "--cursor", "bogus")
    assert code == 1 and out == "" and "error: " in err


def test_cli_callees_and_impact_accept_limit_and_cursor(web_db, capsys):
    code, out, _ = run(capsys, "callees", "make", "--db", web_db, "--limit", "2", "--json")
    assert code == 0
    first = json.loads(out)
    assert len(first["results"]) == 2 and first["next_cursor"]
    code, out, _ = run(
        capsys, "callees", "make", "--db", web_db, "--limit", "2", "--cursor", first["next_cursor"]
    )
    assert code == 0 and len(out.splitlines()) == 1
    code, out, _ = run(capsys, "impact", "scale", "--db", web_db, "--limit", "1", "--json")
    assert code == 0
    page = json.loads(out)
    assert len(page["results"]) == 1 and page["next_cursor"] and page["total"] > 1
