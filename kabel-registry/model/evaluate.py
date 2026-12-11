"""Menguji model v0 pada foto sintetis yang tidak dipakai saat latih, siang dan malam dipisah.

Metrik mengikuti asumsi A3 dan metrik uji di Laporan Tahap I:
  - tiang     : tiang utama ditemukan (pusat kotak meleset < 12 px)
  - FAT       : precision, recall, F1 pada IoU >= 0.5
  - label/OCR : label terbaca persis (tanpa memperhitungkan spasi), character error rate,
                dan hasil pencocokan pemilik memakai owner_resolver backend (benar / salah / tidak ditebak)
  - bundel    : galat jumlah bundel per foto (MAE), persentase tepat, persentase meleset <= 1
  - keyakinan : rata-rata keyakinan per jenis objek, siang vs malam

    python model/evaluate.py                 # 240 foto uji, hasil ke model/reports/
    python model/evaluate.py --real foto.jpg # sekalian uji coba pada foto lapangan (tanpa kunci jawaban)
"""
from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import pipeline  # noqa: E402
import synth  # noqa: E402
from app.services.owner_resolver import resolve_owner  # noqa: E402

# alias operator fiktif, sama dengan data contoh di scripts/seed_demo.py
OPERATORS = [
    (1, ["Operator Alfa", "ALFA", "ALFANET"]),
    (2, ["Operator Bravo", "BRAVO", "BRV"]),
    (3, ["Operator Charlie", "CHARLIE", "CHR NET"]),
    (4, ["RT/RW Net Delta", "DELTA", "DLT NET"]),
]
OP_ID = {"Operator Alfa": 1, "Operator Bravo": 2, "Operator Charlie": 3, "RT/RW Net Delta": 4}
COLORS = {"pole": (143, 111, 47), "fat": (160, 79, 122), "bundle": (28, 90, 196), "label": (0, 138, 176)}  # BGR
NAMES = {"pole": "tiang", "fat": "FAT", "bundle": "bundel", "label": "label"}


def compact(t: str | None) -> str:
    return "".join(ch for ch in (t or "").upper() if ch.isalnum())


def levenshtein(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def to_px(d: dict, w: int, h: int) -> tuple:
    return (d["x"] * w, d["y"] * h, (d["x"] + d["w"]) * w, (d["y"] + d["h"]) * h)


def overlay(img: np.ndarray, dets: list[dict], path: Path, scale: float = 1.0):
    out = img.copy()
    h, w = out.shape[:2]
    th = max(1, int(round(2 * scale)))
    for d in dets:
        if d.get("x") is None:
            continue
        x0, y0, x1, y1 = [int(v) for v in to_px(d, w, h)]
        c = COLORS[d["kind"]]
        cv2.rectangle(out, (x0, y0), (x1, y1), c, th)
        txt = f"{NAMES[d['kind']]} {d['confidence']:.2f}" + (f" {d['ocr_text']}" if d.get("ocr_text") else "")
        fs = 0.45 * scale
        (tw, tht), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, fs, max(1, th - 1))
        cv2.rectangle(out, (x0, max(0, y0 - tht - 6)), (x0 + tw + 4, y0), c, -1)
        cv2.putText(out, txt, (x0 + 2, y0 - 4), cv2.FONT_HERSHEY_SIMPLEX, fs, (255, 255, 255), max(1, th - 1), cv2.LINE_AA)
    cv2.imwrite(str(path), out)


def evaluate(n: int, seed0: int, outdir: Path) -> dict:
    analyzer = pipeline.Analyzer()
    rows = []
    examples = {"day": None, "night": None}
    for k in range(n):
        s = seed0 + k
        night = bool(k % 2)
        sc = synth.render(random.Random(s), night=night)
        img = pipeline._resize(cv2.cvtColor(np.asarray(sc.image), cv2.COLOR_RGB2BGR))
        h, w = img.shape[:2]
        res = analyzer.analyze(img, "night" if night else "day")
        dets = res.detections
        r = {"seed": s, "light": "night" if night else "day", "ms": res.timings_ms["total"]}

        gp = sc.of("pole")[0]
        pb = res.pole_box
        r["pole_ok"] = bool(pb and abs((pb[0] + pb[2]) / 2 - (gp.x0 + gp.x1) / 2) < 12)

        gt_fat = [(b.x0, b.y0, b.x1, b.y1) for b in sc.of("fat")]
        pred_fat = [to_px(d, w, h) for d in dets if d["kind"] == "fat"]
        used = set()
        tp = 0
        for p in pred_fat:
            m = next((j for j, g in enumerate(gt_fat) if j not in used and pipeline._iou(p, g) >= 0.5), None)
            if m is not None:
                tp += 1
                used.add(m)
        r.update(fat_tp=tp, fat_fp=len(pred_fat) - tp, fat_fn=len(gt_fat) - tp)

        r["bundle_gt"], r["bundle_pred"] = sc.n_bundles, res.bundle_count or 0

        labs = [d for d in dets if d["kind"] == "label"]
        lab_rows = []
        for g in sc.of("label"):
            gx0, gy0, gx1, gy1 = g.x0, g.y0, g.x1, g.y1
            inside = [d for d in labs if gx0 - 6 <= (d["x"] + d["w"] / 2) * w <= gx1 + 6 and gy0 - 6 <= (d["y"] + d["h"] / 2) * h <= gy1 + 6]
            best = max(inside, key=lambda d: d["confidence"], default=None)
            read = best["ocr_text"] if best else None
            conf = best["confidence"] if best else None
            m = resolve_owner(read, conf, OPERATORS) if read else None
            truth = OP_ID[g.operator]
            owner = "none" if (m is None or m.operator_id is None) else ("correct" if m.operator_id == truth else "wrong")
            gt_c = compact(g.text)
            lab_rows.append({
                "found": best is not None,
                "exact": compact(read) == gt_c,
                "cer": levenshtein(compact(read), gt_c) / max(1, len(gt_c)),
                "owner": owner,
                "conf": conf,
            })
        r["labels"] = lab_rows
        r["label_extra"] = sum(1 for d in labs if not any(
            g.x0 - 6 <= (d["x"] + d["w"] / 2) * w <= g.x1 + 6 and g.y0 - 6 <= (d["y"] + d["h"] / 2) * h <= g.y1 + 6 for g in sc.of("label")))
        r["conf"] = {kind: [d["confidence"] for d in dets if d["kind"] == kind] for kind in ("pole", "fat", "bundle", "label")}
        rows.append(r)

        key = r["light"]
        if examples[key] is None and sc.n_bundles >= 3 and sc.of("label") and sc.of("fat"):
            examples[key] = s
            cv2.imwrite(str(outdir / f"contoh_{key}_asli.jpg"), img)
            overlay(img, dets, outdir / f"contoh_{key}_deteksi.jpg")
            examples[key] = {"seed": s, "bundle_gt": sc.n_bundles, "bundle_pred": res.bundle_count,
                             "labels_gt": [b.text for b in sc.of("label")], "labels_read": [d["ocr_text"] for d in labs]}
    return summarize(rows), rows, examples


def _rate(a, b):
    return round(a / b, 3) if b else None


def summarize(rows: list[dict]) -> dict:
    out = {}
    for light in ("day", "night", "all"):
        rs = [r for r in rows if light == "all" or r["light"] == light]
        tp, fp, fn = (sum(r[k] for r in rs) for k in ("fat_tp", "fat_fp", "fat_fn"))
        p, rc = _rate(tp, tp + fp), _rate(tp, tp + fn)
        errs = [abs(r["bundle_pred"] - r["bundle_gt"]) for r in rs]
        signed = [r["bundle_pred"] - r["bundle_gt"] for r in rs]
        labs = [lr for r in rs for lr in r["labels"]]
        conf = {k: [c for r in rs for c in r["conf"][k]] for k in ("pole", "fat", "bundle", "label")}
        out[light] = {
            "photos": len(rs),
            "pole_found": _rate(sum(r["pole_ok"] for r in rs), len(rs)),
            "fat": {"tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": rc,
                    "f1": round(2 * p * rc / (p + rc), 3) if p and rc else 0.0},
            "bundle": {"mae": round(statistics.mean(errs), 3), "exact": _rate(sum(e == 0 for e in errs), len(errs)),
                       "within1": _rate(sum(e <= 1 for e in errs), len(errs)), "bias": round(statistics.mean(signed), 3),
                       "baseline_mae_const3": round(statistics.mean(abs(3 - r["bundle_gt"]) for r in rs), 3)},
            "label": {"n": len(labs), "found": _rate(sum(x["found"] for x in labs), len(labs)),
                      "exact": _rate(sum(x["exact"] for x in labs), len(labs)),
                      "cer": round(statistics.mean(x["cer"] for x in labs), 3) if labs else None,
                      "owner_correct": _rate(sum(x["owner"] == "correct" for x in labs), len(labs)),
                      "owner_wrong": _rate(sum(x["owner"] == "wrong" for x in labs), len(labs)),
                      "owner_none": _rate(sum(x["owner"] == "none" for x in labs), len(labs)),
                      "extra_reads": sum(r["label_extra"] for r in rs)},
            "confidence": {k: (round(statistics.mean(v), 3) if v else None) for k, v in conf.items()},
            "ms_per_photo": round(statistics.mean(r["ms"] for r in rs), 1),
        }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=240)
    ap.add_argument("--seed", type=int, default=5000)
    ap.add_argument("--out", default=str(HERE / "reports"))
    ap.add_argument("--real", nargs="*", default=[], help="foto lapangan untuk uji coba kualitatif")
    args = ap.parse_args()
    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    summary, rows, examples = evaluate(args.n, args.seed, outdir)
    analyzer = pipeline.Analyzer()
    real = []
    for i, path in enumerate(args.real):
        img = cv2.imread(path)
        res = analyzer.analyze(img)
        small = pipeline._resize(img)
        overlay(small, res.detections, outdir / f"lapangan_{i + 1}_deteksi.jpg")
        cv2.imwrite(str(outdir / f"lapangan_{i + 1}_asli.jpg"), small)
        real.append({"file": Path(path).name, "bundle_count": res.bundle_count, "detections": res.detections, "ms": res.timings_ms})

    report = {"model_version": analyzer.version, "test_photos": args.n, "test_seeds": f"{args.seed}-{args.seed + args.n - 1}",
              "summary": summary, "examples": examples, "field_photos": real, "seconds": round(time.time() - t0, 1)}
    (outdir / "eval_v0.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    (outdir / "eval_v0_rows.json").write_text(json.dumps(rows), encoding="utf-8")
    s = summary
    print(f"Model {analyzer.version}, {args.n} foto uji ({report['seconds']} s)")
    for light in ("day", "night", "all"):
        x = s[light]
        print(f"[{light:5}] tiang {x['pole_found']:.0%} | FAT P {x['fat']['precision']} R {x['fat']['recall']} F1 {x['fat']['f1']} | "
              f"bundel MAE {x['bundle']['mae']} tepat {x['bundle']['exact']:.0%} (+-1: {x['bundle']['within1']:.0%}) | "
              f"label terbaca {x['label']['exact']} CER {x['label']['cer']} pemilik benar {x['label']['owner_correct']} salah {x['label']['owner_wrong']} | "
              f"{x['ms_per_photo']} ms")
    for r in real:
        print("lapangan:", r["file"], "bundel", r["bundle_count"], [(d["kind"], d["confidence"], d["ocr_text"]) for d in r["detections"]])


if __name__ == "__main__":
    main()
