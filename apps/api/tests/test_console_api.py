"""Tests for the endpoints that serve the web console."""
from conftest import rec


def post_batch(w, key, records):
    r = w.client.post("/v1/collections/batch", json={"records": records}, headers=w.h(key))
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- collections limit
def test_collections_limit_returns_the_newest_rows_in_time_order(world):
    post_batch(world, "sec1", [rec(i, minutes=i) for i in range(12)])
    rows = world.client.get("/v1/collections?limit=5", headers=world.h("sec1")).json()
    assert [r["device_seq"] for r in rows] == [7, 8, 9, 10, 11]
    everything = world.client.get("/v1/collections", headers=world.h("sec1")).json()
    assert [r["device_seq"] for r in everything] == list(range(12))
