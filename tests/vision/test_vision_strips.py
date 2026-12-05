"""Strip reader on synthetic photos. Synthetic images prove the pipeline, not real-kit accuracy."""
import json

import numpy as np
import pytest

pytest.importorskip("cv2")
from PIL import Image  # noqa: E402

from vision.strips import load_kit, read_strip  # noqa: E402
from vision.strips.kit import KITS_DIR, Kit  # noqa: E402
from vision.synth import common as C  # noqa: E402
from vision.synth import strips as S  # noqa: E402

KIT = load_kit("demo_panel6")
ALL = {**C.CONDITIONS, **S.STRIP_CONDITIONS}


def photo(seed, cond="clean", labels=None, kit=KIT, analyte=None, **kw):
    rng = np.random.default_rng(seed)
    c = ALL[cond]
    s = S.make_strip(rng, kit, analyte=analyte, labels=labels, with_card=not c.get("no_card"), bg=c.get("bg", "grey"), **kw)
    geo = {k: v for k, v in c.items() if k not in ("no_card", "bg")}
    return (C.degrade(s.image, geo, rng) if geo else s.image), s


def test_every_test_is_read_correctly_on_clean_photos():
    for seed in range(4):
        img, s = photo(seed)
        r = read_strip(img, KIT)
        assert r.status == "read" and r.quality.white_balance == "card" and r.quality.problems == []
        for test, label in s.truth["tests"].items():
            z = r.result_for(test)
            assert z.result == label, (seed, test, label, z.to_dict())
            assert z.confidence > 0.5 and z.reasons == []


@pytest.mark.parametrize("cond", ["rotate", "perspective", "noise", "dim", "jpeg", "no_card", "colorcast", "colorcast_no_card"])
def test_geometry_noise_and_lighting_do_not_cause_confident_wrong_answers(cond):
    wrong = clear = 0
    for seed in range(6):
        img, s = photo(10 + seed, cond)
        r = read_strip(img, KIT)
        for test, label in s.truth["tests"].items():
            z = r.result_for(test)
            got = z.result if z else "unclear"
            wrong += got not in (label, "unclear")
            clear += got == label
    assert wrong == 0 and clear >= 18


@pytest.mark.parametrize("cond,reason", [("blur_heavy", "blurry"), ("lowlight", "underexposed")])
def test_bad_photos_give_unclear_with_a_reason_not_a_guess(cond, reason):
    img, s = photo(21, cond)
    r = read_strip(img, KIT)
    assert r.status == "read"
    assert all(z.result == "unclear" and any(reason in x for x in z.reasons) for z in r.zones)
    assert any(reason in p for p in r.quality.problems)


def test_overexposed_or_glared_photo_is_unclear_or_not_found():
    img, s = photo(22, "overexposed")
    r = read_strip(img, KIT)
    assert r.status == "strip_not_found" or all(z.result == "unclear" for z in r.zones)


def test_in_between_colours_are_unclear():
    labels = {t: "borderline" for t in KIT.tests}
    unclear = total = 0
    for seed in range(5):
        img, s = photo(30 + seed, labels=labels)
        r = read_strip(img, KIT)
        for z in r.zones:
            total += 1
            unclear += z.result == "unclear"
    assert unclear / total >= 0.7


def test_blank_image_is_strip_not_found_not_an_error():
    r = read_strip(Image.new("RGB", (800, 600), (140, 140, 140)), KIT)
    assert r.status == "strip_not_found" and r.zones == [] and r.notes
    assert r.to_dict()["requires_confirmation"] is True


def test_output_carries_calibration_warning_and_disclaimer():
    img, _ = photo(1)
    d = read_strip(img, KIT).to_dict()
    assert d["calibrated"] is False and any("NOT calibrated" in n for n in d["notes"])
    assert "accredited laboratory" in d["disclaimer"] and "calibrated against the lab" in d["disclaimer"]
    assert set(d["tests"][0]) >= {"test", "result", "confidence", "lab", "delta_e_negative", "delta_e_positive", "reasons"}


def test_reference_card_corrects_a_colour_cast():
    errs = {True: [], False: []}
    ref = {"positive": KIT.tests["starch"].positive, "negative": KIT.tests["starch"].negative}
    for seed in range(5):
        for with_card in (True, False):
            rng = np.random.default_rng(40 + seed)
            s = S.make_strip(rng, KIT, labels={t: "positive" for t in KIT.tests}, with_card=with_card)
            img = C.degrade(s.image, {"cast": 0.18}, np.random.default_rng(40 + seed))
            z = read_strip(img, KIT).result_for("starch")
            errs[with_card].append(float(np.linalg.norm(np.array(z.lab) - ref["positive"])))
    assert np.mean(errs[True]) < np.mean(errs[False])


def test_single_pad_kit_needs_analyte_and_checks_the_control_zone():
    kit = load_kit("demo_single")
    img, s = photo(50, kit=kit, analyte="urea", labels={"urea": "positive"})
    r = read_strip(img, kit, analyte="urea")
    assert r.control["valid"] is True and r.result_for("urea").result == "positive"
    with pytest.raises(ValueError):
        read_strip(img, kit)
    bad, _ = photo(51, kit=kit, analyte="urea", labels={"urea": "positive"}, control_ok=False)
    rb = read_strip(bad, kit, analyte="urea")
    assert rb.control["valid"] is False and rb.result_for("urea").result == "unclear"
    assert any("control_zone_failed" in x for x in rb.result_for("urea").reasons)


def test_kit_profiles_load_validate_and_flag_uncalibrated(tmp_path):
    for p in KITS_DIR.glob("*.json"):
        k = load_kit(p.stem)
        assert isinstance(k, Kit) and k.calibrated is False and "PLACEHOLDER" in k.description.upper()
        assert set(k.tests) == {"urea", "detergent", "starch", "sugar", "neutraliser", "salt"}
    bad = json.loads((KITS_DIR / "demo_panel6.json").read_text())
    bad["zones"][0]["pos"] = 1.5
    f = tmp_path / "bad.json"
    f.write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        load_kit(f)
    with pytest.raises(FileNotFoundError):
        load_kit("no-such-kit")


def test_thresholds_are_configurable_per_kit():
    img, _ = photo(60, "blur")
    strict = load_kit("demo_panel6")
    strict.thresholds["sharpness_min"] = 0.5
    lax = load_kit("demo_panel6")
    lax.thresholds["sharpness_min"] = 0.0
    assert all(z.result == "unclear" for z in read_strip(img, strict).zones)
    assert any(z.result != "unclear" for z in read_strip(img, lax).zones)
