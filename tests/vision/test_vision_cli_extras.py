"""S7: vision CLIs print --help and a friendly message when optional extras (PIL, numpy, cv2) are missing."""

import io
import subprocess
import sys

import pytest

CLIS = [("vision.cli", "vision-extract", ["x.jpg"]), ("vision.eval", "vision-eval", []),
        ("vision.synth.cli", "vision-synth", ["out"]), ("vision.strips.calibrate", "vision-calibrate", ["m.csv"])]

# Runs in a fresh interpreter in which the optional packages cannot be imported at all.
BLOCK = "import sys\nfor n in ('PIL','numpy','cv2','rapidocr_onnxruntime','onnxruntime'):\n    sys.modules[n] = None\n"


def run(code: str):
    return subprocess.run([sys.executable, "-c", BLOCK + code], capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("module,prog,args", CLIS)
def test_help_works_without_optional_extras(module, prog, args):
    r = run(f"import {module} as m, sys\ntry:\n    m.main(['--help'])\nexcept SystemExit as e:\n    sys.exit(e.code)")
    assert r.returncode == 0 and "usage:" in r.stdout and "Traceback" not in r.stderr


@pytest.mark.parametrize("module,prog,args", CLIS)
def test_missing_extras_give_a_friendly_message_and_status_2(module, prog, args, tmp_path):
    argv = [str(tmp_path / a) if a in ("out",) else a for a in args]
    if module == "vision.strips.calibrate":
        (tmp_path / "m.csv").write_text("test,truth,L,a,b\n")
        argv = [str(tmp_path / "m.csv")]
    r = run(f"import {module} as m, sys\nsys.exit(m.main({argv!r}))")
    assert r.returncode == 2, (r.stdout, r.stderr)
    assert "Traceback" not in r.stderr and 'pip install "milk-quality-screening[vision]"' in r.stderr and prog in r.stderr


def test_non_optional_import_errors_are_not_swallowed():
    from vision._cli import friendly

    @friendly("x")
    def main(argv=None):
        raise ImportError("something unrelated", name="not_an_extra")

    with pytest.raises(ImportError):
        main([])


def test_installed_cli_still_runs_with_extras(tmp_path, capsys):
    pytest.importorskip("PIL")
    pytest.importorskip("numpy")
    from vision.synth.cli import main

    assert main([str(tmp_path), "--kind", "receipt", "--condition", "clean", "-n", "1"]) == 0


def test_pixel_guard_refuses_before_decoding_and_downscales_jpegs(monkeypatch):
    PIL = pytest.importorskip("PIL.Image")
    from vision import imageio

    monkeypatch.setattr(imageio, "MAX_PIXELS", 10_000)
    buf = io.BytesIO()
    PIL.new("RGB", (200, 100), "white").save(buf, "PNG")
    with pytest.raises(ValueError, match="too large"):
        imageio.load_image(buf.getvalue())  # 20 000 px > 10 000: refused from the header, pixels never decoded
    monkeypatch.setattr(imageio, "MAX_PIXELS", 24_000_000)
    jpg = io.BytesIO()
    PIL.new("RGB", (1600, 1200), "white").save(jpg, "JPEG")
    out = imageio.load_image(jpg.getvalue(), max_side=400)
    assert max(out.size) <= 800 and out.mode == "RGB"  # decoded at reduced size via draft(), then resized to <= max_side
    assert imageio.MAX_PIXELS < 50_000_000
