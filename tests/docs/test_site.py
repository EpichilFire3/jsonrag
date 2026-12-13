"""The project's site under site/: the page index.html, its program app.js and its data figures.json.

The files are read as text and no browser runs, so what app.js does in a page is not read. The visible text is the text
of index.html outside tags, comments, scripts and styles, and the string values of figures.json. The licences are read
from REUSE.toml through tests/docs/test_repository_licences.py's reading, from NOTICE and from the README's licence
table.
"""

import html
import json
import re

import pytest
from documentation_files import README
from test_readme import CC_BY, read_licence_table_rows
from test_repository_licences import NOTICE, ROOT, collapse, find_licences, read_annotations, read_collapsed

SITE = ROOT / "site"
SOURCES = ("index.html", "app.js", "figures.json")
HIDDEN = re.compile(r"<!--.*?-->|<(script|style)\b.*?</\1>|<[^>]+>", re.DOTALL | re.IGNORECASE)


def read_sources():
    """The three files as one text."""
    return "\n".join((SITE / name).read_text(encoding="utf-8") for name in SOURCES)


def read_strings(value):
    """Every string value under a JSON value, its keys left out."""
    if isinstance(value, str):
        return [value]
    children = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return [text for child in children for text in read_strings(child)]


def read_visible_text():
    page = HIDDEN.sub(" ", (SITE / "index.html").read_text(encoding="utf-8"))
    figures = json.loads((SITE / "figures.json").read_text(encoding="utf-8"))
    return "\n".join([html.unescape(page), *read_strings(figures)])


def test_site_has_no_draft_notice():
    assert re.findall(r"\bDraft\b", read_visible_text()) == []


@pytest.mark.parametrize(
    "marker",
    [
        pytest.param(r"\b202\d-\d\d-\d\d\b|\b\d{1,2} [A-Z][a-z]+ 202\d\b", id="date"),
        pytest.param(r"\bv?\d+\.\d+\.\d+\b", id="version"),
    ],
)
def test_site_states_the_date_and_version_of_its_figures(marker):
    assert re.search(marker, read_visible_text())


def test_site_names_a_standard_pipeline_tuned_the_same_way():
    pipeline = r"\bstandard\b.{0,60}\bpipeline"
    near = rf"{pipeline}.{{0,300}}\btuned\b|\btuned\b.{{0,300}}{pipeline}"
    assert re.search(near, collapse(read_sources()), re.IGNORECASE)


def test_site_text_has_no_corpus_code():
    assert re.findall(r"\bW-[A-Z]{2,}\b", read_visible_text()) == []


@pytest.mark.parametrize("share", [r"\b43\.7\b", r"\b58\.0\b"], ids=["default-limit", "raised-limit"])
def test_site_quotes_the_fhir_share_with_the_one_for_the_raised_limit(share):
    assert re.search(share, read_sources())


@pytest.mark.parametrize(
    ("name", "licence"),
    [
        pytest.param("index.html", "CC-BY-4.0", id="page"),
        pytest.param("figures.json", "CC-BY-4.0", id="data"),
        pytest.param("app.js", "MIT", id="program"),
        pytest.param("style.css", "MIT", id="style"),
        pytest.param("favicon.svg", "MIT", id="icon"),
    ],
)
def test_reuse_file_puts_each_site_file_under_its_licence(name, licence):
    assert (SITE / name).is_file()
    assert find_licences(f"site/{name}", read_annotations()) == [licence]


@pytest.mark.parametrize("licence", [CC_BY, r"\bMIT\b"], ids=["cc-by-4.0", "mit"])
def test_notice_gives_the_site_both_licences(licence):
    near = rf"\bsite\b.{{0,300}}{licence}|{licence}.{{0,300}}\bsite\b"
    assert re.search(near, read_collapsed(NOTICE), re.IGNORECASE)


@pytest.mark.parametrize("licence", [CC_BY, r"\bMIT\b"], ids=["cc-by-4.0", "mit"])
def test_readme_licence_table_names_the_site_under_each_licence(licence):
    rows = read_licence_table_rows(README.read_text(encoding="utf-8"))
    assert [row for row in rows if re.search(licence, row) and re.search(r"\bsite\b", row, re.IGNORECASE)] != []
