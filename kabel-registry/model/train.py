"""Melatih bagian model v0 yang bisa dilatih, lalu menyimpan bobotnya ke weights/model_v0.json.

  1. Detektor FAT: gradient boosting (150 pohon, kedalaman 3) di atas 11 fitur kotak usulan
     (lihat pipeline.FAT_FEATURES). Pohonnya diekspor ke JSON, jadi saat dipakai tidak butuh scikit-learn.
  2. Penghitung bundel: ambang garis, jarak pengelompokan, dan posisi kolom pindai dipilih
     dengan grid search yang meminimalkan galat jumlah bundel.

Data latih: foto sintetis (synth.py) dengan seed 1000 ke atas. Data uji (evaluate.py) memakai
seed 5000 ke atas, jadi tidak ada foto yang sama di latih dan uji.

    python model/train.py            # 300 foto latih, sekitar 2-4 menit di laptop
"""
from __future__ import annotations

import argparse
import itertools
import json
import random
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline  # noqa: E402
import synth  # noqa: E402

OFFSET_SETS = {
    "rapat": [-40, -30, -20, 20, 30, 40],
    "dekat": [-60, -45, -30, -20, 20, 30, 45, 60],
    "sedang": [-100, -80, -60, 60, 80, 100],
}


def to_bgr(scene: synth.Scene) -> np.ndarray:
    return pipeline._resize(cv2.cvtColor(np.asarray(scene.image), cv2.COLOR_RGB2BGR))


def train_fat(scenes, log) -> dict:
    from sklearn.ensemble import GradientBoostingClassifier

    X, iou, groups = [], [], []
    for i, (sc, img, gray, pole_box) in enumerate(scenes):
        gt = [(b.x0, b.y0, b.x1, b.y1) for b in sc.of("fat")]
        for box in pipeline.fat_proposals(img, gray):
            X.append(pipeline.fat_features(img, gray, box, pole_box))
            iou.append(max([pipeline._iou(box, g) for g in gt], default=0.0))
            groups.append((i, box))
    X, iou = np.asarray(X), np.asarray(iou)
    # kotak yang setengah menimpa FAT (IoU 0.3-0.5) tidak dipakai: bukan positif, bukan negatif yang jelas
    use = (iou >= 0.5) | (iou < 0.3)
    y = (iou >= 0.5).astype(int)
    clf = GradientBoostingClassifier(n_estimators=150, max_depth=3, learning_rate=0.1, random_state=0)
    clf.fit(X[use], y[use])

    trees = []
    for est in clf.estimators_[:, 0]:
        t = est.tree_
        trees.append({"f": t.feature.tolist(), "t": [round(float(v), 6) for v in t.threshold], "l": t.children_left.tolist(),
                      "r": t.children_right.tolist(), "v": [round(float(v[0][0]), 6) for v in t.value]})
    lr = clf.learning_rate
    raw = clf.decision_function(X[:1])[0]
    tree_sum = sum(tr["v"][_leaf(tr, X[0])] for tr in trees)
    fat = {"kind": "gradient_boosting", "features": pipeline.FAT_FEATURES, "lr": lr, "init": round(float(raw - lr * tree_sum), 6), "trees": trees}
    # pastikan hasil ekspor JSON sama dengan sklearn
    check = np.array([pipeline.fat_score(list(x), fat) for x in X[:200]])
    assert np.allclose(check, clf.predict_proba(X[:200])[:, 1], atol=1e-3), "ekspor pohon tidak cocok"
    probs = clf.predict_proba(X)[:, 1]

    # pilih ambang dengan F1 terbaik setelah NMS per foto
    best = (0.0, 0.5)
    by_img: dict[int, list[int]] = {}
    for k, (gi, _) in enumerate(groups):
        by_img.setdefault(gi, []).append(k)
    for thr in np.arange(0.3, 0.96, 0.05):
        tp = fp = fn = 0
        for i, (sc, *_rest) in enumerate(scenes):
            idx = [k for k in by_img.get(i, []) if probs[k] >= thr]
            boxes = [groups[k][1] for k in idx]
            keep = pipeline._nms(boxes, [probs[k] for k in idx], 0.3)
            pred = [boxes[k] for k in keep]
            gt = [(b.x0, b.y0, b.x1, b.y1) for b in sc.of("fat")]
            used = set()
            for p in pred:
                m = next((j for j, g in enumerate(gt) if j not in used and pipeline._iou(p, g) >= 0.5), None)
                if m is None:
                    fp += 1
                else:
                    tp += 1
                    used.add(m)
            fn += len(gt) - len(used)
        f1 = 2 * tp / max(1, 2 * tp + fp + fn)
        if f1 > best[0]:
            best = (f1, float(round(thr, 2)))
    fat["threshold"] = best[1]
    log(f"FAT: {len(y)} kotak usulan ({int(y.sum())} positif), 150 pohon. Ambang {best[1]}, F1 latih {best[0]:.3f}")
    return fat, {"fat_proposals": int(len(y)), "fat_positive": int(y.sum()), "fat_f1_train": round(best[0], 3), "fat_threshold": best[1]}


def _leaf(tree: dict, x) -> int:
    n = 0
    while tree["f"][n] >= 0:
        n = tree["l"][n] if x[tree["f"][n]] <= tree["t"][n] else tree["r"][n]
    return n


def tune_bundles(scenes, fat: dict, log) -> tuple[dict, dict]:
    prepared = []
    for sc, img, gray, pole_box in scenes:
        mask = np.zeros_like(gray, dtype=bool)
        if pole_box:
            mask[:, max(0, pole_box[0] - 4) : pole_box[2] + 5] = True
        props = pipeline.fat_proposals(img, gray)
        fats = [b for b in props if pipeline.fat_score(pipeline.fat_features(img, gray, b, pole_box), fat) >= fat["threshold"]]
        # label: kotak kebenaran dasar dipakai sebagai pengganti hasil OCR supaya pelatihan cepat
        for b in fats + [(lb.x0, lb.y0, lb.x1, lb.y1) for lb in sc.of("label")]:
            mask[max(0, int(b[1]) - 4) : int(b[3]) + 5, max(0, int(b[0]) - 4) : int(b[2]) + 5] = True
        cx = int((pole_box[0] + pole_box[2]) / 2) if pole_box else gray.shape[1] // 2
        prepared.append((sc, gray, mask, cx))

    results = []
    for kernel, line_len in [(7, 21), (9, 25), (11, 31)]:
        ridges = [pipeline.ridge_map(g, kernel, line_len) for _, g, _, _ in prepared]
        for thr, gap, off, max_run in itertools.product([12, 16, 20, 24, 28, 32], [4, 6, 8, 11], OFFSET_SETS, [24, 34]):
            p = dict(pipeline.DEFAULT_PARAMS, ridge_kernel=kernel, line_len=line_len, ridge_thresh=float(thr), bundle_gap=gap,
                     scan_offsets=OFFSET_SETS[off], max_run=max_run)
            err = np.array([abs((pipeline.count_bundles(r, cx, m, p)[0] or 0) - sc.n_bundles) for (sc, _, m, cx), r in zip(prepared, ridges)])
            results.append((float(err.mean()), -float((err == 0).mean()), kernel, line_len, thr, gap, off, max_run))
    results.sort()
    mae, neg_exact, kernel, line_len, thr, gap, off, max_run = results[0]
    log(f"Bundel: {len(results)} kombinasi diuji. Terbaik MAE {mae:.3f}, tepat {-neg_exact:.1%} "
        f"(kernel {kernel}, garis {line_len}, ambang {thr}, jarak {gap}, kolom {off}, run maks {max_run})")
    params = {"ridge_kernel": kernel, "line_len": line_len, "ridge_thresh": float(thr), "bundle_gap": gap,
              "scan_offsets": OFFSET_SETS[off], "max_run": max_run}
    return params, {"bundle_mae_train": round(mae, 3), "bundle_exact_train": round(-neg_exact, 3), "grid_size": len(results)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300, help="jumlah foto latih")
    ap.add_argument("--out", default=str(pipeline.WEIGHTS))
    args = ap.parse_args()
    t0 = time.time()
    log = lambda m: print(f"[{time.time() - t0:6.1f}s] {m}", flush=True)  # noqa: E731

    log(f"Membuat {args.n} foto latih sintetis ...")
    scenes = []
    for s in range(1000, 1000 + args.n):
        sc = synth.render(random.Random(s), night=bool(s % 2))
        img = to_bgr(sc)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        poles = pipeline.detect_poles(gray)
        scenes.append((sc, img, gray, pipeline.main_pole(poles, pipeline.ridge_map(gray, 9, 25))))
    pole_hit = sum(1 for sc, _, _, pb in scenes if pb and abs((pb[0] + pb[2]) / 2 - (sc.of("pole")[0].x0 + sc.of("pole")[0].x1) / 2) < 12)
    log(f"Tiang utama ditemukan tepat di {pole_hit}/{len(scenes)} foto latih")

    fat, fat_info = train_fat(scenes, log)
    bundle_params, bundle_info = tune_bundles(scenes[: min(len(scenes), 200)], fat, log)

    weights = {
        "version": "0.1",
        "trained_at": time.strftime("%Y-%m-%d"),
        "training_data": f"{args.n} foto sintetis (synth.py, seed 1000-{999 + args.n}), separuh malam",
        **bundle_params,
        "fat": fat,
        "train_metrics": {"pole_detect_rate_train": round(pole_hit / len(scenes), 3), **fat_info, **bundle_info},
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(weights, indent=2), encoding="utf-8")
    log(f"Bobot disimpan ke {args.out}")


if __name__ == "__main__":
    main()
