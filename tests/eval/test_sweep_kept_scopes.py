"""The sweeper keeps the pools of its last KEPT_SCOPES scopes only (jsonrag_eval.sweep.Sweeper): each product retriever
reads the whole vector cache manifest into memory, and keeping every scope's ran the attended run's tune out of memory."""

from sweep_fixtures import CERTS, HARBOUR, PATIENT, build_sweeper, question

from jsonrag_eval.sweep import KEPT_SCOPES, sweep


def test_a_scope_used_again_soon_reuses_its_pool(tmp_path, hash_embedder):
    sweeper = build_sweeper(tmp_path, hash_embedder)
    first = sweeper.pool(sweeper.documents([CERTS]), "path-lines", 256)
    sweeper.pool(sweeper.documents([PATIENT]), "path-lines", 256)
    assert sweeper.pool(sweeper.documents([CERTS]), "path-lines", 256) is first


def test_a_scope_older_than_the_kept_ones_is_dropped_and_built_again(tmp_path, hash_embedder):
    assert KEPT_SCOPES == 2
    sweeper = build_sweeper(tmp_path, hash_embedder)
    first = sweeper.pool(sweeper.documents([CERTS]), "path-lines", 256)
    sweeper.pool(sweeper.documents([PATIENT]), "path-lines", 256)
    sweeper.pool(sweeper.documents([HARBOUR]), "path-lines", 256)
    assert sweeper.pool(sweeper.documents([CERTS]), "path-lines", 256) is not first


def test_sweep_gives_a_scopes_questions_together(tmp_path, hash_embedder):
    sweeper = build_sweeper(tmp_path, hash_embedder)
    asked = [question("c1"), question("h1", fmt="geojson", document=HARBOUR), question("c2")]
    seen = []
    for row in sweep(sweeper, asked):
        if not seen or seen[-1] != row.question:
            seen.append(row.question)
    assert [q for q in seen if q.startswith("c")] == ["c1", "c2"] and seen.index("c2") == seen.index("c1") + 1
