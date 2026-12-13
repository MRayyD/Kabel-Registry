# Model CV/OCR v0 (`kr-cv-0.1`)

Layanan model yang dibayangkan sejak Tahap I: membaca foto tiang, lalu mengirim deteksi tiang, kotak FAT,
bundel kabel, dan tulisan label ke backend. **Hasilnya hanya masukan.** Backend tidak pernah menghitung
deteksi sebagai bukti, dan pemilik bundel tetap dicocokkan oleh backend dengan ambang keyakinan.

## Isi folder
| Berkas | Fungsi |
|---|---|
| `pipeline.py` | Model: foto masuk, keluar daftar deteksi berformat `DetectionIn` backend |
| `worker.py` | Layanan model: login sebagai akun `service`, ambil antrean `/captures/pending`, kirim `/captures/{id}/detections` |
| `synth.py` | Pembuat foto sintetis berlabel kebenaran dasar (latih, uji, dan foto data contoh) |
| `train.py` | Melatih detektor FAT dan mengkalibrasi penghitung bundel, hasil ke `weights/model_v0.json` |
| `evaluate.py` | Menguji pada 240 foto sintetis baru (siang/malam dipisah) dan foto lapangan, hasil ke `reports/` |

## Cara kerja
| Objek | Metode | Dilatih? |
|---|---|---|
| Tiang | Garis vertikal panjang berpasangan (Canny + Hough). Bila ada dua tiang, tiang utama = tempat kabel paling banyak menumpu | Tidak |
| Label + OCR | RapidOCR (PP-OCRv3 ONNX, model terlatih bawaan paket) | Pakai model jadi |
| FAT | Kotak usulan (kontur + MSER), 11 fitur per kotak, gradient boosting 150 pohon (diekspor ke JSON) | Ya |
| Bundel | Peta garis tipis (black-hat/top-hat + bukaan berarah), dipindai di kolom dekat tiang, helai yang rapat dikelompokkan | Dikalibrasi (grid search 432 kombinasi) |

OCR PP-OCR membuang spasi ("FO ALFA 24C" terbaca "FOALFA24C"), jadi `owner_resolver` di backend sekarang juga
mengenali alias minimal 3 huruf di dalam teks tanpa spasi (skor 0,95, tetap lewat ambang dan cek dua kandidat).

## Menjalankan
```bash
pip install -r model/requirements.txt        # sudah termasuk di requirements-dev.txt dan setup.bat
python model/worker.py                       # layanan model, cek antrean tiap 5 detik
python model/worker.py --once                # proses antrean lalu berhenti
python model/evaluate.py                     # uji ulang, angka ke reports/eval_v0.json
pip install -r model/requirements-train.txt && python model/train.py   # latih ulang (2-4 menit)
```
NOTE: Jika versi python diatas 3.12, lakukan command berikut terlebih dahulu:
```bash
py py install 3.12                           # install yang versi 3.12
py -3.12 -m venv .venv                       # buat environment yang baru untuk lingkungan full-stack dan model
```
Di VS Code: Run and Debug, pilih **Backend + dashboard + layanan model**.

## Batasan yang harus disebut setiap kali angka model dipakai
- Model dilatih dan diuji pada **foto sintetis** buatan `synth.py`. Angka uji membuktikan alurnya bekerja, bukan
  akurasi di lapangan. Uji coba pada dua foto observasi Jl. Ir. H. Juanda (lihat `reports/`) menunjukkan model
  belum siap untuk foto nyata yang padat.
- Langkah berikutnya: memotret dan menganotasi minimal 150-200 foto tiang nyata (siang dan malam), melatih ulang
  detektor (misalnya YOLO) dengan data itu, lalu mengulang `evaluate.py` dengan foto lapangan sebagai data uji.
