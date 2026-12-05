import numpy as np
import pytest

from vision.strips.color import delta_e2000, lab_to_rgb, rgb_to_lab


def test_known_srgb_to_lab_values():
    assert rgb_to_lab(np.array([255, 255, 255])) == pytest.approx([100, 0, 0], abs=0.05)
    assert rgb_to_lab(np.array([0, 0, 0])) == pytest.approx([0, 0, 0], abs=0.05)
    assert rgb_to_lab(np.array([255, 0, 0])) == pytest.approx([53.24, 80.09, 67.20], abs=0.1)
    assert rgb_to_lab(np.array([0, 0, 255])) == pytest.approx([32.30, 79.19, -107.86], abs=0.2)


def test_lab_rgb_roundtrip():
    rgb = np.array([[200, 100, 50], [12, 240, 120], [128, 128, 128]], float)
    assert lab_to_rgb(rgb_to_lab(rgb)) == pytest.approx(rgb, abs=0.6)


@pytest.mark.parametrize("a,b,expect", [  # Sharma, Wu, Dalal (2005) test data
    ((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485), 2.0425),
    ((50.0, 3.1571, -77.2803), (50.0, 0.0, -82.7485), 2.8615),
    ((50.0, 2.5, 0.0), (73.0, 25.0, -18.0), 27.1492),
    ((50.0, 2.5, 0.0), (50.0, 0.0, -2.5), 4.3065),
    ((50.0, 2.5, 0.0), (61.0, -5.0, 29.0), 22.8977),
    ((50.0, 2.5, 0.0), (56.0, -27.0, -3.0), 31.9030),
    ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
])
def test_ciede2000_matches_published_reference_pairs(a, b, expect):
    assert float(delta_e2000(a, b)) == pytest.approx(expect, abs=1e-3)
    assert float(delta_e2000(b, a)) == pytest.approx(expect, abs=1e-3)  # symmetric


def test_delta_e_broadcasts_and_is_zero_for_identical_colours():
    lab = np.array([[50, 10, 10], [60, -5, 20]], float)
    assert delta_e2000(lab, lab) == pytest.approx([0, 0])
    assert delta_e2000(lab, np.array([50, 10, 10])).shape == (2,)


def test_calibration_recovers_references_and_reports_unclear_cost(tmp_path, capsys):
    import csv
    import json

    from vision.strips.calibrate import fit_test, main

    rng = np.random.default_rng(0)
    neg_c, pos_c = np.array([85.0, -8, 12]), np.array([62.0, -30, -28])
    rows = [{"truth": "negative", "L": a, "a": b, "b": c} for a, b, c in neg_c + rng.normal(0, 2.0, (40, 3))]
    rows += [{"truth": "positive", "L": a, "a": b, "b": c} for a, b, c in pos_c + rng.normal(0, 2.0, (40, 3))]
    fit = fit_test(rows)
    assert fit["negative"] == pytest.approx(list(neg_c), abs=1.5) and fit["positive"] == pytest.approx(list(pos_c), abs=1.5)
    assert fit["_fit"]["calibration_wrong_calls"] == 0 and fit["_fit"]["separation_dE2000"] > 20
    with pytest.raises(ValueError):
        fit_test([r for r in rows if r["truth"] == "negative"])
    p = tmp_path / "m.csv"
    with open(p, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["test", "truth", "L", "a", "b"])
        for r in rows[:5] + rows[40:45]:
            w.writerow(["urea", r["truth"], r["L"], r["a"], r["b"]])
        w.writerow(["urea", "invalid", 0, 0, 0])  # not a lab call: ignored
    assert main([str(p)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["tests"]["urea"]["_fit"]["n_negative"] == 5 and any("only 5" in x for x in out["warnings"])
