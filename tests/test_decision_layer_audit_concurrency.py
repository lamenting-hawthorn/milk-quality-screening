"""S3: the audit hash chain stays valid when several processes append to one file."""

import multiprocessing as mp

from decision_layer import AuditLog, JsonlAuditSink, verify_chain


def _worker(path, tag, n, start_evt):
    log = AuditLog(JsonlAuditSink(path))  # each process builds its own log (own cached tail), as API workers do
    start_evt.wait()
    for i in range(n):
        log.record(kind="case", tag=tag, i=i)


def test_two_processes_appending_concurrently_keep_the_chain_valid(tmp_path):
    path = tmp_path / "audit" / "dl.jsonl"
    ctx = mp.get_context("fork")
    evt = ctx.Event()
    procs = [ctx.Process(target=_worker, args=(str(path), t, 150, evt)) for t in ("a", "b", "c")]
    for p in procs:
        p.start()
    evt.set()
    for p in procs:
        p.join(timeout=60)
        assert p.exitcode == 0
    recs = JsonlAuditSink(path).read()
    assert len(recs) == 450
    assert verify_chain(recs) == {"ok": True, "checked": 450}
    for tag in "abc":  # nothing lost, per-process order preserved
        assert [r["i"] for r in recs if r["tag"] == tag] == list(range(150))


def test_stale_in_memory_tail_does_not_fork_the_chain(tmp_path):
    path = tmp_path / "dl.jsonl"
    a, b = AuditLog(JsonlAuditSink(path)), AuditLog(JsonlAuditSink(path))
    a.record(x=1)
    b.record(x=2)  # b's cached tail is stale: the tail hash must be re-read under the lock
    a.record(x=3)
    assert verify_chain(JsonlAuditSink(path).read()) == {"ok": True, "checked": 3}


def test_prepared_records_are_chained_when_written_and_stamped(tmp_path):
    log = AuditLog(JsonlAuditSink(tmp_path / "dl.jsonl"))
    prepared = log.prepare(kind="case")
    log.record(kind="other")  # written meanwhile
    rec = log.write_prepared(prepared, transaction="committed")
    assert rec["transaction"] == "committed" and rec["audit_id"] == prepared["audit_id"]
    assert verify_chain(JsonlAuditSink(tmp_path / "dl.jsonl").read())["ok"]
