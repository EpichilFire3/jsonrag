"""The share of the crd-units experiment's 200 questions whose field is visible at 8,000 tokens, over the Argo CD,
cert-manager and Prometheus files built as one set by the bundled CRD class: at least 78.5%, which is 157 of the 200
questions.

The questions (questions.jsonl) and their gold (fields.jsonl, same ids and order) are the experiment's, committed under
eval/corpus/annotations/crd-units/ and read from the checkout under test. The three documents are the files the fetch
leaves under eval/corpus/data/downloads/crd/ in the main checkout, and a test whose file is absent skips, naming it and
the command that fills it; nothing is written there. Each question is asked through
`retrieve` with no budget, so the list is the default 8,000 tokens. A question is visible when a result that is not a
stub belongs to the gold's CRD (its kind) and its tree, read at a pointer of the question's `gold` list, shows the type
and the description the CRD itself has at that pointer (each compared only where the CRD's field has one). The CRD of
a result is found by the document part of its `<document>#<pointer>` id, which the set's own `find_pointers` ties to a
kind; the type and description expected are read from the raw YAML with code that imports nothing of the product.

The build uses the real default embedder (bge-base at its pinned revision) and the shared embedding cache: the figure
was measured with it. The module runs only with --realdata.
"""

import json

import pytest
from shipped_fixtures import CHECKOUT, is_definition, read_stream, workload_paths

from jsonrag.known_retrievers import KubernetesCRDV1Retriever

pytestmark = pytest.mark.realdata

ANNOTATIONS = ("eval", "corpus", "annotations", "crd-units")
QUESTION_COUNT = 200
# At least 78.5% of the 200 questions, 157 of them.
VISIBLE_AT_LEAST = 157


@pytest.fixture(scope="module")
def main_checkout(corpus_root):
    return corpus_root.parents[2]


def read_lines(path):
    """The records of a committed annotation file: it is in the checkout under test, so it is read, not skipped for."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


@pytest.fixture(scope="module")
def asked(raw_definitions):
    """The 200 questions, each with its gold record, in file order."""
    annotations = CHECKOUT.joinpath(*ANNOTATIONS)
    questions = read_lines(annotations / "questions.jsonl")
    gold = read_lines(annotations / "fields.jsonl")
    if [record["id"] for record in questions] != [record["id"] for record in gold] or len(questions) != QUESTION_COUNT:
        pytest.fail(f"questions.jsonl and fields.jsonl are not the same {QUESTION_COUNT} ids in the same order")
    unknown = sorted({record["kind"] for record in gold} - set(raw_definitions))
    if unknown:
        pytest.fail(f"fields.jsonl names kinds no CRD of the three files has: {unknown}")
    return list(zip(questions, gold, strict=True))


@pytest.fixture(scope="module")
def raw_definitions(main_checkout):
    """Each CRD of the three files as written, by its kind."""
    return {
        document["spec"]["names"]["kind"]: document
        for path in workload_paths(main_checkout)
        for document in read_stream(path)
        if is_definition(document)
    }


@pytest.fixture(scope="module")
def crd_set(main_checkout):
    """The three files as one set, built by the bundled class with the default embedder and cache."""
    return KubernetesCRDV1Retriever(workload_paths(main_checkout))


@pytest.fixture(scope="module")
def kind_of_document(crd_set, raw_definitions):
    """The kind of each CRD document of the set, by the name the set gives the document."""
    kinds = {}
    for kind in raw_definitions:
        pointers = crd_set.find_pointers(f"$.spec.names[?@ == '{kind}']")
        documents = {pointer.partition("#")[0] for pointer in pointers if pointer.endswith("#/spec/names/kind")}
        if len(documents) != 1:
            pytest.fail(f"the kind {kind} is the kind of {len(documents)} documents of the set, not one")
        kinds[documents.pop()] = kind
    return kinds


def shows_field(match, gold, raw, kind_of_document, json_pointers):
    """Whether the result is of the gold's CRD and its tree shows the type and description the CRD has at a gold
    pointer."""
    document, _, pointer = match.pointers[0].rpartition("#")
    if kind_of_document.get(document) != gold["kind"]:
        return False
    for gold_pointer in gold["gold"]:
        if not json_pointers.contains(pointer, gold_pointer):
            continue
        written = json_pointers.resolve(raw, gold_pointer)
        # The tree is the unit's, rooted at its pointer; the gold pointer is read below that root ("" is the root).
        shown = json_pointers.resolve(match.value, gold_pointer[len(pointer) :])
        if not isinstance(written, dict) or not isinstance(shown, dict):
            continue
        expected = {key: written[key] for key in ("type", "description") if key in written}
        if {key: shown.get(key) for key in expected} == expected:
            return True
    return False


def is_visible(context, gold, raw, kind_of_document, json_pointers):
    return any(
        shows_field(match, gold, raw, kind_of_document, json_pointers) for match in context.results if not match.is_stub
    )


def test_field_of_at_least_157_of_the_200_crd_questions_is_visible_at_8000_tokens(
    crd_set, asked, raw_definitions, kind_of_document, json_pointers
):
    visible = [
        question["id"]
        for question, gold in asked
        if is_visible(
            crd_set.retrieve(question["question"]),
            gold,
            raw_definitions[gold["kind"]],
            kind_of_document,
            json_pointers,
        )
    ]
    assert len(visible) >= VISIBLE_AT_LEAST
