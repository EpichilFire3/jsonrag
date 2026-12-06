"""The repository's licences: LICENSE, NOTICE, LICENSES, REUSE.toml, the licence files the package metadata names, and
the committed texts about them.

The MIT text is written out below from its published form. REUSE.toml is read by its published format (reuse.software,
version 3.3): an annotation's path is a glob or a list of globs, `*` stops at a slash and `**` does not, and the last
annotation that matches a file decides its licence. The notice and the corpus README's paragraph are free to choose
their sentences, so what is read there is the words and names that carry the terms, in any case. The licence field of
the package metadata is tests/contracts/test_package_licence.py's.
"""

import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
NOTICE = ROOT / "NOTICE"
ADDRESS = "https://github.com/EpichilFire3/jsonrag"
CC_BY = r"\bCC[ -]BY[ -]4\.0\b"
PHASE_0 = ("P0-embed-screen", "P0-llm-screen", "P0-llm-frontier")
CARDS = tuple(f"experiments/phase_0/{name}/card.md" for name in PHASE_0)

MIT_BODY = (
    "Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated "
    'documentation files (the "Software"), to deal in the Software without restriction, including without limitation '
    "the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and "
    "to permit persons to whom the Software is furnished to do so, subject to the following conditions: "
    "The above copyright notice and this permission notice shall be included in all copies or substantial portions of "
    "the Software. "
    'THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO '
    "THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE "
    "AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF "
    "CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS "
    "IN THE SOFTWARE."
)

# The licence is said to be open: "not yet chosen", "not chosen", "chosen yet" and "none granted", in wordings such as
# "no licence chosen yet", "has not chosen a licence", "until it does, no licence is granted" and "Not chosen yet".
# "no licence" alone is not read: the corpus records say it of other projects' documents.
NOT_CHOSEN = (
    r"licen[cs]e\b[^.]{0,80}\b(not (yet )?(been )?(chosen|decided)|yet to be chosen|none (yet )?granted)\b"
    r"|\bno licen[cs]e (yet|chosen|is chosen|has been chosen)\b"
    r"|\bnot (yet )?chosen (a|the|its) licen[cs]e\b"
    r"|\buntil it does, no licen[cs]e\b"
    r"|\bnot chosen yet\b"
)


def collapse(text):
    """The text on one line: line breaks, and the comment and quote marks that start a wrapped line, become one space."""
    return re.sub(r"[\s#>*]+", " ", text)


def read_collapsed(path):
    return collapse(path.read_text(encoding="utf-8"))


def read_licence_body(path):
    """A licence file's text without its title and its copyright line, on one line."""
    lines = path.read_text(encoding="utf-8").splitlines()
    body = " ".join(line for line in lines if not line.strip().lower().startswith("copyright (c)"))
    return " ".join(body.split()).removeprefix("MIT License ")


def require_checkout():
    """Skip, naming what is missing, unless git is on PATH and the repository root is in a git checkout (
    a source download has no .git, so git ls-files and git grep have nothing to read)."""
    reason = "needs a git checkout of the repository: a source download without .git has no tracked files to list"
    if shutil.which("git") is None:
        pytest.skip(reason)
    inside = subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        pytest.skip(reason)


def list_tracked_files():
    require_checkout()
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True)
    return [path for path in listed.stdout.split("\0") if path]


def find_tracked_text_files(pattern, *pathspecs):
    """The tracked text files with a line that matches the pattern, in any case. git grep exits 1 when there are none."""
    require_checkout()
    command = ["git", "grep", "-I", "-l", "-i", "-z", "-E", pattern, "--", *pathspecs]
    found = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    assert found.returncode in (0, 1), found.stderr
    return [path for path in found.stdout.split("\0") if path]


def read_annotations():
    """Each annotation of REUSE.toml, in order: the expression its globs make, and its licence expressions."""
    annotations = tomllib.loads((ROOT / "REUSE.toml").read_text(encoding="utf-8"))["annotations"]
    return [
        (
            "|".join(
                re.escape(glob).replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
                for glob in ([annotation["path"]] if isinstance(annotation["path"], str) else annotation["path"])
            ),
            (
                [annotation["SPDX-License-Identifier"]]
                if isinstance(annotation["SPDX-License-Identifier"], str)
                else annotation["SPDX-License-Identifier"]
            ),
        )
        for annotation in annotations
    ]


def find_licences(path, annotations):
    """The licence expressions of the last annotation that matches the path; none when no annotation does."""
    matching = [licences for globs, licences in annotations if re.fullmatch(globs, path)]
    return matching[-1] if matching else []


def read_package_licence_files():
    """The files the licence-files globs of the package metadata match, per glob."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    return {glob: sorted(ROOT.glob(glob)) for glob in project["license-files"]}


@pytest.mark.parametrize("name", ["LICENSE", "LICENSES/MIT.txt"])
def test_mit_licence_text_is_unmodified(name):
    assert read_licence_body(ROOT / name) == MIT_BODY


def test_licence_copyright_line_names_the_holder_followed_by_the_repository_address():
    lines = (ROOT / "LICENSE").read_text(encoding="utf-8").splitlines()
    stated = [line.strip() for line in lines if line.strip().lower().startswith("copyright")]
    assert len(stated) == 1, stated
    assert re.fullmatch(rf"Copyright \(c\) 2026 Sahil Shah\W+{re.escape(ADDRESS)}\W*", stated[0]), stated[0]


def test_package_licence_files_name_the_mit_text():
    matched = [path for paths in read_package_licence_files().values() for path in paths]
    assert MIT_BODY in [read_licence_body(path) for path in matched], matched


def test_package_licence_files_each_name_a_committed_file():
    unmatched = [glob for glob, paths in read_package_licence_files().items() if not paths]
    assert unmatched == []


def test_package_licence_files_name_no_apache_text():
    matched = [path.name for paths in read_package_licence_files().values() for path in paths]
    assert [name for name in matched if "apache" in name.lower()] == []


def test_repository_holds_one_reuse_file_at_its_root():
    assert [path for path in list_tracked_files() if Path(path).name == "REUSE.toml"] == ["REUSE.toml"]


def test_reuse_file_assigns_a_licence_to_every_top_level_directory():
    annotations = read_annotations()
    tracked = [path for path in list_tracked_files() if "/" in path]
    licensed = {path.split("/")[0] for path in tracked if find_licences(path, annotations)}
    assert {path.split("/")[0] for path in tracked} - licensed == set()


@pytest.mark.parametrize(
    ("directory", "suffix", "licence"),
    [
        pytest.param("src/", ".py", "MIT", id="product-code"),
        pytest.param("scripts/", ".py", "MIT", id="scripts"),
        pytest.param("docs/ARCHITECTURE", ".md", "CC-BY-4.0", id="architecture-document"),
        pytest.param("docs/ADAPTERS", ".md", "CC-BY-4.0", id="adapter-guide"),
        pytest.param("docs/research/generalization/transfer-report", ".md", "CC-BY-4.0", id="transfer-report"),
        pytest.param("docs/research/jsonrag/core-benchmark", ".md", "CC-BY-4.0", id="document-beside-the-paper-drafts"),
        pytest.param("docs/experiments/", ".md", "CC-BY-4.0", id="experiment-summary-pages"),
        pytest.param("docs/experiments/", ".zip", "MIT", id="experiment-tests-archive"),
        pytest.param(
            "docs/research/generalization/results/fhir-transfer-per-template",
            ".tsv",
            "CC-BY-4.0",
            id="results-table-quoting-fhir-agentbench",
        ),
    ],
)
def test_reuse_file_puts_each_kind_of_file_under_its_licence(directory, suffix, licence):
    annotations = read_annotations()
    files = [path for path in list_tracked_files() if path.startswith(directory) and path.endswith(suffix)]
    assert {tuple(find_licences(path, annotations)) for path in files} == {(licence,)}


@pytest.mark.parametrize(
    ("suffixes", "licence"),
    [
        pytest.param((".py", ".sh", ".R"), "MIT", id="programs"),
        pytest.param((".md", ".json", ".jsonl", ".tsv", ".txt"), "CC-BY-4.0", id="records"),
    ],
)
def test_reuse_file_puts_each_kind_of_experiment_file_under_its_licence(suffixes, licence):
    """The code is under MIT; the records beside it are under CC BY 4.0. The three phase 0 cards are reserved instead
    and are checked apart."""
    annotations = read_annotations()
    files = [
        path
        for path in list_tracked_files()
        if path.startswith("experiments/") and path.endswith(suffixes) and path not in CARDS
    ]
    assert files
    found = {path: find_licences(path, annotations) for path in files}
    assert {path: expressions for path, expressions in found.items() if expressions != [licence]} == {}


def test_reuse_file_puts_the_three_phase_0_cards_under_the_drafts_reservation():
    """The cards of P0-embed-screen, P0-llm-screen and P0-llm-frontier get the four paper drafts' LicenseRef- licence,
    and none is under CC BY 4.0."""
    annotations = read_annotations()
    drafts = find_licences("docs/research/jsonrag/paper.md", annotations)
    assert [licence.startswith("LicenseRef-") for licence in drafts] == [True], drafts
    found = {card: find_licences(card, annotations) for card in CARDS}
    assert found == {card: drafts for card in CARDS}


def test_reuse_file_leaves_the_other_phase_0_records_under_cc_by_or_mit():
    """Only the cards are reserved: the other records of the three experiments are under CC BY 4.0 or MIT, and a
    verdict.md or README.md of P0-embed-screen is under CC BY 4.0."""
    annotations = read_annotations()
    prefixes = tuple(f"experiments/phase_0/{name}/" for name in PHASE_0)
    files = [path for path in list_tracked_files() if path.startswith(prefixes) and path not in CARDS]
    assert files
    found = {path: find_licences(path, annotations) for path in files}
    stayed = (["CC-BY-4.0"], ["MIT"])
    assert {path: expressions for path, expressions in found.items() if expressions not in stayed} == {}
    summaries = [
        path
        for path in files
        if path.startswith("experiments/phase_0/P0-embed-screen/") and Path(path).name in ("verdict.md", "README.md")
    ]
    assert summaries
    assert {path: found[path] for path in summaries if found[path] != ["CC-BY-4.0"]} == {}


def test_reuse_file_puts_every_annotation_file_under_cc_by_4_0():
    """A file that quotes third-party text may add that text's licence with AND; CC-BY-4.0 stays one of its terms."""
    annotations = read_annotations()
    files = [path for path in list_tracked_files() if path.startswith("eval/corpus/annotations/")]
    assert files
    lacking = {}
    for path in files:
        expressions = find_licences(path, annotations)
        if not any("CC-BY-4.0" in re.split(r"\s+AND\s+", expression.strip()) for expression in expressions):
            lacking[path] = expressions
    assert lacking == {}


def test_reuse_file_puts_the_four_paper_drafts_under_one_reservation():
    """paper.md, claims.md, matrix.md and experiments.md are reserved, none under CC BY 4.0. All rights reserved is no
    SPDX licence: REUSE's name for such terms starts with LicenseRef-."""
    annotations = read_annotations()
    drafts = ("paper.md", "claims.md", "matrix.md", "experiments.md")
    found = {name: find_licences(f"docs/research/jsonrag/{name}", annotations) for name in drafts}
    assert {name: [licence.startswith("LicenseRef-") for licence in licences] for name, licences in found.items()} == {
        name: [True] for name in drafts
    }, found
    assert len({licences[0] for licences in found.values()}) == 1, found


FIVE_DRAFTS = tuple(
    f"docs/research/jsonrag/{name}"
    for name in ("paper.md", "survey-2026-11-07.md", "experiments.md", "matrix.md", "claims.md")
)


def test_reuse_file_puts_the_survey_under_the_paper_drafts_reservation():
    """The survey, the 2026-11-07 paper kept by rename, carries the paper's LicenseRef- reservation."""
    annotations = read_annotations()
    survey = find_licences("docs/research/jsonrag/survey-2026-11-07.md", annotations)
    paper = find_licences("docs/research/jsonrag/paper.md", annotations)
    assert (survey, [licence.startswith("LicenseRef-") for licence in survey]) == (paper, [True])


def test_reuse_file_reserves_exactly_the_five_paper_drafts_among_the_documents():
    """Under docs/, the paper, the survey, the experiment plan, the matrix and the claim ledger are the tracked files
    under the drafts' reservation, and no other is."""
    annotations = read_annotations()
    drafts = find_licences("docs/research/jsonrag/paper.md", annotations)
    documents = [path for path in list_tracked_files() if path.startswith("docs/")]
    assert {path for path in documents if find_licences(path, annotations) == drafts} == set(FIVE_DRAFTS)


def test_reuse_file_puts_the_measurements_document_under_cc_by_4_0():
    assert find_licences("docs/research/jsonrag/measurements.md", read_annotations()) == ["CC-BY-4.0"]


def test_notice_names_the_survey_among_the_reserved_paper_drafts():
    assert "survey-2026-11-07" in read_collapsed(NOTICE).lower()


def test_licences_directory_holds_the_text_of_each_licence_in_use():
    expressions = [expression for _, licences in read_annotations() for expression in licences]
    named = {name for expression in expressions for name in re.findall(r"[\w.+-]+", expression)}
    in_use = named - {"AND", "OR", "WITH"}
    texts = {path.stem for path in (ROOT / "LICENSES").glob("*.txt") if path.read_text(encoding="utf-8").strip()}
    assert in_use - texts == set()


def test_cc_by_text_is_the_attribution_4_0_licence():
    assert "Attribution 4.0 International" in read_collapsed(ROOT / "LICENSES" / "CC-BY-4.0.txt")


def test_experiments_hold_no_licence_file():
    names = r"(LICENSE.*|REUSE\.toml|.*\.license)"
    tracked = [path for path in list_tracked_files() if path.startswith("experiments/")]
    assert [path for path in tracked if re.fullmatch(names, Path(path).name)] == []


def test_no_code_file_carries_a_licence_header():
    assert find_tracked_text_files("^# *SPDX-License-Identifier", "*.py", "*.sh") == []


def test_notice_gives_the_credit_with_the_link():
    assert re.search(rf"Sahil Shah.{{0,200}}{re.escape(ADDRESS)}", read_collapsed(NOTICE), re.IGNORECASE)


@pytest.mark.parametrize(
    "marker",
    [
        pytest.param(CC_BY, id="cc-by-4.0"),
        pytest.param(r"\bcredit", id="credit"),
        pytest.param(r"\bannotations\b", id="annotations"),
        pytest.param(r"\bresults\b", id="committed-results"),
        pytest.param(r"\bdocumentation\b", id="documentation"),
    ],
)
def test_notice_states_what_the_credit_is_asked_for(marker):
    assert re.search(marker, read_collapsed(NOTICE), re.IGNORECASE)


@pytest.mark.parametrize(
    "marker",
    [
        pytest.param(r"\bpaper\b", id="paper"),
        pytest.param(r"\ball rights\b", id="all-rights"),
        pytest.param(r"\breserved\b", id="reserved"),
        pytest.param(r"\bvenue\b", id="venue"),
        pytest.param(r"\bmisuse\b", id="misuse"),
        pytest.param(r"\bask\b", id="ask"),
        pytest.param(r"\bvery likely\b", id="very-likely"),
        pytest.param(r"\btold yes\b", id="told-yes"),
        pytest.param(r"\bshort quotations\b", id="short-quotations"),
        pytest.param(r"\bwithout asking\b", id="without-asking"),
    ],
)
def test_notice_states_the_reservation_on_the_paper_drafts(marker):
    assert re.search(marker, read_collapsed(NOTICE), re.IGNORECASE)


@pytest.mark.parametrize("draft", ["paper.md", "claims.md", "matrix.md", "experiments.md"])
def test_notice_names_each_of_the_four_paper_drafts(draft):
    assert draft.lower() in read_collapsed(NOTICE).lower()


@pytest.mark.parametrize("name", PHASE_0)
def test_notice_names_each_of_the_three_phase_0_cards(name):
    """The cards are reserved, so the notice file names each of the three."""
    near = rf"{name}.{{0,300}}\bcards?\b|\bcards?\b.{{0,300}}{name}"
    assert re.search(near, read_collapsed(NOTICE), re.IGNORECASE)


def test_notice_says_the_experiment_tests_archive_is_under_mit():
    """The archive holds code, and the code is under MIT: one sentence of the notice names the archive under
    docs/experiments and the MIT licence."""
    parts = re.split(r"(?<=[.!?:])\s+|\n\s*\n|\n\s*[-*]\s", NOTICE.read_text(encoding="utf-8"))
    sentences = [collapse(part) for part in parts]
    assert [text for text in sentences if "experiment-tests.zip" in text and re.search(r"\bMIT\b", text)]


def test_notice_credits_fhir_agentbench_under_cc_by():
    near = rf"FHIR-AgentBench.{{0,400}}{CC_BY}|{CC_BY}.{{0,400}}FHIR-AgentBench"
    assert re.search(near, read_collapsed(NOTICE), re.IGNORECASE)


@pytest.mark.parametrize(
    "markers",
    [
        pytest.param(
            (
                "FHIR-AgentBench",
                "arXiv:2509.19319",
                "CC-BY-4.0",
                "fhir-transfer-per-template.tsv",
                "76 question templates",
            ),
            id="fhir-agentbench",
        ),
        pytest.param(("MIMIC-IV-on-FHIR demo", "2.1.0", "ODbL-1.0"), id="mimic-iv-on-fhir"),
        pytest.param(("Postman collections", "eval/corpus/sources.lock.json"), id="postman-collections"),
    ],
)
def test_transfer_results_notice_keeps_each_third_party(markers):
    notice = read_collapsed(ROOT / "docs" / "research" / "generalization" / "results" / "NOTICE")
    assert [marker for marker in markers if marker.lower() not in notice.lower()] == []


def test_transfer_results_notice_names_the_one_patient_record_value_under_odbl():
    """The refusal messages quote "Mitral stenosis" from a patient record, which stays under ODbL-1.0."""
    notice = read_collapsed(ROOT / "docs" / "research" / "generalization" / "results" / "NOTICE").lower()
    wanted = ("mitral stenosis", "odbl-1.0", "reasons", "per-template")
    assert [marker for marker in wanted if marker not in notice] == []
    assert "no value of one" not in notice


@pytest.mark.parametrize(
    "sentence",
    [
        pytest.param(
            "Only openly licensed W-GURU content is uploaded; W-REST and W-PM content never leaves the machine.",
            id="only-openly-licensed-content-is-uploaded-sentence",
        ),
        pytest.param(
            "W-REST: embedded locally on CPU, because the Spotify and TMDB specs never leave this machine",
            id="w-rest-embedded-locally-on-cpu-sentence",
        ),
    ],
)
def test_experiments_record_keeps_each_local_only_sentence_with_a_dated_correction(sentence):
    """The sentence stays as written; within 600 characters after it a correction dated 2026-12-04 names
    P0-embed-screen and 2026-11-09, the hosted service and data collection, and does not say "later experiment"."""
    text = read_collapsed(ROOT / "docs" / "research" / "jsonrag" / "experiments.md").lower()
    stated = collapse(sentence).lower()
    start = text.find(stated)
    assert start >= 0
    beside = text[start + len(stated) : start + len(stated) + 600]
    wanted = ("2026-12-04", "p0-embed-screen", "2026-11-09", "hosted", "data collection")
    assert [marker for marker in wanted if marker not in beside] == []
    assert "later experiment" not in beside


def test_experiment_summary_page_no_longer_says_the_descriptions_were_never_uploaded():
    """docs/experiments/p0-embed-screen.md names the embedding through a hosted service, and does not say "never
    uploaded"."""
    page = read_collapsed(ROOT / "docs" / "experiments" / "p0-embed-screen.md").lower()
    assert "never uploaded" not in page
    assert "hosted" in page


def test_package_licence_files_leave_out_the_paper_reservation_text():
    """The wheel holds no paper draft, so licence-files does not name the reservation's text."""
    matched = [path.name for paths in read_package_licence_files().values() for path in paths]
    assert "LicenseRef-Paper-Drafts.txt" not in matched


def test_no_committed_text_says_the_licence_is_not_chosen():
    outside = (".", ":!experiments", ":!.experiment", ":!tests")
    texts = {path: read_collapsed(ROOT / path) for path in find_tracked_text_files("licen[cs]e", *outside)}
    stale = {path: re.search(NOT_CHOSEN, text, re.IGNORECASE) for path, text in texts.items()}
    assert {path: match.group() for path, match in stale.items() if match} == {}


def test_corpus_readme_explains_the_spotify_and_tmdb_files_in_one_paragraph():
    """The paragraph names the phase 0 embedding screen P0-embed-screen and 2026-11-09, says the text of both files was
    cut into pieces and embedded through a hosted service with data collection off, and does not say "excerpts"."""
    markers = (
        r"\bSpotify\b",
        r"\bTMDB\b",
        r"\bmusic\b",
        r"\bfilms?\b",
        r"\buser data\b",
        r"\bP0-embed-screen\b",
        r"2026-11-09",
        r"\bpieces\b",
        r"\bhosted\b",
        r"\bdata collection\b",
        r"\bscores\b",
        r"\brepository\b",
    )
    readme = (ROOT / "eval" / "corpus" / "README.md").read_text(encoding="utf-8")
    paragraphs = [collapse(paragraph) for paragraph in re.split(r"\n\s*\n", readme)]
    stating = [text for text in paragraphs if all(re.search(marker, text, re.IGNORECASE) for marker in markers)]
    assert len(stating) == 1, f"{len(stating)} paragraphs hold all of {markers}"
    assert not re.search(r"\bexcerpts\b", stating[0], re.IGNORECASE), stating[0]
