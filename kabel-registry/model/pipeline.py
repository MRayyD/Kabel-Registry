"""Model CV/OCR v0 untuk Registri Kabel Udara.

Satu foto tiang masuk, keluar daftar deteksi dengan format yang sama persis dengan
`DetectionIn` di backend (kind, confidence, x, y, w, h ternormalisasi 0..1, ocr_text).

Model ini hibrida, sengaja dibuat ringan supaya jalan di laptop tanpa GPU:
  - tiang   : garis vertikal panjang berpasangan (Canny + Hough), tanpa pelatihan
  - bundel  : peta garis tipis (black-hat/top-hat + bukaan berarah), dipindai di beberapa kolom
              di kiri-kanan tiang, lalu helai yang rapat dikelompokkan jadi bundel.
              Ambang dan jarak kelompok dikalibrasi dari data latih (train.py)
  - FAT     : usulan kotak (kontur + MSER), lalu gradient boosting 150 pohon kecil yang dilatih (train.py)
  - label   : RapidOCR (PP-OCRv3, ONNX, model terlatih bawaan paket) untuk deteksi dan baca teks

Hasilnya hanya MASUKAN. Backend tidak pernah menghitung deteksi sebagai bukti, dan pemilik
bundel tetap dicocokkan oleh backend (owner_resolver) dengan ambang keyakinan.
"""
from __future__ import annotations

import json
import math
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

MODEL_NAME = "kr-cv"
WEIGHTS = Path(__file__).resolve().parent / "weights" / "model_v0.json"
WORK_W = 960  # foto diperkecil ke lebar ini sebelum dianalisis

DEFAULT_PARAMS = {
    "version": "0.1",
    "ridge_kernel": 9,
    "line_len": 25,
    "ridge_thresh": 16.0,
    "bundle_gap": 9,
    "max_run": 18,
    "scan_offsets": [-250, -200, -150, -110, 110, 150, 200, 250],
    "fat": None,  # diisi train.py: gradient boosting {"init", "lr", "trees", "threshold"}
}


@dataclass
class Result:
    detections: list[dict]
    bundle_count: int | None
    pole_box: tuple[int, int, int, int] | None
    timings_ms: dict = field(default_factory=dict)
    debug: dict = field(default_factory=dict)


def load_params(path: Path | str | None = None) -> dict:
    p = Path(path) if path else WEIGHTS
    params = dict(DEFAULT_PARAMS)
    if p.exists():
        params.update(json.loads(p.read_text(encoding="utf-8")))
    return params


def model_version(params: dict) -> str:
    return f"{MODEL_NAME}-{params.get('version', '0.1')}"


# ---------------------------------------------------------------- utilitas
def _iou(a, b) -> float:
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    if inter <= 0:
        return 0.0
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)


def _nms(boxes: list[tuple], scores: list[float], thr: float = 0.3) -> list[int]:
    order = sorted(range(len(boxes)), key=lambda i: -scores[i])
    keep: list[int] = []
    for i in order:
        if all(_iou(boxes[i], boxes[j]) < thr for j in keep):
            keep.append(i)
    return keep


def _det(kind: str, box, conf: float, w: int, h: int, text: str | None = None) -> dict:
    x0, y0, x1, y1 = [float(v) for v in box]
    x0, y0 = max(0.0, x0), max(0.0, y0)
    x1, y1 = min(float(w), x1), min(float(h), y1)
    return {
        "kind": kind,
        "confidence": round(float(min(1.0, max(0.0, conf))), 3),
        "x": round(x0 / w, 4),
        "y": round(y0 / h, 4),
        "w": round(max(0.0, x1 - x0) / w, 4),
        "h": round(max(0.0, y1 - y0) / h, 4),
        "ocr_text": text,
    }


def load_image(data: bytes) -> np.ndarray:
    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Berkas bukan gambar yang bisa dibaca.")
    return img


def _resize(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    if w == WORK_W:
        return img
    s = WORK_W / w
    return cv2.resize(img, (WORK_W, max(1, int(round(h * s)))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)


# ---------------------------------------------------------------- tiang
def detect_poles(gray: np.ndarray) -> list[tuple[tuple[int, int, int, int], float]]:
    found = _detect_poles(gray, 30, 90, 0.22)
    if not found:  # kontras rendah (malam, kabur): coba lagi dengan ambang tepi lebih longgar
        found = [(b, c * 0.8) for b, c in _detect_poles(gray, 12, 40, 0.15)]
    return found


def _detect_poles(gray: np.ndarray, lo: int, hi: int, min_len: float) -> list[tuple[tuple[int, int, int, int], float]]:
    h, w = gray.shape
    edges = cv2.Canny(cv2.GaussianBlur(gray, (3, 3), 0), lo, hi)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=50, minLineLength=int(h * min_len), maxLineGap=18)
    if lines is None:
        return []
    verts = []
    for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4).tolist():
        if abs(x2 - x1) <= 0.08 * abs(y2 - y1):
            verts.append(((x1 + x2) / 2, min(y1, y2), max(y1, y2), abs(y2 - y1)))
    if not verts:
        return []
    verts.sort()
    clusters: list[list] = []
    for v in verts:
        if clusters and v[0] - clusters[-1][-1][0] <= 4:
            clusters[-1].append(v)
        else:
            clusters.append([v])
    cols = [(float(np.mean([c[0] for c in cl])), min(c[1] for c in cl), max(c[2] for c in cl), sum(c[3] for c in cl)) for cl in clusters]
    cands = []
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            gap = cols[j][0] - cols[i][0]
            if gap < 6:
                continue
            if gap > 42:
                break
            cover = (min(cols[i][3], h) + min(cols[j][3], h)) / (2 * h)
            box = (int(cols[i][0]) - 1, int(min(cols[i][1], cols[j][1])), int(cols[j][0]) + 1, int(max(cols[i][2], cols[j][2])))
            cands.append((box, cover))
    cands.sort(key=lambda c: -c[1])
    out = []
    for box, cover in cands:
        if all(abs((box[0] + box[2]) / 2 - (b[0] + b[2]) / 2) > 30 for b, _ in out):
            out.append((box, min(1.0, 0.25 + cover)))
        if len(out) == 2:
            break
    return [o for o in out if o[1] >= 0.5]


# ---------------------------------------------------------------- bundel
_LINE_KERNELS: dict[int, list[np.ndarray]] = {}


def _line_kernels(length: int) -> list[np.ndarray]:
    if length not in _LINE_KERNELS:
        ks = []
        for ang in (-40, -25, -12, 0, 12, 25, 40):
            k = np.zeros((length, length), np.uint8)
            c = length // 2
            dx, dy = math.cos(math.radians(ang)) * c, math.sin(math.radians(ang)) * c
            cv2.line(k, (int(round(c - dx)), int(round(c - dy))), (int(round(c + dx)), int(round(c + dy))), 1, 1)
            ks.append(k)
        _LINE_KERNELS[length] = ks
    return _LINE_KERNELS[length]


def ridge_map(gray: np.ndarray, kernel: int, line_len: int) -> np.ndarray:
    """Kekuatan struktur garis tipis (kabel), gelap di langit terang maupun terang di langit gelap."""
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel, kernel))
    bh = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, k)
    th = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, k)
    r = cv2.max(bh, th)
    # hanya pertahankan yang memanjang seperti garis (kabel), bukan titik atau jendela kecil
    return np.max(np.stack([cv2.morphologyEx(r, cv2.MORPH_OPEN, lk) for lk in _line_kernels(line_len)]), axis=0)


def count_bundles(ridge: np.ndarray, center_x: int, mask: np.ndarray, p: dict) -> tuple[int | None, list[tuple], float, list[int]]:
    """Memindai beberapa kolom, mengelompokkan helai menjadi bundel. Mengembalikan (jumlah, kotak, kesepakatan, jumlah per kolom)."""
    h, w = ridge.shape
    binary = (ridge >= p["ridge_thresh"]) & ~mask
    per_col = []
    for off in p["scan_offsets"]:
        x = center_x + off
        if x < 3 or x >= w - 3:
            continue
        prof = binary[:, x - 2 : x + 3].any(axis=1)
        runs, y = [], 0
        while y < h:
            if prof[y]:
                y0 = y
                while y < h and prof[y]:
                    y += 1
                if y - y0 <= p["max_run"]:
                    runs.append((y0, y))
            else:
                y += 1
        groups: list[list] = []
        for r in runs:
            if groups and r[0] - groups[-1][-1][1] <= p["bundle_gap"]:
                groups[-1].append(r)
            else:
                groups.append([r])
        per_col.append((x, [(g[0][0], g[-1][1]) for g in groups]))
    if not per_col:
        return None, [], 0.0, []
    counts = [len(g) for _, g in per_col]
    # nilai tengah yang benar-benar muncul di salah satu kolom (modus bila seri)
    med_raw = float(np.median(counts))
    med = min(set(counts), key=lambda c: (abs(c - med_raw), -counts.count(c)))
    agree = sum(1 for c in counts if c == med) / len(counts)
    boxes = []
    good = [(x, g) for x, g in per_col if len(g) == med]
    for i in range(med):
        xs = [x for x, _ in good]
        ys0 = [g[i][0] for _, g in good]
        ys1 = [g[i][1] for _, g in good]
        boxes.append((min(xs) - 4, min(ys0) - 4, max(xs) + 4, max(ys1) + 4))
    return med, boxes, agree, counts


def main_pole(poles: list, ridge: np.ndarray) -> tuple | None:
    """Bila ada dua tiang, tiang utama adalah tempat kabel paling banyak menumpu (garis terkuat di sisinya)."""
    if not poles:
        return None
    if len(poles) == 1:
        return poles[0][0]
    w = ridge.shape[1]

    def mass(b):
        x0, x1 = max(0, b[0] - 45), min(w, b[2] + 45)
        side = np.concatenate([ridge[:, x0 : max(x0, b[0] - 8)], ridge[:, min(x1, b[2] + 8) : x1]], axis=1)
        return float(side.sum())

    return max((p[0] for p in poles), key=mass)


# ---------------------------------------------------------------- FAT
FAT_FEATURES = [
    "log_area", "aspect", "fill", "contrast", "std_in", "edge_density", "sat", "y_rel", "near_pole", "overlap_pole", "dark",
]


_MSER = None


def fat_proposals(img: np.ndarray, gray: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Kotak usulan dari dua sumber: kontur tepi (Canny) dan daerah stabil (MSER)."""
    global _MSER
    if _MSER is None:
        _MSER = cv2.MSER_create(4, 300, 12000)
    cands = []
    edges = cv2.Canny(gray, 25, 80)
    edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    cands += [cv2.boundingRect(c) for c in contours]
    _, mser_boxes = _MSER.detectRegions(gray)
    cands += [tuple(int(v) for v in b) for b in mser_boxes]
    out = []
    for x, y, bw, bh in cands:
        if bw < 18 or bh < 18 or bw > 120 or bh > 140:
            continue
        if not 0.35 <= bw / bh <= 2.5:
            continue
        out.append((x, y, x + bw, y + bh))
    # buang duplikat yang hampir sama
    keep: list[tuple] = []
    for b in sorted(out, key=lambda b: -(b[2] - b[0]) * (b[3] - b[1])):
        if all(_iou(b, k) < 0.85 for k in keep):
            keep.append(b)
    return keep


def fat_features(img: np.ndarray, gray: np.ndarray, box, pole_box) -> list[float]:
    h, w = gray.shape
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    inner = gray[y0:y1, x0:x1].astype(np.float32)
    pad = 6
    ox0, oy0, ox1, oy1 = max(0, x0 - pad), max(0, y0 - pad), min(w, x1 + pad), min(h, y1 + pad)
    outer = gray[oy0:oy1, ox0:ox1].astype(np.float32)
    ring_sum = outer.sum() - inner.sum()
    ring_n = max(1, outer.size - inner.size)
    ring_mean = ring_sum / ring_n
    e = cv2.Canny(gray[y0:y1, x0:x1], 25, 80)
    hsv = cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    # isi: seberapa seragam bagian dalam kotak (FAT polos, jendela/papan bertekstur)
    core = inner[bh // 5 : bh - bh // 5, bw // 5 : bw - bw // 5]
    fill = float((np.abs(core - np.median(core)) < 18).mean()) if core.size else 0.0
    cx = (x0 + x1) / 2
    if pole_box:
        px0, _, px1, _ = pole_box
        gapx = max(0, px0 - x1, x0 - px1)
        near = gapx / w
        overlap = max(0, min(x1, px1) - max(x0, px0)) / max(1, bw)
    else:
        near = abs(cx - w / 2) / w
        overlap = 0.0
    return [
        math.log(bw * bh),
        bw / bh,
        fill,
        abs(float(inner.mean()) - ring_mean) / 255,
        float(inner.std()) / 255,
        float((e > 0).mean()),
        float(hsv[..., 1].mean()) / 255,
        ((y0 + y1) / 2) / h,
        near,
        overlap,
        float(inner.mean()) / 255,
    ]


def fat_score(feats: list[float], fat: dict) -> float:
    """Gradient boosting (pohon keputusan kecil) yang diekspor ke JSON oleh train.py."""
    raw = fat["init"]
    for tree in fat["trees"]:
        n = 0
        while tree["f"][n] >= 0:
            n = tree["l"][n] if feats[tree["f"][n]] <= tree["t"][n] else tree["r"][n]
        raw += fat["lr"] * tree["v"][n]
    return 1 / (1 + math.exp(-raw))


# ---------------------------------------------------------------- OCR
_TEXT_OK = re.compile(r"[A-Za-z0-9]")


class _Ocr:
    _engine = None

    @classmethod
    def get(cls):
        if cls._engine is None:
            from rapidocr_onnxruntime import RapidOCR

            cls._engine = RapidOCR()
        return cls._engine


def read_labels(img: np.ndarray, upscale: float = 1.0) -> list[tuple[tuple[int, int, int, int], str, float]]:
    big = cv2.resize(img, None, fx=upscale, fy=upscale, interpolation=cv2.INTER_CUBIC) if upscale != 1 else img
    result, _ = _Ocr.get()(big)
    out = []
    for poly, text, score in result or []:
        text = re.sub(r"\s+", " ", str(text)).strip()
        if len(_TEXT_OK.findall(text)) < 2:
            continue
        pts = np.asarray(poly, dtype=np.float32) / upscale
        x0, y0 = pts.min(axis=0)
        x1, y1 = pts.max(axis=0)
        out.append(((int(x0) - 3, int(y0) - 3, int(x1) + 3, int(y1) + 3), text.upper(), float(score)))
    return out


# ---------------------------------------------------------------- utama
class Analyzer:
    def __init__(self, params: dict | None = None, ocr: bool = True):
        self.p = params or load_params()
        self.ocr = ocr
        self.version = model_version(self.p)

    def analyze(self, img: np.ndarray, lighting: str | None = None) -> Result:
        t = {}
        t0 = time.perf_counter()
        img = _resize(img)
        h, w = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        dets: list[dict] = []
        dbg: dict = {}

        poles = detect_poles(gray)
        ridge = ridge_map(gray, self.p["ridge_kernel"], self.p["line_len"])
        pole_box = main_pole(poles, ridge)
        t["tiang"] = (time.perf_counter() - t0) * 1000
        for box, conf in poles:
            dets.append(_det("pole", box, conf, w, h))

        t1 = time.perf_counter()
        labels = read_labels(img) if self.ocr else []
        t["label"] = (time.perf_counter() - t1) * 1000
        for box, text, score in labels:
            dets.append(_det("label", box, score, w, h, text))

        t2 = time.perf_counter()
        fat_boxes: list[tuple] = []
        if self.p.get("fat"):
            props = fat_proposals(img, gray)
            scored = [(b, fat_score(fat_features(img, gray, b, pole_box), self.p["fat"])) for b in props]
            scored = [s for s in scored if s[1] >= self.p["fat"]["threshold"]]
            # kotak yang sebenarnya teks label bukan FAT
            scored = [s for s in scored if all(_iou(s[0], lb[0]) < 0.3 for lb in labels)]
            keep = _nms([s[0] for s in scored], [s[1] for s in scored], 0.3)
            for i in keep:
                fat_boxes.append(scored[i][0])
                dets.append(_det("fat", scored[i][0], scored[i][1], w, h))
        t["fat"] = (time.perf_counter() - t2) * 1000

        t3 = time.perf_counter()
        mask = np.zeros_like(gray, dtype=bool)
        if pole_box:
            mask[:, max(0, pole_box[0] - 4) : pole_box[2] + 5] = True
        for b in [lb[0] for lb in labels] + fat_boxes:
            mask[max(0, b[1] - 4) : b[3] + 5, max(0, b[0] - 4) : b[2] + 5] = True
        cx = int((pole_box[0] + pole_box[2]) / 2) if pole_box else w // 2
        n, bboxes, agree, counts = count_bundles(ridge, cx, mask, self.p)
        night_penalty = 0.85 if lighting == "night" else 1.0
        for b in bboxes:
            dets.append(_det("bundle", b, (0.3 + 0.65 * agree) * night_penalty, w, h))
        t["bundel"] = (time.perf_counter() - t3) * 1000
        t["total"] = (time.perf_counter() - t0) * 1000
        dbg.update(counts=counts, agree=agree)
        return Result(dets, n, pole_box, {k: round(v, 1) for k, v in t.items()}, dbg)


def analyze_bytes(data: bytes, lighting: str | None = None, analyzer: Analyzer | None = None) -> Result:
    return (analyzer or Analyzer()).analyze(load_image(data), lighting)


if __name__ == "__main__":
    import sys

    a = Analyzer()
    for path in sys.argv[1:]:
        r = a.analyze(cv2.imread(path))
        print(path, f"bundel={r.bundle_count}", r.timings_ms)
        for d in r.detections:
            print("  ", d)
