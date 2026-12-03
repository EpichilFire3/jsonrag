"""Computed answers: 100 questions each for SBOM, SARIF and CRDs, asked of the shipped mappings through search, aggregate
and list_values, over lookup, filter, count, group, percentile and links where the format has them (generalization spec,
Behaviour 30; ticket #139 criterion 4). It passes when every answer is right.

The gold is computed from the raw files by computed_answer_gold.py, which imports nothing of the product. The documents
are the two SBOMs (50 questions each), the two SARIF logs (100 over both: sarif_cwe.json is a taxonomy-only log, asked
about its taxa, and the other log is given the rest, asked as a temporary copy whose driver declares a rule per ruleId
so the links have their target) and the three Kubernetes files built as one set of
10 CRDs (100), read by absolute path from the main checkout. CycloneDX and CRDs use the bundled classes; SARIF uses the
class codegen writes for the caller's metaschema file. Every build passes the hash embedder and a temporary cache, so no
model loads. These tests run only with --realdata.
"""

import json

import pytest
from computed_answer_gold import (
    QUESTIONS_PER_FORMAT,
    Grouping,
    Listed,
    Pointers,
    Statistics,
    Units,
    crd_questions,
    sarif_set_questions,
    sbom_questions,
    with_driver_rules,
)
from shipped_fixtures import (
    SARIF_LOGS,
    SBOMS,
    bind_caller_classes,
    is_definition,
    read_json,
    read_stream,
    workload_paths,
)

from jsonrag.known_retrievers import CycloneDX15Retriever, KubernetesCRDV1Retriever
from jsonrag.search_arguments import SearchRefused

pytestmark = pytest.mark.realdata

KINDS_WITH_LINKS = {"lookup", "filter", "count", "group", "percentile", "links"}
# The CRD format has no references between units (Behaviour 30: "links where the format has them").
CRD_KINDS = {"lookup", "filter", "count", "group", "percentile"}


@pytest.fixture(scope="module")
def main_checkout(corpus_root):
    return corpus_root.parents[2]


@pytest.fixture(scope="module")
def build(tmp_path_factory, make_hash_embedder):
    cache = tmp_path_factory.mktemp("computed-answer-cache")

    def construct(retriever_class, document):
        return retriever_class(document, embedder=make_hash_embedder(), cache_directory=cache)

    return construct


@pytest.fixture(scope="module")
def sarif_class(main_checkout, tmp_path_factory, importing_files):
    with pytest.MonkeyPatch.context() as patch, importing_files(patch) as load:
        yield bind_caller_classes(main_checkout, tmp_path_factory.mktemp("caller-project"), load).sarif


@pytest.fixture(scope="module")
def sbom_asked(build, main_checkout):
    """Each SBOM's retriever and its 50 questions."""
    asked = []
    for relative in SBOMS:
        path = main_checkout / relative
        retriever = build(CycloneDX15Retriever, path)
        asked += [(retriever, question) for question in sbom_questions(path.name, read_json(path), 50)]
    return asked


@pytest.fixture(scope="module")
def sarif_asked(build, sarif_class, main_checkout, tmp_path_factory):
    """Each SARIF log's retriever and its questions: 100 over the two logs, the taxonomy-only log asked what its taxa
    give and the log of results given the rest. A log whose driver declares no rules is built from a copy, written
    in a temporary directory, whose driver declares one rule per ruleId, so the links are asked of it."""
    ruled_directory = tmp_path_factory.mktemp("sarif-with-driver-rules")
    logs, retrievers = [], []
    for relative in SARIF_LOGS:
        path = main_checkout / relative
        document = read_json(path)
        ruled = with_driver_rules(document)
        if ruled != document:
            path = ruled_directory / path.name
            path.write_text(json.dumps(ruled), encoding="utf-8")
            document = ruled
        logs.append((path.name, document))
        retrievers.append(build(sarif_class, path))
    return [
        (retrievers[position], question) for position, question in sarif_set_questions(logs, QUESTIONS_PER_FORMAT)
    ]


def name_definitions(retriever, definitions):
    """Each CRD with the name the set gives its document, found by the place of its plural in it."""
    named = []
    for definition in definitions:
        plural = definition["spec"]["names"]["plural"]
        pointers = retriever.find_pointers(f"$.spec.names[?@ == '{plural}']")
        documents = {pointer.partition("#")[0] for pointer in pointers if pointer.endswith("#/spec/names/plural")}
        if len(documents) != 1:
            pytest.fail(f"the plural {plural} is in {len(documents)} documents of the set, not one")
        named.append((documents.pop(), definition))
    return named


@pytest.fixture(scope="module")
def crd_asked(build, main_checkout):
    """The set of 10 CRDs and its 100 questions."""
    paths = workload_paths(main_checkout)
    retriever = build(KubernetesCRDV1Retriever, paths)
    definitions = [document for path in paths for document in read_stream(path) if is_definition(document)]
    questions = crd_questions(name_definitions(retriever, definitions), QUESTIONS_PER_FORMAT)
    return [(retriever, question) for question in questions]


def ask(retriever, question):
    return getattr(retriever, question.call)(**question.arguments)


def read_groups(aggregation, gold):
    """Whether the listed groups, their count and the units left out are what the raw file gives."""
    listed = {group.key: group.units for group in aggregation.groups}
    left_out = sum(1 for values in gold.unit_values if values and not values & set(listed))
    return (
        all(gold.counts.get(key) == units for key, units in listed.items())
        and len(listed) == min(20, len(gold.counts))
        and aggregation.group_count == len(gold.counts)
        and aggregation.units_left_out == left_out
    )


def read_listed(listed, gold):
    """Whether list_values gives the raw file's distinct values, its occurrences and each listed value's count."""
    total = sum(count for _, count in listed.values) + listed.rest
    return (
        listed.distinct == len(gold)
        and total == sum(gold.values())
        and len(listed.values) == min(20, len(gold))
        and all(gold.get(json.dumps(value)) == count for value, count in listed.values)
    )


def read_statistics(aggregation, gold):
    """Whether the value count and each percentile's value are what the raw file gives."""
    statistics = aggregation.statistics
    if statistics is None:
        return False
    found = tuple(sorted((entry.percentile, entry.value) for entry in statistics.percentiles))
    return (statistics.values, found) == (gold.values, gold.percentiles)


def is_right(question, answer):
    match question.gold:
        case Pointers(pointers=pointers):
            return tuple(sorted({hit.pointer for hit in answer})) == pointers
        case Units(units=units):
            return answer.units == units
        case Grouping() as gold:
            return read_groups(answer, gold)
        case Statistics() as gold:
            return read_statistics(answer, gold)
        case Listed(counts=counts):
            return read_listed(answer, counts)


def list_wrong(asked):
    """The questions answered wrongly or refused, each described with what went wrong."""
    wrong = []
    for retriever, question in asked:
        try:
            answer = ask(retriever, question)
        except (SearchRefused, ValueError) as refusal:
            wrong.append(f"{question.describe()} refused: {refusal}")
            continue
        if not is_right(question, answer):
            wrong.append(question.describe())
    return wrong


def test_sbom_questions_are_100_over_every_kind_the_format_has(sbom_asked):
    assert (len(sbom_asked), {question.kind for _, question in sbom_asked}) == (100, KINDS_WITH_LINKS)


def test_every_sbom_answer_matches_the_gold_computed_from_the_raw_files(sbom_asked):
    assert list_wrong(sbom_asked) == []


def test_sarif_questions_are_100_over_every_kind_the_format_has(sarif_asked):
    assert (len(sarif_asked), {question.kind for _, question in sarif_asked}) == (100, KINDS_WITH_LINKS)


def test_every_sarif_answer_matches_the_gold_computed_from_the_raw_files(sarif_asked):
    assert list_wrong(sarif_asked) == []


def test_crd_questions_are_100_over_every_kind_the_format_has(crd_asked):
    assert (len(crd_asked), {question.kind for _, question in crd_asked}) == (100, CRD_KINDS)


def test_every_crd_answer_matches_the_gold_computed_from_the_raw_files(crd_asked):
    assert list_wrong(crd_asked) == []
