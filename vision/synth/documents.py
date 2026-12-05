"""Render synthetic receipt slips, register pages, lab printouts and sample labels with ground truth."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from .common import draw_text_jitter, font, paper


@dataclass
class Sample:
    image: Image.Image
    truth: dict
    doc_type: str
    meta: dict = field(default_factory=dict)  # includes "text_lines": what was rendered, for character error rate


def _ddmmyyyy(d: date, rng) -> str:
    return rng.choice([f"{d:%d/%m/%Y}", f"{d:%d-%m-%Y}", f"{d:%d.%m.%Y}"])


def make_receipt(rng: np.random.Generator, style: str | None = None, today: date | None = None) -> Sample:
    today = today or date(2026, 11, 20)
    style = style or str(rng.choice(["slip", "slip", "screen"]))
    fat = round(float(rng.uniform(3.0, 8.0)), 1)
    snf = round(float(rng.uniform(7.9, 9.5)), 1)
    qty = round(float(rng.uniform(2.0, 38.0)), 1)
    rate = round(float(18 + fat * 4.2 + (snf - 8.5) * 2.5), 2)
    truth = {"farmer_id": f"{int(rng.integers(1, 9999)):04d}", "date": (today - timedelta(days=int(rng.integers(0, 40)))).isoformat(),
             "shift": str(rng.choice(["AM", "PM"])), "quantity_l": qty, "fat_pct": fat, "snf_pct": snf,
             "clr": round(float(rng.uniform(25.0, 32.0)), 1), "rate_inr_per_l": rate, "amount_inr": round(qty * rate, 2)}
    d = date.fromisoformat(truth["date"])
    sh = "M" if truth["shift"] == "AM" else "E"
    soc = str(rng.choice(["DEMO DUDH SAHKARI MANDALI", "SAMPLE MILK PRODUCER SOCIETY"]))
    if style == "slip":
        lines = [soc, f"DATE: {_ddmmyyyy(d, rng)}   SHIFT: {sh}", f"FARMER ID: {truth['farmer_id']}",
                 f"QTY(L): {qty:.2f}", f"FAT %: {fat:.1f}", f"SNF %: {snf:.2f}", f"CLR: {truth['clr']:.1f}",
                 f"RATE: {rate:.2f}", f"AMOUNT: {truth['amount_inr']:.2f}", "THANK YOU"]
        fnt = font("mono", 26)
        w, h = 560, 70 + 44 * len(lines)
        img = paper((w, h), rng, (246, 246, 240))
        dr = ImageDraw.Draw(img)
        for i, line in enumerate(lines):
            dr.text((24, 28 + 44 * i), line, font=fnt, fill=(25, 25, 25))
    else:  # LED/LCD-style screen: light text on dark, two fields per row
        rows = [f"DATE {_ddmmyyyy(d, rng)}  SHIFT {sh}", f"CODE {truth['farmer_id']}  QTY {qty:.2f}",
                f"FAT {fat:.1f}  SNF {snf:.2f}", f"CLR {truth['clr']:.1f}  RATE {rate:.2f}", f"AMOUNT {truth['amount_inr']:.2f}"]
        fnt = font("monobold", 34)
        w, h = 660, 40 + 62 * len(rows)
        img = Image.new("RGB", (w, h), (12, 18, 14))
        dr = ImageDraw.Draw(img)
        for i, line in enumerate(rows):
            dr.text((28, 24 + 62 * i), line, font=fnt, fill=(120, 255, 150))
    return Sample(img, truth, "receipt", {"style": style, "text_lines": lines if style == "slip" else rows})


def make_register(rng: np.random.Generator, n_rows: int | None = None, handwriting_like: bool = True,
                  today: date | None = None) -> Sample:
    today = today or date(2026, 11, 20)
    n_rows = n_rows or int(rng.integers(8, 14))
    d = today - timedelta(days=int(rng.integers(0, 40)))
    shift = str(rng.choice(["AM", "PM"]))
    ids = rng.choice(np.arange(1, 400), size=n_rows, replace=False)
    rows = [{"farmer_id": f"{int(i):03d}", "quantity_l": round(float(rng.uniform(1.5, 30)), 1),
             "fat_pct": round(float(rng.uniform(3.2, 7.8)), 1), "snf_pct": round(float(rng.uniform(8.0, 9.4)), 1)} for i in ids]
    w, h = 820, 190 + 58 * n_rows
    img = paper((w, h), rng, (252, 250, 244))
    dr = ImageDraw.Draw(img)
    for i in range(n_rows + 1):  # ruled lines
        y = 170 + 58 * i
        dr.line([(30, y), (w - 30, y)], fill=(170, 190, 215), width=2)
    head = font("sansbold", 26)
    dr.text((30, 22), "SOCIETY COLLECTION REGISTER", font=head, fill=(20, 20, 20))
    dr.text((30, 62), f"DATE: {d:%d/%m/%Y}   SHIFT: {'MORNING' if shift == 'AM' else 'EVENING'}", font=font("sans", 24), fill=(20, 20, 20))
    cols = [60, 190, 400, 560, 700]
    for x, name in zip(cols, ["SR", "FARMER ID", "QTY (L)", "FAT", "SNF"]):
        dr.text((x, 120), name, font=font("sansbold", 24), fill=(20, 20, 20))
    body = font("italic" if handwriting_like else "sans", 30)
    ink = (20, 30, 120) if handwriting_like else (20, 20, 20)
    for i, r in enumerate(rows):
        y = 180 + 58 * i
        vals = [str(i + 1), r["farmer_id"], f"{r['quantity_l']:.1f}", f"{r['fat_pct']:.1f}", f"{r['snf_pct']:.1f}"]
        for x, v in zip(cols, vals):
            if handwriting_like:
                draw_text_jitter(dr, (x + 8, y), v, body, ink, rng, 2.5)
            else:
                dr.text((x + 8, y), v, font=body, fill=ink)
    text_lines = ["SOCIETY COLLECTION REGISTER", f"DATE: {d:%d/%m/%Y} SHIFT: {'MORNING' if shift == 'AM' else 'EVENING'}",
                  "SR FARMER ID QTY (L) FAT SNF"] + [
        f"{i + 1} {r['farmer_id']} {r['quantity_l']:.1f} {r['fat_pct']:.1f} {r['snf_pct']:.1f}" for i, r in enumerate(rows)]
    return Sample(img, {"date": d.isoformat(), "shift": shift, "rows": rows}, "register",
                  {"handwriting_like": handwriting_like, "text_lines": text_lines})


_TESTS = [("Urea", "mg/100mL", "Colorimetric (DMAB)", (8, 60)), ("Anionic detergent", "mg/L", "Methylene blue", (0, 5)),
          ("Added water (freezing point)", "%", "Cryoscope", (0, 12)), ("Sucrose", "g/100mL", "Resorcinol", (0, 2.5)),
          ("Starch", None, "Iodine test (qualitative)", None), ("Neutraliser", None, "Rosolic acid (qualitative)", None)]


def make_lab_result(rng: np.random.Generator, today: date | None = None) -> Sample:
    today = today or date(2026, 11, 20)
    d = today - timedelta(days=int(rng.integers(0, 30)))
    sid = f"S-{int(rng.integers(1, 501)):04d}"
    tests = []
    for name, unit, method, rng_ in _TESTS[: int(rng.integers(4, 7))]:
        if rng_:
            val: Any = round(float(rng.uniform(*rng_)), 1)
        else:
            val = str(rng.choice(["Negative", "Positive"])).lower()
        tests.append({"test": name, "result": val, "unit": unit, "method": method})
    w, h = 900, 200 + 56 * len(tests)
    img = paper((w, h), rng, (255, 255, 255))
    dr = ImageDraw.Draw(img)
    dr.text((30, 20), "DEMO ACCREDITED LABORATORY - TEST REPORT", font=font("sansbold", 26), fill=(10, 10, 10))
    dr.text((30, 62), f"Sample ID: {sid}", font=font("sans", 24), fill=(10, 10, 10))
    dr.text((30, 96), f"Reported date: {d:%d/%m/%Y}", font=font("sans", 24), fill=(10, 10, 10))
    fnt = font("sans", 23)
    text_lines = ["DEMO ACCREDITED LABORATORY - TEST REPORT", f"Sample ID: {sid}", f"Reported date: {d:%d/%m/%Y}"]
    for i, t in enumerate(tests):
        y = 160 + 56 * i
        res = f"{t['result']:g}" if isinstance(t["result"], float) else t["result"].capitalize()
        text = " ".join(f"{t['test']}   {res}   {t['unit'] or ''}   {t['method']}".split())
        dr.text((30, y), text, font=fnt, fill=(10, 10, 10))
        text_lines.append(text)
    return Sample(img, {"sample_id": sid, "date": d.isoformat(), "rows": tests}, "lab_result", {"text_lines": text_lines})


def make_label(rng: np.random.Generator, kind: str | None = None) -> Sample:
    import zxingcpp

    kind = kind or str(rng.choice(["code128", "qr"]))
    sid = f"S-{int(rng.integers(1, 501)):04d}"
    fmt = zxingcpp.BarcodeFormat.Code128 if kind == "code128" else zxingcpp.BarcodeFormat.QRCode
    code = Image.fromarray(np.array(zxingcpp.write_barcode_to_image(zxingcpp.create_barcode(sid, fmt),
                                                                    scale=3 if kind == "code128" else 5))).convert("RGB")
    w, h = 460, 120 + code.height + 40
    img = paper((w, h), rng, (252, 252, 252))
    dr = ImageDraw.Draw(img)
    dr.text((20, 14), "NOT FOR CONSUMPTION (STUDY SAMPLE)", font=font("sans", 18), fill=(150, 20, 20))
    dr.text((20, 48), sid, font=font("monobold", 44), fill=(10, 10, 10))
    img.paste(code, (20, 112))
    return Sample(img, {"sample_id": sid}, "label", {"code": kind, "text_lines": ["NOT FOR CONSUMPTION (STUDY SAMPLE)", sid]})
