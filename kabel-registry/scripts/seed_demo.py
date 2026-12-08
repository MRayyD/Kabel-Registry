"""Mengisi basis data dengan DATA CONTOH untuk demo dashboard.

Semua isi di sini fiktif: operator, label, bukti, klaim, foto, dan deteksi. Bukan hasil survei lapangan.
Kode tiang diberi awalan DEMO- dan nama ruas diberi akhiran "(data contoh)" supaya tidak tertukar
dengan data asli ketika dashboard dipresentasikan.

Data dimasukkan lewat API (bukan langsung ke tabel), jadi revisi, verifikasi, dan audit log
terbentuk persis seperti pemakaian sebenarnya.

Pemakaian, dari folder kabel-registry:
    python scripts/seed_demo.py            # menolak bila basis data sudah berisi tiang
    python scripts/seed_demo.py --reset    # HAPUS semua tabel lalu isi ulang
"""
import argparse
import math
import random
import struct
import sys
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.domain import Role  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Pole, User  # noqa: E402
from app.security import hash_password  # noqa: E402

PASSWORD = "demo-12345"
STREET = "Jl. Ir. H. Juanda"
SEG_SOUTH = "Jl. Ir. H. Juanda ruas selatan (data contoh)"
SEG_NORTH = "Jl. Ir. H. Juanda ruas utara (data contoh)"

OPERATORS = [
    # nama, jenis, alias tulisan label, kontak, contoh label di lapangan
    ("Operator Alfa", "major_isp", ["ALFA", "ALFANET"], "noc@alfa.contoh", ["FO ALFA 24C", "ALFANET DROP"]),
    ("Operator Bravo", "major_isp", ["BRAVO", "BRV"], "noc@bravo.contoh", ["BRAVO FTTH", "BRV FO 12"]),
    ("Operator Charlie", "major_isp", ["CHARLIE", "CHR NET"], "noc@charlie.contoh", ["CHR NET", "CHARLIE 48C"]),
    ("RT/RW Net Delta", "community", ["DELTA", "DLT NET"], "wa.delta@contoh", ["DLT NET RW05", "DELTA"]),
]
ACCOUNTS = [
    ("admin@demo.id", "Admin Demo", Role.ADMIN, None),
    ("petugas@demo.id", "Petugas Lapangan", Role.OFFICER, None),
    ("pemantau@demo.id", "Pemantau Diskominfo", Role.VIEWER, None),
    ("model@demo.id", "Layanan Model CV", Role.SERVICE, None),
    ("alfa@demo.id", "Portal Operator Alfa", Role.OPERATOR, "Operator Alfa"),
    ("bravo@demo.id", "Portal Operator Bravo", Role.OPERATOR, "Operator Bravo"),
    ("delta@demo.id", "Portal RT/RW Net Delta", Role.OPERATOR, "RT/RW Net Delta"),
]
OPERATOR_ACCOUNT = {"Operator Alfa": "alfa", "Operator Bravo": "bravo", "RT/RW Net Delta": "delta"}

# Garis bantu kira-kira sepanjang Jl. Ir. H. Juanda, dari selatan ke utara.
WAYPOINTS = [(-6.8990, 107.6116), (-6.8950, 107.6126), (-6.8910, 107.6132), (-6.8872, 107.6135), (-6.8835, 107.6140), (-6.8800, 107.6149)]

# Skenario bundel. Tiap tiang memakai satu daftar skenario; kelas tiang = kelas bundel terburuk.
SOUTH_RECIPES = (
    [["abandoned_window"]] * 4 + [["abandoned_declared"]] * 2 + [["abandoned_declared", "abandoned_window"]]
    + [["owned_active", "abandoned_window"]] * 3 + [["dark", "owned_active"]] * 2 + [["conflict"]] * 2
    + [["blurry", "abandoned_window"]] * 2 + [["disputed"]] + [["owned_active"]] * 2
    + [["abandoned_window", "abandoned_window", "owned_active"]]
)
NORTH_RECIPES = (
    [["unknown_open"]] * 3 + [["claimed_pending"]] * 3 + [["claimed_accepted", "owned_active"]] * 2
    + [["claimed_rejected"]] * 2 + [["migrating"]] * 2 + [["inactive_claim"]] * 2
    + [["owned_active", "unknown_open"]] * 2 + [["abandoned_declared"]] * 2 + [["dark"]] + [["blurry"]]
)

PHYSICAL_DEAD = [
    "Ujung kabel terpotong dan tidak masuk ke kotak FAT mana pun.",
    "Gulungan lapuk tanpa terminasi, selubung retak.",
    "Kabel mengarah ke bangunan yang sudah dibongkar.",
]


# ---- foto placeholder (PNG murni Python, tanpa Pillow) ------------------------
W, H = 640, 480


def _png(rows: list[bytearray]) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + bytes(r) for r in rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )


def _rect(rows, x0, y0, x1, y1, color):
    x0, x1 = max(0, int(x0)), min(W, int(x1))
    seg = bytes(color) * (x1 - x0)
    for y in range(max(0, int(y0)), min(H, int(y1))):
        rows[y][x0 * 3 : x1 * 3] = seg


def _dot(rows, x, y, color, r=1):
    _rect(rows, x - r, y - r, x + r + 1, y + r + 1, color)


def make_scene(rng: random.Random, night: bool, n_cables: int, n_fat: int, labels: list[str], n_bundles: int):
    """Gambar tiang, kabel melendut, kotak FAT, dan tag label. Mengembalikan (png, deteksi)."""
    top, bottom = ((14, 20, 36), (48, 46, 60)) if night else ((150, 190, 225), (214, 224, 230))
    rows = []
    for y in range(H):
        t = y / H
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        rows.append(bytearray(bytes(c) * W))
    ground_y = H - 60
    _rect(rows, 0, ground_y, W, H, (30, 28, 30) if night else (112, 106, 96))

    px = rng.randint(250, 390)
    pole_top = 40
    pole_col = (62, 62, 68) if night else (92, 92, 92)
    _rect(rows, px - 9, pole_top, px + 10, ground_y, pole_col)

    cable_col = (78, 78, 86) if night else (32, 32, 32)
    attach0 = rng.randint(95, 135)
    attaches = []
    for i in range(n_cables):
        a = attach0 + i * rng.randint(5, 9)
        sag = rng.randint(50, 120)
        attaches.append(a)
        for x in range(W):
            y = a + sag * ((x - px) / (W / 2)) ** 2
            _dot(rows, x, int(y), cable_col, 1)
    # gulungan sisa kabel di sisi tiang
    cy = attaches[-1] + 40
    for k in range(180):
        ang = 2 * math.pi * k / 180
        _dot(rows, px + 24 + 18 * math.cos(ang), cy + 14 * math.sin(ang), cable_col, 1)

    dets = []

    def box(kind, x0, y0, x1, y1, conf, text=None):
        dets.append({
            "kind": kind, "confidence": round(conf, 2), "ocr_text": text,
            "x": round(max(0, x0) / W, 4), "y": round(max(0, y0) / H, 4),
            "w": round((min(W, x1) - max(0, x0)) / W, 4), "h": round((min(H, y1) - max(0, y0)) / H, 4),
        })

    lo, hi = (0.32, 0.72) if night else (0.7, 0.97)
    box("pole", px - 9, pole_top, px + 10, ground_y, rng.uniform(max(lo, 0.55), hi))

    fat_col = (118, 118, 112) if night else (206, 206, 198)
    for i in range(n_fat):
        fy = attaches[-1] + 70 + i * 58
        _rect(rows, px + 12, fy, px + 46, fy + 46, fat_col)
        box("fat", px + 12, fy, px + 46, fy + 46, rng.uniform(lo, hi))

    # deteksi bundel: kadang model menghitung kurang atau lebih (galat jumlah kabel), lebih sering di malam hari
    miss = rng.choice([0, -1, -1, 1, 0]) if night else rng.choice([0, 0, 0, 0, -1, 1])
    n_bundle_det = max(1, n_bundles + miss)
    for i in range(n_bundle_det):
        a = attaches[min(i * max(1, n_cables // n_bundle_det), n_cables - 1)]
        box("bundle", px - 150, a - 10, px + 150, a + 30, rng.uniform(lo, hi))

    tag_col = (150, 128, 40) if night else (232, 200, 60)
    for i, text in enumerate(labels):
        tx = px - 120 + i * 70
        a = attaches[min(i, n_cables - 1)]
        ty = int(a + 60 * ((tx - px) / (W / 2)) ** 2) - 4
        _rect(rows, tx, ty, tx + 30, ty + 12, tag_col)
        box("label", tx, ty, tx + 30, ty + 12, rng.uniform(lo * 0.8, hi), text)

    return _png(rows), dets


# ---- pemanggil API ------------------------------------------------------------
class Api:
    def __init__(self, client: TestClient):
        self.c = client
        self.tokens: dict[str, dict] = {}

    def login(self, key: str, email: str):
        r = self.c.post("/auth/login", data={"username": email, "password": PASSWORD})
        r.raise_for_status()
        self.tokens[key] = {"Authorization": f"Bearer {r.json()['access_token']}"}

    def call(self, method: str, path: str, who: str, expect: int = 201, **kw):
        r = self.c.request(method, path, headers=self.tokens[who], **kw)
        if r.status_code != expect:
            raise SystemExit(f"Gagal {method} {path} sebagai {who}: {r.status_code} {r.text}")
        return r.json()

    def post(self, path, who, expect=201, **kw):
        return self.call("POST", path, who, expect, **kw)


def along_route(n: int) -> list[tuple[float, float]]:
    """n titik berjarak sama di sepanjang WAYPOINTS, selang-seling sisi kiri dan kanan jalan."""
    segs, total = [], 0.0
    for (a, b), (c, d) in zip(WAYPOINTS, WAYPOINTS[1:]):
        length = math.hypot(c - a, d - b)
        segs.append((a, b, c, d, length))
        total += length
    out = []
    for i in range(n):
        target = total * i / (n - 1)
        for a, b, c, d, length in segs:
            if target <= length or (a, b, c, d, length) == segs[-1]:
                t = min(1.0, target / length)
                lat, lon = a + (c - a) * t, b + (d - b) * t
                side = 0.00007 if i % 2 else -0.00007
                out.append((round(lat, 6), round(lon + side, 6)))
                break
            target -= length
    return out


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def ensure_users(op_ids: dict[str, int]):
    with SessionLocal() as db:
        for email, name, role, op_name in ACCOUNTS:
            if db.scalar(select(User).where(User.email == email)):
                continue
            db.add(User(email=email, name=name, password_hash=hash_password(PASSWORD), role=role,
                        operator_id=op_ids.get(op_name) if op_name else None))
        db.commit()


def main():
    ap = argparse.ArgumentParser(description="Isi basis data dengan data contoh untuk demo dashboard.")
    ap.add_argument("--reset", action="store_true", help="hapus SEMUA tabel lalu isi ulang")
    ap.add_argument("--seed", type=int, default=42, help="seed acak supaya hasilnya bisa diulang")
    args = ap.parse_args()
    rng = random.Random(args.seed)
    now = datetime.now(timezone.utc)

    if args.reset:
        print(f"Menghapus semua tabel di {engine.url.render_as_string(hide_password=True)} ...")
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(Pole.id).limit(1)) is not None:
            raise SystemExit("Basis data sudah berisi tiang. Jalankan dengan --reset bila memang ingin menimpa semuanya.")
        if db.scalar(select(User.id).limit(1)) is None:
            # admin dulu supaya bisa membuat operator lewat API
            db.add(User(email=ACCOUNTS[0][0], name=ACCOUNTS[0][1], password_hash=hash_password(PASSWORD), role=Role.ADMIN))
            db.commit()

    with TestClient(app) as client:
        api = Api(client)
        api.login("admin", "admin@demo.id")

        op_ids, op_labels = {}, {}
        for name, kind, aliases, contact, labels in OPERATORS:
            op = api.post("/operators", "admin", json={"name": name, "kind": kind, "aliases": aliases, "contact": contact})
            op_ids[name], op_labels[name] = op["id"], labels
        ensure_users(op_ids)
        for email, _, _, _ in ACCOUNTS:
            api.login(email.split("@")[0], email)
        officer, svc = "petugas", "model"

        south = api.post("/segments", officer, json={
            "name": SEG_SOUTH,
            "claim_window_start": iso(now - timedelta(days=45)),
            "claim_window_end": iso(now - timedelta(days=7)),
        })
        north = api.post("/segments", officer, json={
            "name": SEG_NORTH,
            "claim_window_start": iso(now - timedelta(days=3)),
            "claim_window_end": iso(now + timedelta(days=27)),
        })

        south_recipes, north_recipes = list(SOUTH_RECIPES), list(NORTH_RECIPES)
        rng.shuffle(south_recipes)
        rng.shuffle(north_recipes)
        plan = [(south, r) for r in south_recipes] + [(north, r) for r in north_recipes]
        coords = along_route(len(plan))
        pole_types = ["pln", "isp_iron", "old", "isp_iron", "pln"]

        poles, claims_by_state = [], {"accept": [], "reject": []}
        dispute_targets, resolved_dispute_target = [], None
        for i, ((seg, recipe), (lat, lon)) in enumerate(zip(plan, coords), start=1):
            pole = api.post("/poles", officer, json={
                "pole_code": f"DEMO-JND-{i:03d}", "latitude": lat, "longitude": lon, "segment_id": seg["id"],
                "pole_type": pole_types[i % len(pole_types)], "street_name": STREET,
                "notes": "Data contoh untuk demo dashboard." if i == 1 else None,
            })
            pid = pole["id"]

            # foto dan deteksi dulu, supaya bukti fisik bisa merujuk ke foto
            capture_ids = []
            labels_on_pole = []
            bundle_specs = []
            for scenario in recipe:
                op_name = rng.choice(list(op_ids))
                if scenario in ("claimed_pending", "claimed_accepted", "claimed_rejected", "migrating", "inactive_claim", "disputed"):
                    op_name = rng.choice(list(OPERATOR_ACCOUNT))  # butuh akun portal
                if scenario == "disputed":
                    op_name = "Operator Alfa"
                label = rng.choice(op_labels[op_name])
                bundle_specs.append((scenario, op_name, label))
                if scenario in ("owned_active", "abandoned_declared", "dark", "conflict", "migrating", "inactive_claim", "disputed"):
                    labels_on_pole.append(label)
            if i % 3 != 0:
                n_cables = rng.randint(3, 8)
                for night in ([False, True] if i % 2 == 0 else [False]):
                    png, dets = make_scene(rng, night, n_cables, rng.randint(1, 3), labels_on_pole, len(bundle_specs))
                    cap = api.post(f"/poles/{pid}/captures", officer,
                                   data={"lighting": "night" if night else "day", "latitude": str(lat), "longitude": str(lon),
                                         "taken_at": iso(now - timedelta(days=rng.randint(2, 20), hours=rng.randint(0, 12)))},
                                   files={"photo": (f"DEMO-JND-{i:03d}.png", png, "image/png")})
                    capture_ids.append(cap["id"])
                    api.post(f"/captures/{cap['id']}/detections", svc, json={"model_version": "demo-cv-0.1 (contoh)", "detections": dets})

            for scenario, op_name, label in bundle_specs:
                body = {"cable_count": rng.randint(2, 9)}
                if scenario in ("owned_active", "abandoned_declared", "dark", "conflict", "migrating", "inactive_claim", "disputed"):
                    body |= {"label_text": label, "ocr_confidence": round(rng.uniform(0.82, 0.97), 2)}
                elif scenario == "blurry":
                    body |= {"label_text": rng.choice(["ALF4 N3T", "BR?V0", "CH4RL"]), "ocr_confidence": round(rng.uniform(0.3, 0.45), 2),
                             "notes": "Label kabur di foto malam; pemilik perlu diisi manual."}
                if scenario == "dark":
                    body["observed_condition"] = "dark"
                elif scenario in ("abandoned_window", "abandoned_declared", "unknown_open", "inactive_claim", "disputed", "claimed_rejected"):
                    body["observed_condition"] = "abandoned"
                b = api.post(f"/poles/{pid}/bundles", officer, json=body)
                bid = b["id"]

                def ev(kind, assertion, detail, with_photo=False):
                    payload = {"type": kind, "assertion": assertion, "detail": detail}
                    if with_photo and capture_ids:
                        payload["capture_id"] = capture_ids[0]
                    api.post(f"/bundles/{bid}/evidence", officer, json=payload)

                def claim(state, migration_days=None, proof=None):
                    who = OPERATOR_ACCOUNT[op_name]
                    payload = {"declared_state": state, "proof": proof or f"Port OLT-{rng.randint(1, 8):02d}/{rng.randint(1, 16)}, {rng.randint(4, 40)} pelanggan"}
                    if migration_days is not None:
                        payload["migration_date"] = (now + timedelta(days=migration_days)).date().isoformat()
                    return api.post(f"/bundles/{bid}/claims", who, json=payload)

                if scenario in ("abandoned_window", "unknown_open"):
                    ev("physical_termination", "dead", rng.choice(PHYSICAL_DEAD), with_photo=True)
                elif scenario in ("abandoned_declared", "disputed"):
                    ev("physical_termination", "dead", rng.choice(PHYSICAL_DEAD), with_photo=True)
                    ev("operator_declaration", "dead", f"Surat {op_name} (contoh): kabel tidak aktif sejak 2024.")
                    if scenario == "disputed":
                        dispute_targets.append(bid)
                elif scenario == "owned_active":
                    ev("operator_declaration", "alive", f"Deklarasi NOC {op_name} (contoh): melayani {rng.randint(6, 30)} pelanggan.")
                    if resolved_dispute_target is None and seg is north and op_name in OPERATOR_ACCOUNT:
                        resolved_dispute_target = (bid, op_name)
                elif scenario == "conflict":
                    ev("physical_termination", "dead", rng.choice(PHYSICAL_DEAD), with_photo=True)
                    ev("operator_declaration", "alive", f"Deklarasi {op_name} (contoh): kabel masih aktif.")
                elif scenario == "claimed_pending":
                    claim("active", migration_days=rng.randint(30, 120))
                elif scenario == "claimed_accepted":
                    claims_by_state["accept"].append(claim("active", migration_days=rng.randint(30, 120))["id"])
                elif scenario == "claimed_rejected":
                    ev("physical_termination", "dead", rng.choice(PHYSICAL_DEAD), with_photo=True)
                    claims_by_state["reject"].append(claim("active", proof="Port tidak disebutkan")["id"])
                elif scenario == "migrating":
                    claim("migrating", migration_days=rng.randint(14, 60))
                elif scenario == "inactive_claim":
                    ev("physical_termination", "dead", rng.choice(PHYSICAL_DEAD), with_photo=True)
                    claim("inactive", proof="Pelanggan sudah dipindah ke jalur ducting.")
            poles.append((pid, seg))

        for cid in claims_by_state["accept"]:
            api.post(f"/claims/{cid}/review", officer, expect=200, json={"accept": True, "note": "Port cocok dengan label di FAT (contoh)."})
        for cid in claims_by_state["reject"]:
            api.post(f"/claims/{cid}/review", officer, expect=200, json={"accept": False, "note": "Bukti port tidak cocok dengan data FAT (contoh)."})

        # verifikasi petugas: sebagian besar di ruas selatan, sekitar separuh di utara
        verified = []
        for idx, (pid, seg) in enumerate(poles):
            take = idx % 7 != 3 if seg is south else idx % 5 in (0, 1, 3)
            if take:
                api.post(f"/poles/{pid}/verify", officer, json={"notes": "Dicek di lapangan (contoh)."})
                verified.append(pid)

        # sanggahan: operator menolak status bundel yang tercatat miliknya
        for bid in dispute_targets:
            api.post(f"/bundles/{bid}/disputes", "alfa", json={"reason": "Kabel ini cadangan jalur ke gedung pelanggan korporat (contoh)."})
        if resolved_dispute_target:
            bid, op_name = resolved_dispute_target
            d = api.post(f"/bundles/{bid}/disputes", OPERATOR_ACCOUNT[op_name], json={"reason": "Jumlah pelanggan di deklarasi salah ketik (contoh)."})
            api.post(f"/disputes/{d['id']}/resolve", officer, expect=200, json={"note": "Deklarasi diperbarui, status tetap aktif."})

        # data berubah setelah verifikasi: tiang kembali menunggu verifikasi ulang
        for pid in verified[2:5]:
            pole = api.call("GET", f"/poles/{pid}", officer, expect=200)
            if pole["bundles"]:
                api.post(f"/bundles/{pole['bundles'][0]['id']}/evidence", officer,
                         json={"type": "optical_check", "assertion": "alive", "detail": "Cek optik di FAT: ada cahaya di 2 core (contoh)."})

        # aduan keselamatan, terpisah dari klasifikasi
        hz = [
            (poles[5][0], "Kabel menjuntai setinggi kepala pengendara di depan pertokoan (contoh).", "high", "lapor", "LPR-DEMO-0412"),
            (poles[17][0], "Kabel tertarik truk, melintang di badan jalan (contoh).", "high", "112", "112-DEMO-0931"),
            (poles[26][0], "Gulungan sisa kabel menempel di atap lapak pedagang (contoh).", "medium", "officer", None),
            (None, "Kabel kendur di atas trotoar dekat halte (contoh).", "low", "lapor", "LPR-DEMO-0388"),
        ]
        hazard_ids = []
        for pid, desc, sev, src, ref in hz:
            body = {"description": desc, "severity": sev, "source": src, "external_ref": ref}
            if pid:
                body["pole_id"] = pid
            else:
                body |= {"latitude": coords[33][0] + 0.0002, "longitude": coords[33][1] - 0.0001}
            hazard_ids.append(api.post("/hazards", officer, json=body)["id"])
        resolved = api.post("/hazards", officer, json={
            "pole_id": poles[9][0], "description": "Kabel putus menjuntai setelah hujan angin (contoh).",
            "severity": "high", "source": "112", "external_ref": "112-DEMO-0817",
        })
        api.post(f"/hazards/{resolved['id']}/resolve", officer, expect=200)

        summary = api.call("GET", "/dashboard/summary", "pemantau", expect=200)

    print("\nData contoh selesai dimasukkan.")
    print(f"  Tiang: {summary['poles_total']} ({summary['poles_human_verified']} terverifikasi)")
    print(f"  Tiang per kelas: {summary['poles_by_class']}")
    print(f"  Bundel layak diusulkan turun: {summary['bundles_proposable_for_removal']}")
    print(f"  Klaim menunggu tinjauan: {summary['claims_awaiting_review']}, sanggahan terbuka: {summary['disputes_open']}, aduan terbuka: {summary['hazards_open']}")
    print(f"\nAkun demo (kata sandi semuanya: {PASSWORD})")
    for email, name, role, _ in ACCOUNTS:
        print(f"  {email:<18} {role.value:<9} {name}")


if __name__ == "__main__":
    main()
