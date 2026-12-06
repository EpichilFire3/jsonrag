"""The command that downloads the metaschemas of the shipped classes once: it fetches only what is missing or changed,
keeps only a file with the pinned sha256, and reports each failure and goes on.

The internet is a stand-in at `urllib.request.urlopen` (metaschema_homes.py) and every test fills a directory of its own.
The published bytes of a file the product does not edit are read from this machine's directory, which the command filled;
every other body is invented. The command itself runs in a child process whose user has a home directory of its own.
"""

import hashlib
import io
import json
import re
import shutil
import urllib.error
import urllib.request
from email.message import Message
from pathlib import Path
from types import SimpleNamespace

import pytest
from metaschema_homes import (
    BAD_STATUS_LINE,
    COMMAND_MODULE,
    CUT_OFF_CAUSE,
    OAS_3_1_BASE,
    StandInInternet,
    bad_status_answer,
    cut_off_answer,
    find_entry,
    list_unedited,
    make_home,
    read_published,
    run_python,
    write_published_schema_base,
)

from jsonrag.download_metaschemas import download
from jsonrag.metaschema_files import FILES, metaschema_directory

SWAGGER = find_entry("http://swagger.io/v2/schema.json")
SCHEMA_BASE = find_entry(OAS_3_1_BASE)

WRONG_BODY = b"{}"
WRONG_BODY_SHA256 = "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a"

RUN_COMMAND = f"""
import json, runpy, sys, urllib.request
from pathlib import Path
helpers, bodies = sys.argv[1:]
sys.path.insert(0, helpers)
from metaschema_homes import StandInInternet, bad_status_answer, cut_off_answer
scripted = {{"cut-off": cut_off_answer, "bad-status": bad_status_answer}}
def answer(body):
    return scripted[body]() if body in scripted else Path(body).read_bytes()
internet = StandInInternet({{address: answer(body) for address, body in json.loads(bodies).items()}})
urllib.request.urlopen = internet
sys.argv = ["{COMMAND_MODULE}"]
try:
    runpy.run_module("{COMMAND_MODULE}", run_name="__main__")
finally:
    Path("requested.json").write_text(json.dumps(internet.requested), encoding="utf-8")
"""


@pytest.fixture
def connect(monkeypatch, no_hosted_endpoint):
    """Put a stand-in internet that gives these answers in urlopen's place."""

    def install(answers):
        internet = StandInInternet(answers)
        monkeypatch.setattr(urllib.request, "urlopen", internet)
        return internet

    return install


@pytest.fixture
def directory(tmp_path):
    """A copy of the filled directory, for a test to change."""
    return Path(shutil.copytree(metaschema_directory(), tmp_path / "metaschemas"))


@pytest.fixture
def run_command(tmp_path):
    """Run the command for a user whose directory lacks the files named, the internet serving the bodies given by address.
    A body that is a name ("cut-off", "bad-status") is the failure of that name, not a file."""

    def run(missing, bodies):
        home = tmp_path / "home"
        filled = make_home(home, *missing)
        served = {}
        for number, (address, body) in enumerate(bodies.items()):
            if isinstance(body, str):
                served[address] = body
                continue
            path = tmp_path / f"body-{number}"
            path.write_bytes(body)
            served[address] = str(path)
        completed = run_python(home, "-c", RUN_COMMAND, Path(__file__).parent, json.dumps(served), cwd=tmp_path)
        requested = json.loads((tmp_path / "requested.json").read_text(encoding="utf-8"))
        return SimpleNamespace(
            code=completed.returncode,
            output=completed.stdout + completed.stderr,
            requested=requested,
            directory=filled,
        )

    return run


def read_directory(directory):
    """Every file in the directory with its bytes, whatever its name."""
    return {str(path.relative_to(directory)): path.read_bytes() for path in directory.rglob("*") if path.is_file()}


def find_failure(outcomes, entry):
    (outcome,) = [outcome for outcome in outcomes if outcome.file.name == entry.name]
    return outcome.failure


def test_every_address_is_https_and_a_github_one_names_a_commit():
    # A file on GitHub is fetched from a fixed commit, because a branch's address serves another file after a push.
    loose = [
        entry.url
        for entry in FILES
        if not re.match(r"https://(?!\S*github)|https://\S*github\S*/[0-9a-f]{40}/", entry.url)
    ]
    assert loose == []


def test_metaschema_directory_is_beside_the_embedding_cache_of_the_user():
    assert metaschema_directory().parent == Path.home() / ".cache" / "jsonrag"


@pytest.mark.parametrize(
    "spoil",
    [
        pytest.param(Path.unlink, id="missing"),
        pytest.param(lambda path: path.write_bytes(b""), id="empty"),
        pytest.param(lambda path: path.write_bytes(path.read_bytes() + b"\n"), id="changed-by-one-byte"),
    ],
)
def test_file_that_is_not_the_pinned_one_is_downloaded_and_no_other_is(connect, directory, spoil):
    complete = read_directory(directory)
    spoil(directory / SWAGGER.name)
    internet = connect({SWAGGER.url: read_published(SWAGGER)})
    download(directory)
    assert (internet.requested, read_directory(directory)) == ([SWAGGER.url], complete)


def test_schema_base_is_made_from_its_published_file(connect, directory):
    (directory / SCHEMA_BASE.name).unlink()
    connect({SCHEMA_BASE.url: write_published_schema_base()})
    download(directory)
    made = hashlib.sha256((directory / SCHEMA_BASE.name).read_bytes()).hexdigest()
    assert made == "53bf34c66c876b558718188731757ea3e59f1cf31f7f36e61640f9e5965567b8"


def test_command_fills_an_empty_directory_and_lists_every_file_with_its_address(run_command):
    # The published Kubernetes file is too large to keep a copy of, so its address alone does not answer.
    bodies = {entry.url: read_published(entry) for entry in list_unedited()}
    bodies[SCHEMA_BASE.url] = write_published_schema_base()
    ran = run_command([entry.name for entry in FILES], bodies)
    complete = read_directory(metaschema_directory())
    expected = {entry.name: complete[entry.name] for entry in FILES if entry.name != "kubernetes-crd-v1.json"}
    unlisted = [entry.url for entry in FILES if entry.name not in ran.output or entry.url not in ran.output]
    assert (read_directory(ran.directory) == expected, unlisted) == (True, []), ran.output


def test_home_lacking_every_file_has_an_empty_directory_though_the_shared_one_holds_another_checkouts_file(
    tmp_path, monkeypatch
):
    # The directory is shared by every checkout, so it can hold a file that the command of another checkout fetched.
    shared = make_home(tmp_path / "shared")
    (shared / "fetched-by-another-checkout.json").write_bytes(b"{}")
    monkeypatch.setenv("HOME", str(tmp_path / "shared"))
    assert read_directory(make_home(tmp_path / "home", *[entry.name for entry in FILES])) == {}


def test_download_makes_the_directory_when_there_is_none(connect, tmp_path):
    connect({SWAGGER.url: read_published(SWAGGER)})
    absent = tmp_path / "cache" / "metaschemas"
    download(absent)
    assert read_directory(absent) == {SWAGGER.name: read_published(SWAGGER)}


def test_full_directory_is_left_alone_without_a_network_request(connect, directory):
    internet = connect({})
    outcomes = download(directory)
    assert (internet.requested, [outcome.failure for outcome in outcomes]) == ([], [None] * len(FILES))


@pytest.mark.parametrize(
    ("answer", "cause"),
    [
        pytest.param(urllib.error.URLError("connection refused"), "connection refused", id="refused-connection"),
        pytest.param(TimeoutError("timed out"), "timed out", id="timeout"),
        pytest.param(
            urllib.error.HTTPError(SWAGGER.url, 404, "Not Found", Message(), io.BytesIO(b"gone")), "404", id="404"
        ),
        pytest.param(WRONG_BODY, WRONG_BODY_SHA256, id="another-file"),
        pytest.param(b"", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", id="empty-file"),
        pytest.param(cut_off_answer(), CUT_OFF_CAUSE, id="body-cut-off-before-its-length"),
        pytest.param(bad_status_answer(), BAD_STATUS_LINE, id="malformed-status-line"),
    ],
)
def test_failed_download_writes_nothing_and_says_the_cause(connect, directory, answer, cause):
    (directory / SWAGGER.name).unlink()
    before = read_directory(directory)
    connect({SWAGGER.url: answer})
    failure = find_failure(download(directory), SWAGGER)
    assert (cause in failure, read_directory(directory)) == (True, before), failure


def test_failed_download_leaves_a_changed_file_as_it_was(connect, directory):
    (directory / SWAGGER.name).write_bytes(b"edited by hand")
    connect({SWAGGER.url: WRONG_BODY})
    download(directory)
    assert (directory / SWAGGER.name).read_bytes() == b"edited by hand"


def test_wrong_file_is_named_with_the_expected_hash(connect, directory):
    (directory / SWAGGER.name).unlink()
    connect({SWAGGER.url: WRONG_BODY})
    failure = find_failure(download(directory), SWAGGER)
    assert SWAGGER.source_sha256 in failure


def test_download_goes_on_with_the_others_after_a_failure(connect, directory):
    first, *others = list_unedited()
    complete = read_directory(directory)
    for entry in (first, *others):
        (directory / entry.name).unlink()
    connect({entry.url: read_published(entry) for entry in others})
    download(directory)
    assert read_directory(directory) == {name: body for name, body in complete.items() if name != first.name}


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param(cut_off_answer(), id="body-cut-off-before-its-length"),
        pytest.param(bad_status_answer(), id="malformed-status-line"),
    ],
)
def test_download_goes_on_with_the_others_after_a_cut_off_body_or_a_bad_status_line(connect, directory, answer):
    first, *others = list_unedited()
    complete = read_directory(directory)
    for entry in (first, *others):
        (directory / entry.name).unlink()
    connect({first.url: answer, **{entry.url: read_published(entry) for entry in others}})
    download(directory)
    assert read_directory(directory) == {name: body for name, body in complete.items() if name != first.name}


@pytest.mark.parametrize(
    ("failure", "cause"),
    [
        pytest.param("cut-off", CUT_OFF_CAUSE, id="body-cut-off-before-its-length"),
        pytest.param("bad-status", BAD_STATUS_LINE, id="malformed-status-line"),
    ],
)
def test_command_exits_with_an_error_naming_the_file_address_and_cause_and_goes_on(run_command, failure, cause):
    other = next(entry for entry in list_unedited() if entry.name != SWAGGER.name)
    ran = run_command([SWAGGER.name, other.name], {SWAGGER.url: failure, other.url: read_published(other)})
    named = (SWAGGER.name, SWAGGER.url, cause)
    assert (ran.code != 0, [part for part in named if part not in ran.output]) == (True, []), ran.output
    assert (
        (ran.directory / SWAGGER.name).exists(),
        (ran.directory / other.name).read_bytes() == read_published(other),
    ) == (False, True), ran.output


def test_command_on_a_full_directory_succeeds_without_a_network_request(run_command):
    ran = run_command([], {})
    assert (ran.code, ran.requested) == (0, []), ran.output


def test_command_fills_the_users_directory_and_lists_the_file_with_its_address(run_command):
    ran = run_command([SWAGGER.name], {SWAGGER.url: read_published(SWAGGER)})
    assert (ran.code, SWAGGER.url in ran.output) == (0, True), ran.output
    assert (ran.directory / SWAGGER.name).read_bytes() == read_published(SWAGGER)


def test_command_exits_with_an_error_naming_the_file_its_address_and_the_cause(run_command):
    ran = run_command([SWAGGER.name], {SWAGGER.url: WRONG_BODY})
    named = (SWAGGER.name, SWAGGER.url, SWAGGER.source_sha256, WRONG_BODY_SHA256)
    assert (ran.code != 0, [part for part in named if part not in ran.output]) == (True, []), ran.output
