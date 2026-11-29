# Registri Kabel Udara Bandung: backend

Backend untuk sistem registri terverifikasi pada Laporan Progres Prototyping Tahap I: inventaris tiang dan
bundel kabel, bukti foto, klasifikasi hijau/kuning/merah, verifikasi petugas, klaim operator, dan daftar potong.
**Sistem hanya memberi masukan. Keputusan potong tetap pada petugas dan Diskominfo.**

## Menjalankan
```bash
pip install -r requirements-dev.txt
cp .env.example .env          # isi KR_SECRET_KEY dan akun admin
python -m pytest -q           # 39 tes
uvicorn app.main:app --reload # dokumentasi interaktif di http://localhost:8000/docs
```
Dengan PostgreSQL: `docker compose up --build` (belum diuji di lingkungan pengembangan ini; tes berjalan di SQLite).

## Alur kerja
1. Admin membuat operator (beserta alias tulisan label), ruas jalan (beserta jendela klaim), dan akun pengguna.
2. Petugas membuat tiang, mengunggah foto (`/poles/{id}/captures`), lalu mencatat bundel (`/poles/{id}/bundles`).
   Pemilik diisi otomatis dari label OCR bila keyakinan cukup, kalau tidak diisi manual.
3. Layanan model CV/OCR (peran `service`) mengirim hasil deteksi ke `/captures/{id}/detections`. Deteksi hanya masukan.
4. Petugas mencatat bukti per bundel (`/bundles/{id}/evidence`): deklarasi operator, terminasi fisik, cek optik.
5. Operator mengklaim bundel lewat portal (`/portal/bundles`, `/bundles/{id}/claims`) atau menyanggah (`/disputes`).
6. Petugas memverifikasi tiang (`/poles/{id}/verify`). Baru setelah itu kelas hijau/kuning/merah berlaku.
7. `/reports/cut-list` menampilkan bundel yang layak **diusulkan** turun. `/dashboard/summary` dan `/map/poles.geojson` untuk dashboard.

Peran: `admin`, `officer` (petugas), `operator` (portal klaim), `viewer` (dashboard), `service` (model CV/OCR).

## Aturan klasifikasi (`app/services/classification.py`)
| Kelas | Syarat |
|---|---|
| Hijau | Dua sumber bukti bebas sejalan bahwa kabel tidak dipakai, salah satunya bukti fisik terminasi mati. Jendela klaim yang lewat tanpa klaim dihitung sebagai satu sumber. |
| Kuning | Pemilik jelas dan kabel dinyatakan/terbukti aktif, sedang migrasi, gelap, atau cadangan. |
| Merah | Hanya satu sumber, sumber bertentangan, atau pemilik tidak diketahui. |
| Pending | Tiang belum human verified, atau data berubah sejak verifikasi terakhir. |

## Keputusan desain yang perlu dikonfirmasi tim
Laporan belum menjelaskan hal-hal ini, jadi saya memilih yang paling berhati-hati. Semuanya ada di satu file dan mudah diubah.
- Kabel **gelap/cadangan** dengan pemilik jelas = kuning; tanpa pemilik = merah. Tidak pernah hijau.
- Klaim operator yang baru diajukan (belum ditinjau) **sudah dihitung** sebagai pernyataan operator, jadi langsung menahan status hijau.
- **Sumber bertentangan** = merah plus saran cek optik. Bila minimal dua sumber independen menyatakan aktif dan lebih banyak dari yang menyatakan mati, hasilnya kuning.
- **Penutupan jendela klaim** mengubah dasar klasifikasi, jadi tiang harus diverifikasi ulang setelah penutupan.
- Jendela klaim berlaku **per ruas**, klaim berlaku **per bundel**. Operator lain yang tidak setuju harus menyanggah lewat petugas.
- Kabel menjuntai ke jalan dicatat sebagai **aduan keselamatan** (`/hazards`), terpisah dari klasifikasi, dan memprioritaskan tiang di antrean verifikasi.

## Jalan pintas yang disengaja
Ditandai dengan komentar `shortcut:` di kode. Yang penting:
- Tanpa pembatasan percobaan login: tambahkan rate limit sebelum dibuka ke internet.
- Skema dibuat dengan `create_all`, belum ada migrasi (Alembic).
- Koordinat berupa lat/lon biasa, belum PostGIS. Foto disimpan di disk lokal.
- Klasifikasi dihitung di Python per permintaan: cukup untuk ruas pilot.

## Belum ada
Layanan model CV/OCR, aplikasi petugas (PWA) dan dashboard, metrik evaluasi (false positive rate hijau, waktu verifikasi per tiang),
dan impor aduan Lapor!/112 otomatis. Backend sudah menyediakan titik sambungnya.
