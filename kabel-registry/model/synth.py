"""Pembuat foto sintetis tiang dan kabel udara, lengkap dengan kebenaran dasar (ground truth).

Dipakai untuk tiga hal:
  1. melatih dan mengkalibrasi model v0 (train.py),
  2. menguji model dengan data yang jawabannya diketahui (evaluate.py),
  3. foto data contoh di dashboard (scripts/seed_demo.py).

Foto sintetis BUKAN pengganti foto lapangan. Gunanya membuktikan alur model -> backend -> dashboard
berjalan dan memberi angka awal. Angka akhir harus dari foto lapangan yang dianotasi (lihat README model).
"""
from __future__ import annotations

import io
import math
import random
from dataclasses import dataclass, field

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 960, 720

# Contoh tulisan label per operator fiktif. Sama dengan alias operator di data contoh.
LABELS = {
    "Operator Alfa": ["FO ALFA 24C", "ALFANET DROP", "ALFA FTTH"],
    "Operator Bravo": ["BRAVO FTTH", "BRV FO 12", "BRAVO 48C"],
    "Operator Charlie": ["CHR NET", "CHARLIE 48C", "CHARLIE FO"],
    "RT/RW Net Delta": ["DLT NET RW05", "DELTA", "DLT NET"],
}


@dataclass
class Box:
    kind: str  # pole | fat | bundle | label
    x0: float
    y0: float
    x1: float
    y1: float
    text: str | None = None
    operator: str | None = None

    def norm(self) -> dict:
        return {
            "kind": self.kind,
            "x": round(max(0, self.x0) / W, 4),
            "y": round(max(0, self.y0) / H, 4),
            "w": round((min(W, self.x1) - max(0, self.x0)) / W, 4),
            "h": round((min(H, self.y1) - max(0, self.y0)) / H, 4),
            "text": self.text,
        }


@dataclass
class Scene:
    image: Image.Image
    night: bool
    n_bundles: int
    n_cables: int
    boxes: list[Box] = field(default_factory=list)

    def of(self, kind: str) -> list[Box]:
        return [b for b in self.boxes if b.kind == kind]

    def png(self) -> bytes:
        buf = io.BytesIO()
        self.image.save(buf, "PNG")
        return buf.getvalue()

    def jpeg(self, quality: int = 85) -> bytes:
        buf = io.BytesIO()
        self.image.save(buf, "JPEG", quality=quality)
        return buf.getvalue()


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow lama
        return ImageFont.load_default()


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _sky(img: Image.Image, rng: random.Random, night: bool):
    d = ImageDraw.Draw(img)
    if night:
        top, bottom = (rng.randint(8, 22), rng.randint(12, 26), rng.randint(28, 48)), (rng.randint(40, 70), rng.randint(36, 56), rng.randint(46, 66))
    else:
        if rng.random() < 0.35:  # mendung
            g = rng.randint(185, 215)
            top, bottom = (g, g + 4, g + 10), (min(255, g + 25),) * 3
        else:
            top, bottom = (rng.randint(110, 160), rng.randint(160, 200), rng.randint(210, 240)), (rng.randint(200, 225), rng.randint(215, 232), rng.randint(225, 240))
    for y in range(H):
        d.line([(0, y), (W, y)], fill=_lerp(top, bottom, y / H))


def _buildings(img: Image.Image, rng: random.Random, night: bool) -> list[tuple]:
    """Bangunan dan papan toko. Papan dan jendela menjadi pengecoh bagi detektor FAT."""
    d = ImageDraw.Draw(img)
    x = -rng.randint(0, 60)
    base = H - rng.randint(40, 80)
    while x < W:
        bw, bh = rng.randint(120, 260), rng.randint(140, 300)
        shade = rng.randint(30, 60) if night else rng.randint(120, 200)
        tint = rng.choice([(0, 0, 0), (12, 4, -6), (-8, 0, 10), (16, 10, 0)])
        col = tuple(max(0, min(255, shade + t)) for t in tint)
        d.rectangle([x, base - bh, x + bw, base], fill=col)
        # jendela kecil gelap/terang (pengecoh)
        for wy in range(base - bh + 18, base - 40, rng.randint(36, 52)):
            for wx in range(x + 12, x + bw - 30, rng.randint(34, 50)):
                if rng.random() < 0.55:
                    lit = night and rng.random() < 0.4
                    wc = (rng.randint(170, 230), rng.randint(150, 200), 90) if lit else tuple(max(0, c - rng.randint(35, 70)) for c in col)
                    d.rectangle([wx, wy, wx + rng.randint(16, 26), wy + rng.randint(18, 28)], fill=wc)
        # papan nama toko
        if rng.random() < 0.6:
            sc = rng.choice([(190, 40, 40), (40, 90, 170), (230, 200, 40), (240, 240, 240), (30, 120, 60)])
            if night:
                sc = tuple(int(c * 0.45) for c in sc)
            sy = base - rng.randint(60, 110)
            d.rectangle([x + 8, sy, x + bw - 8, sy + rng.randint(26, 40)], fill=sc)
        x += bw + rng.randint(-10, 30)
    ground = (28, 26, 28) if night else (rng.randint(95, 120), rng.randint(92, 110), rng.randint(85, 100))
    d.rectangle([0, base, W, H], fill=ground)
    return base


def _catenary(px: float, ay: float, sag_l: float, sag_r: float, tilt: float, x: float) -> float:
    """Kabel dari tiang di px ke tiang berikutnya di luar bingkai (bentang 2x lebar setengah foto)."""
    span = W * 0.95
    u = min(abs(x - px) / span, 1.0)
    sag = sag_l if x < px else sag_r
    return ay + 4 * sag * u * (1 - u) + tilt * u * 60


def render(
    rng: random.Random,
    night: bool | None = None,
    n_bundles: int | None = None,
    labels: list[tuple[str, str]] | None = None,
    n_fat: int | None = None,
) -> Scene:
    """Membuat satu foto. labels: daftar (operator, tulisan label). None = acak."""
    if night is None:
        night = rng.random() < 0.5
    if n_bundles is None:
        n_bundles = rng.randint(1, 6)
    if n_fat is None:
        n_fat = rng.choice([0, 1, 1, 2, 2, 3])
    if labels is None:
        labels = []
        for _ in range(rng.randint(0, min(3, n_bundles))):
            op = rng.choice(list(LABELS))
            labels.append((op, rng.choice(LABELS[op])))

    img = Image.new("RGB", (W, H))
    _sky(img, rng, night)
    base = _buildings(img, rng, night)
    d = ImageDraw.Draw(img)
    boxes: list[Box] = []

    # tiang utama (kadang ada tiang kedua berdekatan, seperti temuan observasi Jl. Juanda)
    px = rng.randint(int(W * 0.32), int(W * 0.68))
    pw = rng.randint(12, 22)
    ptop = rng.randint(20, 70)
    pcol = (rng.randint(55, 80),) * 3 if night else (rng.randint(70, 120),) * 3
    d.rectangle([px - pw // 2, ptop, px + pw // 2, H], fill=pcol)
    boxes.append(Box("pole", px - pw // 2, ptop, px + pw // 2, H))
    if rng.random() < 0.3:
        qx = px + rng.choice([-1, 1]) * rng.randint(60, 140)
        qw = rng.randint(10, 18)
        qtop = rng.randint(60, 160)
        d.rectangle([qx - qw // 2, qtop, qx + qw // 2, H], fill=tuple(max(0, c - 12) for c in pcol))
        boxes.append(Box("pole", qx - qw // 2, qtop, qx + qw // 2, H))

    # bundel kabel: tiap bundel 1-5 helai yang rapat, antarbundel berjarak jelas di tiang
    ccol = (rng.randint(90, 120),) * 3 if night else (rng.randint(15, 40),) * 3
    ay = rng.randint(ptop + 40, ptop + 120)
    cable_paths = []
    n_cables = 0
    for b in range(n_bundles):
        m = rng.randint(1, 5)
        sag_l, sag_r = rng.uniform(40, 150), rng.uniform(40, 150)
        tilt = rng.uniform(-1.2, 1.2)
        spacing = rng.choice([2, 3, 3, 4])
        ys_at_pole = []
        for c in range(m):
            off = c * spacing
            pts = [(x, _catenary(px, ay + off, sag_l, sag_r, tilt, x)) for x in range(-10, W + 11, 6)]
            d.line(pts, fill=ccol, width=rng.choice([2, 2, 3]))
            cable_paths.append((ay + off, sag_l, sag_r, tilt))
            ys_at_pole.append(ay + off)
        n_cables += m
        # kotak bundel: bagian bundel dalam rentang +-180 px dari tiang
        xs = [px - 180, px + 180]
        yy = [_catenary(px, ay, sag_l, sag_r, tilt, x) for x in range(xs[0], xs[1] + 1, 10)]
        yy += [_catenary(px, ay + (m - 1) * spacing, sag_l, sag_r, tilt, x) for x in range(xs[0], xs[1] + 1, 10)]
        boxes.append(Box("bundle", xs[0], min(yy) - 3, xs[1], max(yy) + 3))
        ay += (m - 1) * spacing + rng.randint(16, 34)

    # gulungan sisa kabel
    if rng.random() < 0.6:
        cx, cy = px + rng.choice([-1, 1]) * rng.randint(26, 40), ay + rng.randint(10, 40)
        r = rng.randint(14, 26)
        for k in range(rng.randint(2, 4)):
            d.ellipse([cx - r - k * 2, cy - r * 0.7 - k, cx + r + k * 2, cy + r * 0.7 + k], outline=ccol, width=2)

    # kotak FAT menempel di tiang
    fy = ay + rng.randint(40, 70)
    for i in range(n_fat):
        fw, fh = rng.randint(34, 58), rng.randint(40, 66)
        side = rng.choice([-1, 1])
        fx = px + pw // 2 + 2 if side > 0 else px - pw // 2 - 2 - fw
        if night:
            fc = rng.choice([(110, 110, 104), (40, 40, 44), (70, 72, 90)])
        else:
            fc = rng.choice([(222, 222, 214), (205, 205, 200), (30, 30, 34), (60, 64, 120), (180, 175, 160)])
        edge = tuple(max(0, c - 45) for c in fc)
        d.rectangle([fx, fy, fx + fw, fy + fh], fill=fc, outline=edge, width=2)
        d.rectangle([fx + 4, fy + 5, fx + fw - 4, fy + 11], fill=tuple(max(0, c - 70) for c in fc))  # strip logo
        boxes.append(Box("fat", fx, fy, fx + fw, fy + fh))
        fy += fh + rng.randint(8, 30)

    # tag label di kabel
    used = []
    for op, text in labels:
        if not cable_paths:
            break
        for _ in range(20):
            tx = px + rng.choice([-1, 1]) * rng.randint(50, 260)
            if all(abs(tx - u) > 150 for u in used):
                break
        used.append(tx)
        a, sl, sr, tl = rng.choice(cable_paths)
        ty = _catenary(px, a, sl, sr, tl, tx)
        size = rng.randint(14, 20)
        font = _font(size)
        tw = int(d.textlength(text, font=font))
        tagc = rng.choice([(236, 206, 60), (245, 245, 240), (240, 150, 50)])
        if night:
            tagc = tuple(int(c * rng.uniform(0.45, 0.7)) for c in tagc)
        tag = Image.new("RGBA", (tw + 12, size + 10), tagc + (255,))
        ImageDraw.Draw(tag).text((6, 3), text, fill=(20, 20, 20, 255), font=font)
        angle = rng.uniform(-6, 6)
        tag = tag.rotate(angle, expand=True, resample=Image.BICUBIC)
        x0, y0 = int(tx - tag.width / 2), int(ty - 2)
        img.paste(tag, (x0, y0), tag)
        boxes.append(Box("label", x0, y0, x0 + tag.width, y0 + tag.height, text=text, operator=op))

    # lampu jalan di malam hari, derau, blur, kompresi
    if night and rng.random() < 0.7:
        glow = Image.new("L", (W, H), 0)
        gx, gy = rng.randint(0, W), rng.randint(int(H * 0.3), int(H * 0.7))
        ImageDraw.Draw(glow).ellipse([gx - 160, gy - 160, gx + 160, gy + 160], fill=rng.randint(60, 110))
        glow = glow.filter(ImageFilter.GaussianBlur(70))
        img = Image.composite(Image.new("RGB", (W, H), (255, 170, 80)), img, glow)
    blur = rng.uniform(0.0, 1.4 if night else 0.9)
    if blur > 0.25:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    img = _noise(img, rng, rng.uniform(7, 14) if night else rng.uniform(1.5, 5))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=rng.randint(55, 90))
    img = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    return Scene(img, night, n_bundles, n_cables, boxes)


def _noise(img: Image.Image, rng: random.Random, sigma: float) -> Image.Image:
    try:
        import numpy as np
    except ImportError:
        return img
    arr = np.asarray(img).astype("float32")
    gen = np.random.default_rng(rng.randint(0, 2**31))
    arr += gen.normal(0, sigma, arr.shape)
    return Image.fromarray(arr.clip(0, 255).astype("uint8"))


if __name__ == "__main__":
    import sys

    out = sys.argv[1] if len(sys.argv) > 1 else "contoh.png"
    s = render(random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1))
    s.image.save(out)
    print(out, "malam" if s.night else "siang", f"{s.n_bundles} bundel", [b.text for b in s.of("label")])
