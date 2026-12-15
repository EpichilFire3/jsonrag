"""How the MCP server starts: a load or a build by the content of its second argument, its flags, its usage text, and
the starts it refuses. Its `--ranking` flag takes "hybrid", "dense" or "lexical", and a start under the lexical ranking
loads no embedding model and embeds nothing. A saved build made with the lexical ranking is served under it alone: any
other ranking is refused before a model is loaded.

The tests check what a line or an error says and not its wording, so a case looks for a few key words alone. The
document is PETS of tests/retriever/saved_build_fixtures.py: its default list is over 400 tokens.
"""

import re
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest
from mcp_fixtures import (
    DESK_CLASS,
    MODULE,
    RETRIEVER_TESTS,
    SECONDS,
    build_environment,
    call,
    count,
    describe_server,
    list_tools,
    metaschema_homes,
    read_answer,
    run_server,
    saved_builds,
    talk,
    write_desk_module,
)

from jsonrag import OpenAPI30Retriever
from jsonrag.integrations.mcp import build_server, resolve_class, start_retriever
from jsonrag.loader import LoadError
from jsonrag.saved_build import SavedBuildRefused
from jsonrag.validation import DocumentRefused

QUERY = saved_builds.QUERY
MEASURED_AND_RETRIEVE = ["expand_ref", "find_operations", "get_operation", "retrieve", "search_text"]
# Without the schema flag a server offers the preset's seven: the measured four, and search, aggregate and list_values.
PRESET_AND_RETRIEVE = sorted([*MEASURED_AND_RETRIEVE, "aggregate", "list_values", "search"])
WITH_THE_SCHEMA_SET = sorted(
    [*MEASURED_AND_RETRIEVE, "aggregate", "expand", "get", "list_values", "search", "search_options"]
)
BUILD_BEGINS = "-- the constructor is called --"

# A child process has no fake default embedder, so the `--ranking` cases give it a caller's class, RefusingRetriever,
# whose module replaces the default embedder's loader with one that raises with REFUSED. The class gives no embedder of
# its own (one given with the lexical ranking is refused), so the default embedder is the only one a build can embed
# with, and a run whose stderr announces the build and holds no REFUSED loaded no model and embedded nothing.
REFUSED = "REFUSED-BY-THE-RANKING-TEST"
REFUSING_CLASS = "refusing_retrievers:RefusingRetriever"
REFUSING_MODULE = f'''"""A caller's class with no default embedder to load."""

from pathlib import Path

from jsonrag import OpenAPI30Retriever
from jsonrag import retriever as product_retriever


class EmbeddingRefused(Exception):
    """What the default loader raises."""


def refuse_to_load(*arguments, **options):
    raise EmbeddingRefused("{REFUSED}: the default embedder was loaded")


product_retriever.load_default_embedder = refuse_to_load

OWN = {{"cache_directory": Path(__file__).parent / "vectors"}}


class RefusingRetriever(OpenAPI30Retriever):
    def __init__(self, document, **options):
        super().__init__(document, **{{**options, **OWN}})
'''

# Prints the text of the error that importing the class raises.
PRINT_IMPORT_ERROR = """
import importlib, sys
try:
    getattr(importlib.import_module(sys.argv[1]), sys.argv[2])
except ValueError as error:
    print(error)
"""


class MarkedRetriever(OpenAPI30Retriever):
    """Writes a line of its own to stderr when its build begins."""

    def __init__(self, *arguments, **options):
        print(BUILD_BEGINS, file=sys.stderr)
        super().__init__(*arguments, **options)


def write_text(path, text):
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def sources(tmp_path_factory):
    """PETS as a document and as a saved build, under the default embedder, and its card; and PETS saved from a build
    made with ranking="lexical", with the text that build's retrieve gives for QUERY."""
    directory = tmp_path_factory.mktemp("sources")
    built = OpenAPI30Retriever(saved_builds.PETS_TEXT)
    built.save(directory / "pets.saved")
    document = write_text(directory / "pets.json", saved_builds.PETS_TEXT)
    lexical = OpenAPI30Retriever(saved_builds.PETS_TEXT, ranking="lexical")
    lexical.save(directory / "pets-lexical.saved")
    return SimpleNamespace(
        saved=directory / "pets.saved",
        document=document,
        card=built.card,
        lexical=directory / "pets-lexical.saved",
        lexical_text=lexical.retrieve(QUERY).text,
    )


@pytest.fixture(scope="module")
def desk(tmp_path_factory):
    """A directory a caller runs the server in: the module of DeskRetriever, PETS and its saved build."""
    directory = tmp_path_factory.mktemp("desk")
    module = write_desk_module(directory)
    built = OpenAPI30Retriever(
        saved_builds.PETS_TEXT, embedder=saved_builds.NamedEmbedder(), cache_directory=directory / "vectors"
    )
    built.save(directory / "pets.saved")
    write_text(directory / "pets.json", saved_builds.PETS_TEXT)
    return SimpleNamespace(directory=directory, module=module, text=built.retrieve(QUERY).text)


@pytest.fixture(scope="module")
def served(desk):
    """What a client gets from the server it starts over stdio, without flags and with both."""

    async def ask(client):
        tools = await client.list_tools()
        answer = await client.call_tool("retrieve", {"query": QUERY})
        return SimpleNamespace(names=sorted(tool.name for tool in tools.tools), answer=read_answer(answer))

    def start(*flags):
        return talk(describe_server(DESK_CLASS, "pets.saved", *flags, cwd=desk.directory), ask)

    return {"plain": start(), "flags": start("--schema-tools", "--budget", "400")}


def test_saved_build_served_under_a_bare_name_lists_retrieve_beside_the_measured_specs(sources):
    retriever = start_retriever(resolve_class("OpenAPI30Retriever"), str(sources.saved), None)
    listed = {tool.name: tool.input_schema for tool in list_tools(build_server(retriever))}
    assert sorted(listed) == PRESET_AND_RETRIEVE
    given = {spec.name: spec.parameters for spec in retriever.tool_specs().measured}
    assert {name: listed[name] for name in given} == given


def test_document_is_built_after_one_line_on_stderr(sources, capsys):
    start_retriever(MarkedRetriever, str(sources.document), None)
    before, begins, _ = capsys.readouterr().err.partition(BUILD_BEGINS)
    (line,) = before.splitlines()
    missing = [words for words in ("building", "saved build", "seconds") if words not in line.lower()]
    assert (begins, missing) == (BUILD_BEGINS, []), line


@pytest.mark.parametrize("name", ["pets.json", "pets.zip", "pets"])
def test_saved_build_is_loaded_whatever_its_extension(sources, tmp_path, capsys, name):
    path = shutil.copyfile(sources.saved, tmp_path / name)
    retriever = start_retriever(OpenAPI30Retriever, str(path), None)
    assert "List every owner" in retriever.retrieve(QUERY).text
    assert "building" not in capsys.readouterr().err.lower()


def test_document_with_a_zip_extension_is_built(tmp_path, capsys):
    path = write_text(tmp_path / "pets.zip", saved_builds.PETS_TEXT)
    retriever = start_retriever(OpenAPI30Retriever, str(path), None)
    assert "List every owner" in retriever.retrieve(QUERY).text
    assert "building" in capsys.readouterr().err.lower()


def test_zip_without_a_manifest_is_taken_as_a_document(sources, tmp_path, capsys):
    path = saved_builds.rewrite(sources.saved, tmp_path / "pets.zip", {saved_builds.MANIFEST: None}, rehash=False)
    with pytest.raises((LoadError, DocumentRefused)):
        start_retriever(OpenAPI30Retriever, str(path), None)
    assert "building" in capsys.readouterr().err.lower()


@pytest.mark.parametrize(
    ("source", "budget", "is_within"),
    [
        pytest.param("saved", 400, True, id="load"),
        pytest.param("document", 400, True, id="build"),
        pytest.param("saved", None, False, id="no-budget"),
    ],
)
def test_budget_caps_the_context_of_a_load_or_a_build(sources, source, budget, is_within):
    retriever = start_retriever(OpenAPI30Retriever, str(getattr(sources, source)), budget)
    text, is_error = read_answer(call(build_server(retriever), "retrieve", {"query": QUERY}))
    assert (count(text) <= 400, is_error) == (is_within, False), text


@pytest.mark.parametrize("source", ["saved", "document"])
def test_lexical_start_of_a_load_or_a_build_loads_no_embedding_model(sources, default_loads, source):
    retriever = start_retriever(OpenAPI30Retriever, str(getattr(sources, source)), None, ranking="lexical")
    retriever.retrieve(QUERY)
    assert default_loads == []


def test_start_on_a_lexical_saved_build_with_ranking_dense_is_refused_before_any_model_loads(sources, default_loads):
    with pytest.raises(SavedBuildRefused):
        start_retriever(OpenAPI30Retriever, str(sources.lexical), None, ranking="dense")
    assert default_loads == []


def test_start_on_a_lexical_saved_build_with_ranking_lexical_serves_it_without_a_model(sources, default_loads):
    retriever = start_retriever(OpenAPI30Retriever, str(sources.lexical), None, ranking="lexical")
    text, is_error = read_answer(call(build_server(retriever), "retrieve", {"query": QUERY}))
    assert (text, is_error, default_loads) == (sources.lexical_text, False, [])


@pytest.mark.parametrize("source", ["saved", "document"])
def test_budget_of_zero_is_refused_rather_than_read_as_omitted(sources, source):
    # The refusal of a budget below the card names the card's tokens.
    with pytest.raises(ValueError, match=rf"\b{count(sources.card)}\b"):
        start_retriever(OpenAPI30Retriever, str(getattr(sources, source)), 0)


def change_format(saved, directory):
    return saved_builds.change_manifest(saved, directory / "pets", format_version=1)


def cut_manifest(saved, directory):
    return saved_builds.rewrite(saved, directory / "pets", {saved_builds.MANIFEST: b"{"}, rehash=False)


def overwrite_directory(saved, directory, position, content):
    """A copy whose central directory has the content at the position. The end-of-archive record, the file's last 22
    bytes, is left as it is; its last 6 bytes are where the directory starts, in 4, and the length of a comment."""
    whole = bytearray(saved.read_bytes())
    start = int.from_bytes(whole[-6:-2], "little")
    assert whole[start : start + 4] == b"PK\x01\x02"
    whole[start + position : start + position + len(content)] = content
    path = directory / "pets"
    path.write_bytes(whole)
    return path


def spoil_the_first_entrys_signature(saved, directory):
    return overwrite_directory(saved, directory, 0, bytes(4))


def spoil_the_first_entrys_version(saved, directory):
    # Bytes 6 and 7 of an entry are the version of the zip format needed to read it; 25.5 does not exist.
    return overwrite_directory(saved, directory, 6, b"\xff")


def leave_out_the_info(saved, directory):
    return write_text(directory / "pets.json", '{"openapi": "3.0.3", "paths": {}}')


def name_no_file(saved, directory):
    return directory / "absent.yaml"


@pytest.mark.parametrize(
    ("make", "start", "error"),
    [
        pytest.param(change_format, OpenAPI30Retriever.load, SavedBuildRefused, id="stale-saved-build"),
        pytest.param(cut_manifest, OpenAPI30Retriever.load, SavedBuildRefused, id="unreadable-manifest"),
        pytest.param(
            spoil_the_first_entrys_signature, OpenAPI30Retriever.load, SavedBuildRefused, id="damaged-zip-directory"
        ),
        pytest.param(
            spoil_the_first_entrys_version, OpenAPI30Retriever.load, SavedBuildRefused, id="zip-entry-of-no-version"
        ),
        pytest.param(leave_out_the_info, OpenAPI30Retriever, DocumentRefused, id="invalid-document"),
        pytest.param(name_no_file, OpenAPI30Retriever, FileNotFoundError, id="no-such-file"),
    ],
)
def test_refused_start_raises_the_refusal_itself(sources, tmp_path, make, start, error):
    path = make(sources.saved, tmp_path)
    with pytest.raises(error) as own:
        start(path)
    with pytest.raises(error) as refusal:
        start_retriever(OpenAPI30Retriever, str(path), None)
    assert (type(refusal.value), str(refusal.value)) == (type(own.value), str(own.value))


@pytest.mark.parametrize(
    ("run", "names"),
    [
        pytest.param("plain", PRESET_AND_RETRIEVE, id="without-flags"),
        pytest.param("flags", WITH_THE_SCHEMA_SET, id="schema-tools"),
    ],
)
def test_server_run_as_a_module_lists_its_tools(served, run, names):
    assert served[run].names == names


def test_server_run_as_a_module_answers_retrieve_with_the_context(served, desk):
    assert served["plain"].answer == (desk.text, False)


def test_budget_flag_caps_the_context(served):
    text, is_error = served["flags"].answer
    assert (count(text) <= 400, is_error) == (True, False), text


def test_server_run_on_a_document_announces_the_build_on_stderr_alone(desk):
    completed = run_server(DESK_CLASS, "pets.json", cwd=desk.directory)
    assert ("building" in completed.stderr.lower(), completed.stdout) == (True, ""), completed.stderr


@pytest.fixture(scope="module")
def refusing(tmp_path_factory):
    """A directory a caller runs the server in: the module of RefusingRetriever and PETS."""
    directory = tmp_path_factory.mktemp("refusing")
    write_text(directory / "refusing_retrievers.py", REFUSING_MODULE)
    write_text(directory / "pets.json", saved_builds.PETS_TEXT)
    return directory


@pytest.mark.parametrize(
    ("flags", "is_embedded"),
    [
        pytest.param(("--ranking", "lexical"), False, id="lexical-embeds-nothing"),
        pytest.param(("--ranking", "dense"), True, id="dense-embeds"),
        pytest.param(("--ranking", "hybrid"), True, id="hybrid-embeds"),
        pytest.param((), True, id="default-embeds"),
    ],
)
def test_server_embeds_view_texts_unless_started_with_ranking_lexical(refusing, flags, is_embedded):
    completed = run_server(REFUSING_CLASS, "pets.json", *flags, cwd=refusing)
    assert ("building" in completed.stderr.lower(), REFUSED in completed.stderr) == (True, is_embedded), (
        completed.stderr
    )


@pytest.mark.parametrize(
    "value", [pytest.param("sparse", id="unknown-value"), pytest.param("LEXICAL", id="wrong-case")]
)
def test_server_refuses_a_ranking_outside_the_three(refusing, value):
    completed = run_server(REFUSING_CLASS, "pets.json", "--ranking", value, cwd=refusing)
    assert (completed.returncode != 0, completed.stdout) == (True, ""), completed.stderr


def test_server_does_not_start_with_a_name_that_does_not_resolve(desk):
    completed = run_server("ReefRetriever", "pets.json", cwd=desk.directory)
    assert (completed.returncode != 0, "ReefRetriever" in completed.stderr, completed.stdout) == (True, True, ""), (
        completed.stderr
    )


@pytest.fixture(scope="module")
def import_lines(tmp_path_factory):
    """How many lines a child writes to stderr when it only imports the server's module: a dependency may write one as
    it loads (onnxruntime warns of a graphics device that is not on PCI, as on a GitHub runner)."""
    completed = subprocess.run(
        [sys.executable, "-c", f"import {MODULE}"],
        capture_output=True,
        text=True,
        check=True,
        cwd=tmp_path_factory.mktemp("import"),
        env=build_environment(),
        timeout=SECONDS,
    )
    return len(completed.stderr.splitlines())


@pytest.mark.parametrize(
    ("name", "places"),
    [
        pytest.param(
            "ReefRetriever",
            ["jsonrag|OpenAPI30Retriever", "bundled|known_retrievers|CycloneDX15Retriever"],
            id="bare-name",
        ),
        pytest.param("no_such_reef_module:ReefRetriever", ["no_such_reef_module"], id="module-and-class"),
    ],
)
def test_name_that_does_not_resolve_ends_the_run_with_one_line_that_says_where_it_was_looked_for(
    desk, name, places, import_lines
):
    completed = run_server(name, "pets.json", cwd=desk.directory)
    lines = completed.stderr.splitlines()
    missing = [place for place in ["ReefRetriever", *places] if re.search(place, lines[-1], re.IGNORECASE) is None]
    assert (completed.returncode != 0, len(lines) - import_lines, missing) == (True, 1, []), completed.stderr


def test_server_does_not_start_on_a_refused_saved_build(desk, tmp_path, monkeypatch, import_file):
    path = change_format(desk.directory / "pets.saved", tmp_path)
    monkeypatch.syspath_prepend(str(RETRIEVER_TESTS))
    with pytest.raises(SavedBuildRefused) as own:
        import_file(desk.module).DeskRetriever.load(path)
    completed = run_server(DESK_CLASS, path, cwd=desk.directory)
    assert (completed.returncode != 0, str(own.value) in completed.stderr, completed.stdout) == (True, True, ""), (
        completed.stderr
    )


def test_usage_text_says_to_save_first_for_a_large_document(tmp_path):
    completed = run_server("--help", cwd=tmp_path)
    # The lines are wrapped where the terminal's width says.
    usage = " ".join(completed.stdout.lower().split())
    missing = [words for words in (r"\bsave\b", "large document") if re.search(words, usage) is None]
    assert (completed.returncode, missing) == (0, []), completed.stdout + completed.stderr


def take_every_metaschema_away(home):
    home.mkdir()


def change_the_openapi_3_1_metaschema(home):
    path = metaschema_homes.make_home(home) / "oas-3.1-schema-base.json"
    path.write_bytes(path.read_bytes() + b" ")


@pytest.mark.parametrize(
    ("module", "name", "spoil"),
    [
        pytest.param(
            "jsonrag.known_retrievers", "CycloneDX15Retriever", take_every_metaschema_away, id="bundled-missing"
        ),
        pytest.param(
            "jsonrag.openapi_retrievers",
            "OpenAPI31Retriever",
            change_the_openapi_3_1_metaschema,
            id="exported-changed",
        ),
    ],
)
def test_shipped_class_without_its_metaschema_ends_the_start_with_its_own_error(tmp_path, module, name, spoil):
    home = tmp_path / "home"
    spoil(home)
    document = write_text(tmp_path / "document.json", "{}")
    own = metaschema_homes.run_python(home, "-c", PRINT_IMPORT_ERROR, module, name).stdout.strip()
    completed = run_server(name, document, cwd=tmp_path, home=home)
    assert metaschema_homes.COMMAND_MODULE in own
    assert (completed.returncode != 0, own in completed.stderr, completed.stdout) == (True, True, ""), completed.stderr
