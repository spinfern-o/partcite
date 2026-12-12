import json

import pytest

from backend.audit import store as S
from backend.audit.retrieve import retrieve
from backend.audit.store import MemoryStore, check_quota, get_store, slim_pages


def test_quota_visitor_then_global():
    st = MemoryStore()
    assert check_quota(st, "1.1.1.1", "d", 2) == "ok"
    assert check_quota(st, "1.1.1.1", "d", 2) == "visitor_limit"
    assert check_quota(st, "1.1.1.1", "d2", 2) == "ok"  # new day
    assert check_quota(st, "2.2.2.2", "d", 2) == "ok"
    assert check_quota(st, "3.3.3.3", "d", 2) == "global_limit"  # audit number cap+1
    assert st.incr("quota:global:d", 1) == 4  # visitor_limit above did not burn the global count


def test_store_roundtrip():
    st = MemoryStore()
    st.put("k", {"a": [1]})
    assert st.get("k") == {"a": [1]} and st.get("nope") is None


def test_get_store_env(monkeypatch):
    for k in ("UPSTASH_REDIS_REST_URL", "UPSTASH_REDIS_REST_TOKEN", "KV_REST_API_URL", "KV_REST_API_TOKEN",
              "PARTCITE_KV_REST_API_URL", "PARTCITE_KV_REST_API_TOKEN", "VERCEL"):
        monkeypatch.delenv(k, raising=False)
    assert isinstance(get_store(), MemoryStore)
    monkeypatch.setenv("VERCEL", "1")
    with pytest.raises(RuntimeError):
        get_store()
    monkeypatch.setenv("PARTCITE_KV_REST_API_URL", "https://p.test")
    monkeypatch.setenv("PARTCITE_KV_REST_API_TOKEN", "t")
    s = get_store()
    assert isinstance(s, S.KVStore)
    monkeypatch.setenv("KV_REST_API_URL", "https://x.test")
    monkeypatch.setenv("KV_REST_API_TOKEN", "t")
    assert isinstance(get_store(), S.KVStore)


def test_kvstore_commands(monkeypatch):
    sent = []

    class R:
        def __init__(self, body): self.body = body
        def raise_for_status(self): pass
        def json(self): return [{"result": json.dumps({"a": 1}) if c[0] == "GET" else 1} for c in self.body]

    monkeypatch.setattr(S.requests, "post", lambda url, headers, json, timeout: sent.append((url, json)) or R(json))
    kv = S.KVStore("https://u.test/", "tok")
    assert kv.get("k") == {"a": 1} and kv.incr("q", 5) == 1
    kv.put("k", {"a": 1})
    assert sent[0] == ("https://u.test/pipeline", [["GET", "k"]])
    assert sent[1][1][1] == ["EXPIRE", "q", 5, "NX"]
    assert sent[2][1][0][:3] == ["SET", "k", '{"a": 1}']


def test_stored_pages_keep_links_and_retrieve_walks():
    pages = [{"id": "p1", "url": "https://x.test/", "title": "T", "hash": "h", "fetched_on": "d", "hop": 0,
              "passages": [{"id": "p1_a", "text": "home"}],
              "links": [{"to_url": "https://x.test/a", "anchor": "caster"}, {"to_url": "https://other.test/", "anchor": "x"}]},
             {"id": "p2", "url": "https://x.test/a", "title": "Caster", "passages": [{"id": "p2_a", "text": "caster 8 in"}], "links": []}]
    st = MemoryStore()
    st.put("pages", slim_pages(pages))
    back = st.get("pages")
    assert set(back[0]) == {"id", "url", "title", "passages", "links"}
    assert back[0]["links"] == [{"to_url": "https://x.test/a", "anchor": "caster"}]  # off-site link dropped
    assert len(retrieve("caster", "p1", back)["visited"]) > 1


def test_site_of_and_today():
    assert S.site_of("https://WWW.Example.com/x?y") == "example.com"
    assert S.site_of("example.com:8080") is None and S.site_of("a" * 300) is None and S.site_of(5) is None
    assert len(S.today()) == 10 and S.RATE_LIMIT.search("HTTP 429") and not S.RATE_LIMIT.search("part 14290")


def test_memory_zset_and_catalog_hash():
    m = MemoryStore()
    m.zadd("z", 20261212, "b"); m.zadd("z", 20261211, "a"); m.zadd("z", 20261212, "b")
    assert m.zrange("z") == ["a", "b"] and m.zrange("z", 0, 0, withscores=True) == [["a", 20261211]] and m.zrange("none") == []
    c1 = {"skus": [{"sku": "B", "fields": {"x": {"value": 1, "unit": None}}}, {"sku": "A", "fields": {}}]}
    c2 = {"skus": list(reversed(c1["skus"]))}
    assert S.catalog_hash(c1) == S.catalog_hash(c2) and len(S.catalog_hash(c1)) == 16
    assert S.catalog_hash(c1) != S.catalog_hash({"skus": [{"sku": "A", "fields": {}}]})


def test_catalog_hash_ignores_citations():
    def cat(sku="ABC-100", value=8, **cite):
        return {"skus": [{"sku": sku, "product_type": "caster", "fields": {
            "wheel_diameter": {"value": value, "unit": "in", "page_id": "page_001", "passage_id": "pa", **cite}}}]}
    h = S.catalog_hash(cat())
    assert S.catalog_hash(cat(page_id="page_009", passage_id="pz", quote="8 in", scope="row")) == h
    assert S.catalog_hash(cat(sku="abc 100")) == h  # same id once normalized
    assert S.catalog_hash(cat(value=10)) != h
    assert S.catalog_hash({"skus": [{**cat()["skus"][0], "product_type": "wheel"}]}) != h


def test_kvstore_zset_and_ttl(monkeypatch):
    sent = []

    class R:
        def __init__(self, body): self.body = body
        def raise_for_status(self): pass
        def json(self): return [{"result": ["a", "1", "b", "2"] if c[0] == "ZRANGE" else 1} for c in self.body]

    monkeypatch.setattr(S.requests, "post", lambda url, headers, json, timeout: sent.append(json[0]) or R(json))
    kv = S.KVStore("https://u.test", "t")
    kv.zadd("z", 5, "m"); kv.put("k", 1, ttl_s=None); kv.put("k", 1)
    assert kv.zrange("z", 0, -1, withscores=True) == [["a", 1.0], ["b", 2.0]] and kv.zrange("z") == ["a", "1", "b", "2"]
    assert sent[0] == ["ZADD", "z", 5, "m"] and sent[1] == ["SET", "k", "1"] and sent[2][3:] == ["EX", S.TTL_S]
    assert sent[3] == ["ZRANGE", "z", 0, -1, "WITHSCORES"]
