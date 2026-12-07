"""Make the input files for the console end-to-end run, from the repository generators.

  - four synthetic monthly collection workbooks (synthetic_data.py). The engine needs three earlier months as a
    baseline, so January to March go in through the API here. April stays for the console upload: it has the
    controlled screening event, so that run has a review case.
  - one synthetic lab printout image (vision.synth) and a sample with the same id, registered through the API
    with the society secretary key, so that a lab result can refer to it

Writes fixtures.json beside the files. Keys are read from the keys file and are never printed.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "api"))

import numpy as np  # noqa: E402

from synthetic_data import generate_synthetic_workbooks  # noqa: E402
from vision.synth.documents import make_lab_result  # noqa: E402

PRINTOUT_SEED = 20261107


def post_json(base: str, path: str, key: str, body: dict) -> dict:
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"X-API-Key": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def upload_run(base: str, key: str, path: Path) -> None:
    """Upload one workbook and wait until the engine has finished it."""
    boundary = "e2eboundary7d1c"
    head = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n").encode()
    body = head + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(base + "/v1/screening-runs", data=body, method="POST", headers={
        "X-API-Key": key, "Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        run_id = json.loads(r.read())["id"]
    for _ in range(300):
        get = urllib.request.Request(f"{base}/v1/screening-runs/{run_id}", headers={"X-API-Key": key})
        with urllib.request.urlopen(get, timeout=30) as r:
            run = json.loads(r.read())
        if run["status"] in ("done", "failed"):
            if run["status"] != "done":
                raise SystemExit(f"baseline run for {path.name} failed: {run.get('error')}")
            return
        time.sleep(0.2)
    raise SystemExit(f"baseline run for {path.name} did not finish")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--keys", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    keys = json.loads(a.keys.read_text())
    a.out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        manifest = generate_synthetic_workbooks(tmp)
        by_month = {m: Path(f) for m, f in zip(manifest["months"], manifest["files"])}
        for month in sorted(by_month)[:-1]:
            upload_run(a.base_url, keys["union_qa"], by_month[month])
        last = by_month[max(by_month)]
        workbook = a.out / last.name
        shutil.copy(last, workbook)

    sample = make_lab_result(np.random.default_rng(PRINTOUT_SEED))
    printout = a.out / "lab_printout.jpg"
    sample.image.save(printout, quality=92)
    sid = sample.truth["sample_id"]
    post_json(a.base_url, "/v1/samples", keys["secretary_001"], {"sample_id": sid, "note": "e2e printout sample"})

    (a.out / "fixtures.json").write_text(json.dumps({
        "workbook": str(workbook), "printout": str(printout), "printout_truth": sample.truth, "sample_id": sid,
    }, indent=1))
    print(f"fixtures ready (baseline runs done): {workbook.name}, {printout.name}, sample {sid}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
