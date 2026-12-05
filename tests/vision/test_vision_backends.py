import os

import numpy as np
import pytest
from PIL import Image

from vision.backends import BACKENDS, FakeBackend, FallbackBackend, get_backend
from vision.backends.mirage import MirageBackend
from vision.backends.rapidocr import RapidOCRBackend
from vision.imageio import load_image


class FakeMirage:
    """Mimics cactus.Mirage.describe(): boxes on a 0..1000 scale, line-level strings, detection scores."""

    def __init__(self, text=None, pages=None):
        self.text, self.pages, self.calls = text or [], pages, []

    def describe(self, image, **opts):
        self.calls.append((image.size, opts))
        if self.pages is not None:
            return {"text": self.pages[min(len(self.calls) - 1, len(self.pages) - 1)]}
        return {"text": self.text}

    def extract(self, image, form, **kw):
        return {"form": {k: {"value": v["enum"][0]} for k, v in form.items()}}


def t(s, x0, y0, x1, y1, score=0.7):
    return {"string": s, "bbox": [x0, y0, x1, y1], "score": score}


def test_mirage_backend_scales_thousandths_to_pixels_and_asks_for_text_only():
    fake = FakeMirage([t("FAT %: 4.2", 100, 500, 600, 540, 0.66), t("TOP", 0, 0, 500, 40), t("", 0, 0, 1, 1)])
    out = MirageBackend(model=fake).read(Image.new("RGB", (400, 200), "white"))
    assert [ln.text for ln in out.lines] == ["TOP", "FAT %: 4.2"]  # reading order, empty strings dropped
    fat = out.lines[1]
    assert fat.bbox == pytest.approx((40.0, 100.0, 240.0, 108.0)) and fat.confidence == 0.66
    assert out.backend == "mirage" and out.meta["scripts"] == "Latin only" and out.meta["banded"] is False
    size, opts = fake.calls[0]
    assert opts["sections"] == ["text"] and opts["fields"] == ["bbox", "score"]


def test_mirage_backend_rereads_a_full_page_in_overlapping_bands():
    full = [t(f"{i}", 10, 30 * i, 100, 30 * i + 25) for i in range(32)]  # hits the ~32-region cap
    band = [t("284", 100, 500, 200, 540)]
    fake = FakeMirage(pages=[full, band])
    be = MirageBackend(model=fake)
    out = be.read(Image.new("RGB", (800, 900), "white"))
    assert out.meta["banded"] is True and len(fake.calls) > 2  # 1 full pass + several bands
    assert fake.calls[1][0][1] <= 0.3 * 800 + 1  # band height
    assert MirageBackend(model=FakeMirage(pages=[full]), band=False).read(Image.new("RGB", (800, 900))).meta["banded"] is False


def test_mirage_backend_disables_telemetry_by_default(monkeypatch):
    monkeypatch.delenv("CACTUS_TELEMETRY", raising=False)
    MirageBackend(model=FakeMirage())
    assert os.environ["CACTUS_TELEMETRY"] == "0"
    monkeypatch.setenv("CACTUS_TELEMETRY", "1")
    MirageBackend(model=FakeMirage())  # an explicit user choice is respected
    assert os.environ["CACTUS_TELEMETRY"] == "1"


def test_mirage_classify_uses_the_form_head():
    form = MirageBackend(model=FakeMirage()).classify(Image.new("RGB", (50, 50)), ["receipt", "register"])
    assert form == {"document": {"value": "receipt"}}


def test_rapidocr_backend_converts_quads_to_boxes_with_an_injected_engine():
    class Eng:
        def __call__(self, arr):
            assert arr.shape == (40, 80, 3)
            return [[[[10, 20], [60, 21], [59, 30], [9, 29]], "FAT 4.2", "0.91"],
                    [[[5, 2], [50, 2], [50, 12], [5, 12]], "TOP", 0.8]], [0.1, 0.0, 0.1]

    out = RapidOCRBackend(engine=Eng()).read(Image.new("RGB", (80, 40)))
    assert [ln.text for ln in out.lines] == ["TOP", "FAT 4.2"]
    assert out.lines[1].bbox == (9, 20, 60, 30) and out.lines[1].confidence == pytest.approx(0.91)


def test_fallback_backend_degrades_on_error_or_empty_result():
    class Broken:
        name = "mirage"

        def read(self, image):
            raise RuntimeError("engine failed to load")

    good = FakeBackend(["FAT 4.2"])
    out = FallbackBackend(Broken(), good).read(b"x")
    assert [ln.text for ln in out.lines] == ["FAT 4.2"] and "engine failed" in out.meta["fallback_reason"]
    assert out.meta["fallback_from"] == "mirage"
    empty = FakeBackend([])
    assert FallbackBackend(empty, good).read(b"x").meta["fallback_from"] == "fake"
    first = FakeBackend(["A"])
    assert "fallback_from" not in FallbackBackend(first, good).read(b"x").meta and good.calls == 2


def test_get_backend_registry():
    assert set(BACKENDS) == {"rapidocr", "mirage", "fake"}
    assert isinstance(get_backend("fake", texts=["a"]), FakeBackend)
    assert isinstance(get_backend("RapidOCR"), RapidOCRBackend)
    with pytest.raises(ValueError):
        get_backend("tesseract")


def test_load_image_accepts_bytes_arrays_and_bounds_size(tmp_path):
    import io

    buf = io.BytesIO()
    Image.new("RGB", (30, 20), "red").save(buf, "PNG")
    assert load_image(buf.getvalue()).size == (30, 20)
    assert load_image(np.zeros((20, 30, 3), np.uint8)).size == (30, 20)
    assert max(load_image(Image.new("RGB", (300, 100)), max_side=60).size) == 60
    p = tmp_path / "x.png"
    Image.new("L", (5, 5)).save(p)
    assert load_image(p).mode == "RGB"
    with pytest.raises(ValueError):
        load_image(Image.new("RGB", (8000, 8000)))


# ------------------------------------------------ the real models (fast CPU fallback; Mirage only on request)
def _slip():
    from vision.synth.documents import make_receipt

    return make_receipt(np.random.default_rng(7), style="slip")


def test_rapidocr_really_reads_a_synthetic_slip():
    pytest.importorskip("rapidocr_onnxruntime")
    from vision import extract_document

    s = _slip()
    res = extract_document(s.image, "receipt", RapidOCRBackend())
    assert res.fields["farmer_id"].value == s.truth["farmer_id"]
    assert res.fields["quantity_l"].value == s.truth["quantity_l"] and res.fields["fat_pct"].value == s.truth["fat_pct"]
    assert res.ocr_latency_ms > 0


@pytest.mark.skipif(os.environ.get("VISION_TEST_MIRAGE") != "1", reason="set VISION_TEST_MIRAGE=1 (downloads ~22 MB + engine)")
def test_mirage_really_reads_a_synthetic_slip():
    pytest.importorskip("cactus")
    from vision import extract_document

    s = _slip()
    res = extract_document(s.image, "receipt", MirageBackend())
    assert res.fields["farmer_id"].value == s.truth["farmer_id"] and res.fields["amount_inr"].value == s.truth["amount_inr"]
