"""Layanan model: mengambil foto yang belum diproses dari backend, menjalankan model, mengirim deteksi.

Berjalan sebagai proses terpisah dengan akun berperan `service`, persis seperti layanan model
yang dibayangkan di Tahap I. Backend tidak perlu tahu isi model; ia hanya menerima deteksi lewat
POST /captures/{id}/detections dan memperlakukannya sebagai masukan, bukan bukti.

    python model/worker.py                 # terus berjalan, cek antrean tiap 5 detik
    python model/worker.py --once          # proses antrean sekali lalu berhenti

Pengaturan lewat variabel lingkungan (atau argumen):
    KR_API_URL         default http://localhost:8000/api
    KR_MODEL_EMAIL     default model@demo.id
    KR_MODEL_PASSWORD  default demo-12345
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pipeline import Analyzer, load_image  # noqa: E402


class Api:
    def __init__(self, base: str, email: str, password: str):
        self.base = base.rstrip("/")
        self.email, self.password = email, password
        self.token: str | None = None

    def _req(self, method: str, path: str, body: bytes | None = None, ctype: str | None = None, raw: bool = False, retry: bool = True):
        req = urllib.request.Request(self.base + path, data=body, method=method)
        if ctype:
            req.add_header("Content-Type", ctype)
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
        except urllib.error.HTTPError as e:
            if e.code == 401 and retry and path != "/auth/login":
                self.login()
                return self._req(method, path, body, ctype, raw, retry=False)
            raise RuntimeError(f"{method} {path} -> HTTP {e.code}: {e.read()[:200].decode(errors='replace')}") from None
        return data if raw else json.loads(data or b"null")

    def login(self):
        self.token = None
        body = urllib.parse.urlencode({"username": self.email, "password": self.password}).encode()
        self.token = self._req("POST", "/auth/login", body, "application/x-www-form-urlencoded")["access_token"]

    def pending(self, version: str, limit: int = 10):
        return self._req("GET", f"/captures/pending?model_version={urllib.parse.quote(version)}&limit={limit}")

    def photo(self, capture_id: int) -> bytes:
        return self._req("GET", f"/captures/{capture_id}/photo", raw=True)

    def post_detections(self, capture_id: int, version: str, dets: list[dict]):
        body = json.dumps({"model_version": version, "detections": dets}).encode()
        return self._req("POST", f"/captures/{capture_id}/detections", body, "application/json")


def process_batch(api: Api, analyzer: Analyzer, limit: int = 10) -> int:
    caps = api.pending(analyzer.version, limit)
    for cap in caps:
        try:
            img = load_image(api.photo(cap["id"]))
        except (RuntimeError, ValueError) as e:
            print(f"  foto #{cap['id']}: dilewati ({e})", flush=True)
            # daftar kosong tetap dicatat backend sebagai sudah diproses, jadi foto rusak tidak terus diantrekan
            api.post_detections(cap["id"], analyzer.version, [])
            continue
        res = analyzer.analyze(img, cap.get("lighting"))
        api.post_detections(cap["id"], analyzer.version, res.detections)
        kinds = {}
        for d in res.detections:
            kinds[d["kind"]] = kinds.get(d["kind"], 0) + 1
        labels = [d["ocr_text"] for d in res.detections if d["kind"] == "label"]
        print(f"  foto #{cap['id']} ({cap.get('lighting')}): bundel={res.bundle_count} deteksi={kinds} label={labels} "
              f"[{res.timings_ms['total']:.0f} ms]", flush=True)
    return len(caps)


def main():
    ap = argparse.ArgumentParser(description="Layanan model CV/OCR untuk Registri Kabel Udara")
    ap.add_argument("--api", default=os.getenv("KR_API_URL", "http://localhost:8000/api"))
    ap.add_argument("--email", default=os.getenv("KR_MODEL_EMAIL", "model@demo.id"))
    ap.add_argument("--password", default=os.getenv("KR_MODEL_PASSWORD", "demo-12345"))
    ap.add_argument("--once", action="store_true", help="proses antrean sampai habis lalu berhenti")
    ap.add_argument("--interval", type=float, default=5.0)
    args = ap.parse_args()

    analyzer = Analyzer()
    api = Api(args.api, args.email, args.password)
    print(f"Layanan model {analyzer.version} -> {args.api} sebagai {args.email}", flush=True)
    while True:
        try:
            if api.token is None:
                api.login()
            n = process_batch(api, analyzer)
        except (urllib.error.URLError, ConnectionError, RuntimeError) as e:
            print(f"Backend belum bisa dihubungi: {e}. Coba lagi {args.interval:.0f} detik lagi.", flush=True)
            n = 0
            api.token = None
            if args.once:
                sys.exit(1)
        if n == 0:
            if args.once:
                print("Antrean kosong. Selesai.", flush=True)
                return
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
