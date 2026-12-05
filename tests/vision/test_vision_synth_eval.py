import json

import numpy as np
import pytest

from vision import eval as ev
from vision.backends import FakeBackend
from vision.synth import documents as D
from vision.synth.dataset import ALL_CONDITIONS, generate
from vision.types import OCRLine


def test_levenshtein_and_cer():
    assert ev.levenshtein("kitten", "sitting") == 3 and ev.levenshtein("", "abc") == 3 and ev.levenshtein("same", "same") == 0
    lines = [OCRLine("FAT 4.2", (0, 0, 10, 10), 0.9), OCRLine("SNF 8.6", (0, 20, 10, 30), 0.9)]
    assert ev.cer(lines, ["FAT 4.2", "SNF 8.6"]) == (0, 12)
    assert ev.cer(lines, ["FAT 4.3", "SNF 8.6"]) == (1, 12)  # case and spaces are ignored


def test_tally_separates_wrong_flagged_from_silently_wrong():
    from vision.fields import Field

    t = ev.Tally()
    t.add(4.2, Field("a", 4.2, "4.2", 0.9, "ok"))
    t.add(4.2, Field("a", 4.3, "4.3", 0.4, "review"))  # wrong but flagged
    t.add(4.2, Field("a", 4.3, "4.3", 0.9, "ok"))  # wrong and NOT flagged: the dangerous case
    t.add(4.2, None)  # missing
    row = t.row()
    assert row["fields"] == 4 and row["accuracy"] == 0.25 and row["silent_error_rate"] == 0.25
    assert row["missing_rate"] == 0.25 and row["wrong_flagged_share"] == pytest.approx(2 / 3, abs=1e-3)


@pytest.mark.parametrize("kind", ["receipt", "register", "lab_result", "label", "strip"])
def test_generator_is_deterministic_and_has_ground_truth(kind):
    pytest.importorskip("zxingcpp") if kind == "label" else None
    a = next(generate(kind, "field", 1, seed=3))
    b = next(generate(kind, "field", 1, seed=3))
    c = next(generate(kind, "field", 1, seed=4))
    assert a.truth == b.truth and a.truth != c.truth
    assert np.array_equal(np.asarray(a.image), np.asarray(b.image))
    assert a.meta["condition"] == "field" and a.image.mode == "RGB" and a.image.width > 100


def test_ground_truth_is_self_consistent():
    r = D.make_receipt(np.random.default_rng(1), "slip").truth
    assert r["amount_inr"] == pytest.approx(r["quantity_l"] * r["rate_inr_per_l"], abs=0.01)
    assert 2 <= r["fat_pct"] <= 10 and 7 <= r["snf_pct"] <= 10.5 and 20 <= r["clr"] <= 35
    reg = D.make_register(np.random.default_rng(2)).truth
    assert len({x["farmer_id"] for x in reg["rows"]}) == len(reg["rows"])


def test_all_declared_conditions_render():
    for name in ALL_CONDITIONS:
        s = next(generate("receipt", name, 1, seed=0))
        assert s.image.size[0] > 0, name


def test_eval_docs_with_a_stub_backend_scores_fields():
    # The stub always says the same slip; against random truths accuracy must be low but the metrics must be well formed.
    be = FakeBackend(["FARMER ID: 0001", "QTY(L): 5.00", "FAT %: 4.0", "SNF %: 8.0", "CLR: 28.0"])
    out = ev.eval_docs(be, ["receipt"], ["clean"], 3, 0)["receipt/clean"]
    assert out["fields"] == 27 and 0 <= out["accuracy"] <= 0.5 and out["cer"] is not None
    assert out["missing_rate"] > 0.3  # date/shift/rate/amount are missing from the stub's text


def test_eval_strips_reports_false_calls_and_unclear(tmp_path):
    pytest.importorskip("cv2")
    out = ev.eval_strips("demo_panel6", ["clean", "blur_heavy"], 2, 0, borderline_share=0.0)
    assert out["strip/clean"]["accuracy"] == 1.0 and out["strip/clean"]["false_call_rate"] == 0.0
    assert out["strip/blur_heavy"]["unclear_rate"] == 1.0 and out["strip/blur_heavy"]["false_call_rate"] == 0.0


def test_vision_eval_cli_writes_json_and_states_the_synthetic_caveat(tmp_path, capsys):
    pytest.importorskip("cv2")
    p = tmp_path / "o.json"
    rc = ev.main(["--suite", "strips", "--strip-condition", "clean", "-n", "1", "--json", str(p)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "SYNTHETIC" in out and "do NOT validate real-world accuracy".lower() in out.lower()
    j = json.loads(p.read_text())
    assert j["strips"]["calibrated"] is False and "strip/clean" in j["strips"]["results"]
