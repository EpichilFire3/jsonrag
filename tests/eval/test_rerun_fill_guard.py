"""Run 1's tuning only scores: it stops before embedding anything on this machine, naming the fill, when the cache lacks a
text the tuning grid needs (jsonrag_eval.rerun_run.require_fills, and main's `tune` and `run`).

Ticket #192 criterion 3: "Given a cache that lacks an embedding the tuning grid needs, when `rerun_run tune` or `run`
starts tuning, then it stops before embedding anything on this machine and names the missing fill (`kaggle-upload`/
`kaggle-download` for open data and FHIR, `embed-local` for the other restricted workloads)." The stop is a SystemExit,
which main does not catch (the ledger's "Bundle, round 2").

The embedder is the external boundary: the hash embedder of tests/conftest.py inside one that keeps every embed call, so
a test sees that nothing was embedded. main builds its embedder through jsonrag_eval.rerun_run.default_embedder, which a
command test replaces there. The cache is filled, where a case needs it, with the texts run_texts lists, embedded by the
hash embedder through sweep_embedding.embed_restricted; the recording embedder shares its model and revision, so their
cache keys are the same. The questions are test_rerun_embedding_routes.py's: one of an open workload (w-guru), one of FHIR
and one of a restricted workload (w-rest), each over a small fixture document.
"""

import json

import pytest
from sweep_fixtures import build_sweeper, write_documents
from test_rerun_embedding_routes import (
    CERT_QUESTION,
    PATIENT_QUESTION,
    PAYMENTS,
    PAYMENTS_DOCUMENT,
    PAYMENTS_QUESTION,
)
from test_rerun_paid_run import arrange

from jsonrag.embedding_cache import FileEmbeddingCache, make_cache_key
from jsonrag.protocols import Embedder
from jsonrag_eval import rerun_run, slice_run
from jsonrag_eval.question_gold import BenchmarkGold
from jsonrag_eval.question_sets import QuestionRecords
from jsonrag_eval.rerun_run import main, require_fills, run_texts
from jsonrag_eval.sweep_embedding import embed_restricted

KAGGLE_FILLS = ("kaggle-upload", "kaggle-download")
LOCAL_FILL = ("embed-local",)
NAMES_A_KAGGLE_FILL = r"kaggle-(upload|download)"


class RecordingEmbedder(Embedder):
    """Another embedder, with the texts of every embed call kept in `calls`."""

    def __init__(self, embedder):
        self._embedder = embedder
        self.calls = []

    @property
    def model(self):
        return self._embedder.model

    @property
    def revision(self):
        return self._embedder.revision

    @property
    def input_limit(self):
        return self._embedder.input_limit

    def count_tokens(self, texts, mode):
        return self._embedder.count_tokens(texts, mode)

    def embed(self, texts, mode):
        self.calls.append((mode, list(texts)))
        return self._embedder.embed(texts, mode)


@pytest.fixture
def grid(tmp_path, hash_embedder, no_hosted_endpoint):
    """A sweeper over the fixture documents and the W-REST document, embedding through a recording embedder and caching
    under tmp/cache: the sweeper, the recording embedder and the cache directory."""
    recording = RecordingEmbedder(hash_embedder)
    sweeper = build_sweeper(tmp_path, recording)
    path = tmp_path / "corpus" / PAYMENTS
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(PAYMENTS_DOCUMENT), encoding="utf-8")
    return sweeper, recording, tmp_path / "cache"


def listed_texts(sweeper, questions):
    return [text for texts in run_texts(sweeper, questions).values() for text in texts]


def missing_texts(embedder, cache, texts):
    """The texts the cache holds no document vector for."""
    vectors = FileEmbeddingCache(cache).get([make_cache_key(embedder, "document", text) for text in texts])
    return [text for text, vector in zip(texts, vectors, strict=True) if vector is None]


def names(message, fills):
    return any(fill in message for fill in fills)


@pytest.mark.parametrize(
    ("question", "named", "not_named"),
    [
        pytest.param(CERT_QUESTION, KAGGLE_FILLS, LOCAL_FILL, id="open-workload"),
        pytest.param(PATIENT_QUESTION, KAGGLE_FILLS, LOCAL_FILL, id="fhir"),
        pytest.param(PAYMENTS_QUESTION, LOCAL_FILL, KAGGLE_FILLS, id="restricted-workload"),
    ],
)
def test_tuning_over_an_empty_cache_stops_naming_the_fill_of_the_texts_data_class(grid, question, named, not_named):
    sweeper, recording, cache = grid
    texts = listed_texts(sweeper, [question])
    # The arrangement: the grid needs texts and the cache holds none of them.
    assert (bool(texts), missing_texts(recording, cache, texts) == texts) == (True, True)
    records = QuestionRecords(seed=7, questions=(question,), dropped=())
    with pytest.raises(SystemExit) as stop:
        require_fills(sweeper, records, recording, cache)
    message = str(stop.value)
    assert (names(message, named), names(message, not_named), recording.calls) == (True, False, []), message


def test_tuning_whose_cache_lacks_only_restricted_texts_stops_naming_embed_local(grid, hash_embedder):
    sweeper, recording, cache = grid
    embed_restricted(hash_embedder, FileEmbeddingCache(cache), listed_texts(sweeper, [CERT_QUESTION, PATIENT_QUESTION]))
    questions = (CERT_QUESTION, PATIENT_QUESTION, PAYMENTS_QUESTION)
    # The arrangement: the open and FHIR texts are cached and some of the restricted workload's are not.
    assert missing_texts(recording, cache, listed_texts(sweeper, [CERT_QUESTION, PATIENT_QUESTION])) == []
    assert missing_texts(recording, cache, listed_texts(sweeper, [PAYMENTS_QUESTION])) != []
    with pytest.raises(SystemExit) as stop:
        require_fills(sweeper, QuestionRecords(seed=7, questions=questions, dropped=()), recording, cache)
    message = str(stop.value)
    assert (names(message, LOCAL_FILL), names(message, KAGGLE_FILLS), recording.calls) == (True, False, []), message


def test_tuning_with_every_grid_text_cached_goes_on_without_embedding(grid, hash_embedder):
    sweeper, recording, cache = grid
    questions = (CERT_QUESTION, PATIENT_QUESTION, PAYMENTS_QUESTION)
    embed_restricted(hash_embedder, FileEmbeddingCache(cache), listed_texts(sweeper, questions))
    # The arrangement: every text the grid lists is cached.
    assert missing_texts(recording, cache, listed_texts(sweeper, questions)) == []
    require_fills(sweeper, QuestionRecords(seed=7, questions=questions, dropped=()), recording, cache)
    assert recording.calls == []


def test_tuning_question_without_retrieval_gold_needs_no_cached_text(grid):
    # Ticket #193: the guard counts only the questions tune scores, those with retrieval gold; FHIR's carry a benchmark
    # answer and have none.
    sweeper, recording, cache = grid
    patient = PATIENT_QUESTION.model_copy(update={"gold": BenchmarkGold(answer="Atorvastatin")})
    texts = listed_texts(sweeper, [patient])
    # The arrangement: the question's scope has texts and the cache holds none of them.
    assert (bool(texts), missing_texts(recording, cache, texts) == texts) == (True, True)
    require_fills(sweeper, QuestionRecords(seed=7, questions=(patient,), dropped=()), recording, cache)
    assert recording.calls == []


def test_fhir_patient_over_the_sample_limit_lists_no_text(grid, monkeypatch):
    # Ticket #193: a FHIR patient over slice_run's FHIR_LIMIT_BYTES is never drawn, so run_texts leaves it out.
    sweeper, _, _ = grid
    # The arrangement: within the limit the patient's texts are listed.
    assert listed_texts(sweeper, [PATIENT_QUESTION]) != []
    monkeypatch.setattr(slice_run, "FHIR_LIMIT_BYTES", 0)
    assert (listed_texts(sweeper, [PATIENT_QUESTION]), listed_texts(sweeper, [CERT_QUESTION]) != []) == ([], True)


@pytest.fixture
def recorded_default(monkeypatch, hash_embedder):
    """The embedder main builds, replaced where main reads it by a recording one over the hash embedder."""
    recording = RecordingEmbedder(hash_embedder)
    monkeypatch.setattr(rerun_run, "default_embedder", lambda *arguments, **options: recording)
    return recording


def test_tune_command_over_an_empty_cache_stops_naming_a_kaggle_fill_and_writes_nothing(
    tmp_path, recorded_default, no_hosted_endpoint
):
    root = write_documents(tmp_path / "corpus")
    records = tmp_path / "records.json"
    records.write_text(
        QuestionRecords(seed=7, questions=(CERT_QUESTION, PATIENT_QUESTION), dropped=()).model_dump_json(), "utf-8"
    )
    output, cache = tmp_path / "output", tmp_path / "cache"
    output.mkdir()
    cache.mkdir()
    # The arrangement: the cache is an empty directory, so it lacks every text.
    assert list(cache.iterdir()) == []
    with pytest.raises(SystemExit, match=NAMES_A_KAGGLE_FILL):
        main(["tune", str(records), str(root), str(output), "--cache", str(cache)])
    assert (sorted(output.rglob("*")), recorded_default.calls) == ([], [])


def test_run_that_has_to_tune_over_an_empty_cache_stops_naming_a_kaggle_fill_and_writes_no_check(
    tmp_path, recorded_default, no_hosted_endpoint
):
    # test_rerun_paid_run.py's inputs with TUNE empty, so the run has to tune; every question is of open data or FHIR.
    # The stub run embeds nothing real and tunes over an empty cache (test_rerun_paid_run.py), so the non-stub path is
    # driven: without `--stub`, `run` builds its embedder through the replaced default_embedder.
    argv, _ = arrange(tmp_path, check_one_passed=True, tuned=False)
    argv = [argument for argument in argv if argument != "--stub"]
    tune, cache = tmp_path / "tune", tmp_path / "cache"
    assert ("--stub" in argv, list(tune.iterdir()), list(cache.iterdir())) == (False, [], [])
    with pytest.raises(SystemExit, match=NAMES_A_KAGGLE_FILL):
        main(argv)
    assert (
        sorted(tune.iterdir()),
        sorted(tmp_path.joinpath("output").rglob("rows.jsonl")),
        recorded_default.calls,
    ) == (
        [],
        [],
        [],
    )
