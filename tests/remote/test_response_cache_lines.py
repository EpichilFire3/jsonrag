"""The response cache as JSON Lines (P3 card Addendum 12, a QoL change under epic #97): a reply is appended to
response_cache.jsonl as it is accepted; `pack` moves the cache's own replies into response_cache.jsonl.gz, P2's packed
form, and removes the log; a cache reads its pack, its log and an older cache's one-file-per-reply entries; a seed is
read and never written; a log line a crash cut short is dropped, and the next reply starts a line of its own."""

import gzip
import json

import pytest

from jsonrag_eval.pinned import CACHE_LOG, CACHE_PACK, Completion, ResponseCache

URL = "https://openrouter.ai/api/v1/chat/completions"
FIRST = {"model": "deepseek/deepseek-v4.1-flash", "messages": [{"role": "user", "content": "list the pets"}]}
SECOND = {"model": "deepseek/deepseek-v4.1-flash", "messages": [{"role": "user", "content": "list the owners"}]}
REPLY = Completion(content="GET /pets", model="deepseek/deepseek-v4.1-flash", provider="DeepInfra")
OTHER = Completion(content="GET /owners", model="deepseek/deepseek-v4.1-flash", provider="DeepInfra")


def lines(path):
    with gzip.open(path, "rt", encoding="utf-8") if path.suffix == ".gz" else path.open(encoding="utf-8") as text:
        return [json.loads(line) for line in text]


def test_a_reply_is_one_line_of_the_log_and_a_new_cache_finds_it(tmp_path):
    ResponseCache(tmp_path).put(URL, FIRST, REPLY)
    assert (len(lines(tmp_path / CACHE_LOG)), ResponseCache(tmp_path).get(URL, FIRST)) == (1, REPLY)


def test_pack_moves_the_replies_into_the_gzip_pack_and_removes_the_log(tmp_path):
    cache = ResponseCache(tmp_path)
    cache.put(URL, FIRST, REPLY)
    cache.put(URL, SECOND, OTHER)
    packed = cache.pack()
    found = ResponseCache(tmp_path)
    assert (packed, (tmp_path / CACHE_LOG).exists(), len(lines(tmp_path / CACHE_PACK))) == (2, False, 2)
    assert (found.get(URL, FIRST), found.get(URL, SECOND)) == (REPLY, OTHER)


def test_a_cache_reads_its_pack_and_appends_after_it(tmp_path):
    first = ResponseCache(tmp_path)
    first.put(URL, FIRST, REPLY)
    first.pack()
    ResponseCache(tmp_path).put(URL, SECOND, OTHER)
    found = ResponseCache(tmp_path)
    assert (found.get(URL, FIRST), found.get(URL, SECOND)) == (REPLY, OTHER)


def test_a_line_cut_short_is_dropped_and_the_next_reply_starts_its_own_line(tmp_path):
    ResponseCache(tmp_path).put(URL, FIRST, REPLY)
    log = tmp_path / CACHE_LOG
    log.write_text(log.read_text() + '{"id": "cut', encoding="utf-8")
    ResponseCache(tmp_path).put(URL, SECOND, OTHER)
    found = ResponseCache(tmp_path)
    assert (len(lines(log)), found.get(URL, FIRST), found.get(URL, SECOND)) == (2, REPLY, OTHER)


def test_a_seed_is_read_and_never_written(tmp_path):
    run, follow = tmp_path / "run", tmp_path / "follow"
    seeded = ResponseCache(run)
    seeded.put(URL, FIRST, REPLY)
    seeded.pack()
    cache = ResponseCache(follow, seeds=(run / CACHE_PACK,))
    cache.put(URL, SECOND, OTHER)
    cache.pack()
    assert cache.get(URL, FIRST) == REPLY
    assert [entry["reply"]["content"] for entry in lines(follow / CACHE_PACK)] == ["GET /owners"]


@pytest.mark.parametrize("pack_first", [pytest.param(False, id="read"), pytest.param(True, id="packed")])
def test_an_older_caches_one_file_entries_are_read_and_packed(tmp_path, pack_first):
    older = ResponseCache(tmp_path)
    path = older._path(URL, FIRST, "")
    path.write_text(REPLY.model_dump_json(), encoding="utf-8")
    cache = ResponseCache(tmp_path)
    if pack_first:
        cache.pack()
        cache = ResponseCache(tmp_path)
    assert (cache.get(URL, FIRST), path.exists()) == (REPLY, not pack_first)
