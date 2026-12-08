import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { useAction } from "../hooks";
import {
  ASSERTION_LABEL,
  CLAIM_STATE_LABEL,
  CONDITION_HINT,
  CONDITION_LABEL,
  EVIDENCE_LABEL,
  HAZARD_SOURCE_LABEL,
  KLASS_LABEL,
  LIGHTING_LABEL,
  POLE_TYPE_LABEL,
  SEVERITY_LABEL,
} from "../labels";
import { fmtDateTime, fromWibInput, toWibInput } from "../format";
import type {
  Assertion,
  Bundle,
  Capture,
  ClaimState,
  EvidenceType,
  HazardSource,
  Lighting,
  ObservedCondition,
  Pole,
  PoleType,
  Segment,
  Severity,
} from "../types";
import { PoleMap } from "./PoleMap";
import { Field, FormError, KlassBadge, Modal, Notice } from "./ui";

interface Done {
  onClose: () => void;
  onDone: () => void;
}

function Footer({ busy, label, onClose, danger }: { busy: boolean; label: string; onClose: () => void; danger?: boolean }) {
  return (
    <>
      <button type="button" className="btn btn-ghost" onClick={onClose}>
        Batal
      </button>
      <button type="submit" form="modal-form" className={`btn ${danger ? "btn-danger" : "btn-primary"}`} disabled={busy}>
        {busy ? "Menyimpan…" : label}
      </button>
    </>
  );
}

const nowWib = () => toWibInput(new Date().toISOString());

function useGeolocation() {
  const [error, setError] = useState<string | null>(null);
  const locate = (cb: (lat: number, lon: number) => void) => {
    if (!navigator.geolocation) return setError("Perangkat tidak mendukung lokasi.");
    setError(null);
    navigator.geolocation.getCurrentPosition(
      (p) => cb(Number(p.coords.latitude.toFixed(6)), Number(p.coords.longitude.toFixed(6))),
      () => setError("Lokasi tidak bisa dibaca. Izinkan akses lokasi atau isi manual."),
      { enableHighAccuracy: true, timeout: 10000 },
    );
  };
  return { locate, error };
}

// ---- tiang -----------------------------------------------------------------
export function PoleForm({ segments, onClose, onDone }: { segments: Segment[]; onClose: () => void; onDone: (p: Pole) => void }) {
  const [f, setF] = useState({ code: "", lat: "", lon: "", segment: "", type: "other" as PoleType, street: "Jl. Ir. H. Juanda", notes: "" });
  const { busy, error, run, setError } = useAction();
  const geo = useGeolocation();
  const lat = Number(f.lat);
  const lon = Number(f.lon);
  const hasPoint = f.lat !== "" && f.lon !== "" && !Number.isNaN(lat) && !Number.isNaN(lon);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!hasPoint) return setError("Isi koordinat, klik peta, atau pakai lokasi perangkat.");
    const p = await run(() =>
      api.createPole({
        pole_code: f.code.trim(),
        latitude: lat,
        longitude: lon,
        segment_id: f.segment ? Number(f.segment) : null,
        pole_type: f.type,
        street_name: f.street.trim() || null,
        notes: f.notes.trim() || null,
      }),
    );
    if (p) onDone(p);
  }

  return (
    <Modal title="Tambah tiang" onClose={onClose} wide footer={<Footer busy={busy} label="Simpan tiang" onClose={onClose} />}>
      <form id="modal-form" onSubmit={submit} className="form-cols">
        <div className="form-stack">
          <Field label="ID tiang" required hint="Kode unik yang nanti dicetak di label tiang, misalnya JND-041.">
            <input value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} required maxLength={64} />
          </Field>
          <div className="row2">
            <Field label="Lintang" required>
              <input inputMode="decimal" value={f.lat} onChange={(e) => setF({ ...f, lat: e.target.value })} placeholder="-6.8895" />
            </Field>
            <Field label="Bujur" required>
              <input inputMode="decimal" value={f.lon} onChange={(e) => setF({ ...f, lon: e.target.value })} placeholder="107.6134" />
            </Field>
          </div>
          <button type="button" className="btn btn-sm" onClick={() => geo.locate((la, lo) => setF((x) => ({ ...x, lat: String(la), lon: String(lo) })))}>
            Pakai lokasi perangkat
          </button>
          {geo.error && <p className="form-error">{geo.error}</p>}
          <Field label="Ruas jalan">
            <select value={f.segment} onChange={(e) => setF({ ...f, segment: e.target.value })}>
              <option value="">Belum ditentukan</option>
              {segments.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </Field>
          <div className="row2">
            <Field label="Jenis tiang">
              <select value={f.type} onChange={(e) => setF({ ...f, type: e.target.value as PoleType })}>
                {Object.entries(POLE_TYPE_LABEL).map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Nama jalan">
              <input value={f.street} onChange={(e) => setF({ ...f, street: e.target.value })} />
            </Field>
          </div>
          <Field label="Catatan">
            <textarea rows={2} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} />
          </Field>
          <FormError message={error} />
        </div>
        <div>
          <p className="muted small">Klik peta untuk menaruh titik tiang.</p>
          <PoleMap points={[]} height={340} legend={false} picked={hasPoint ? [lat, lon] : null} onPick={(la, lo) => setF((x) => ({ ...x, lat: la.toFixed(6), lon: lo.toFixed(6) }))} />
        </div>
      </form>
    </Modal>
  );
}

// ---- bundel ----------------------------------------------------------------
export function BundleForm({ poleId, bundle, onClose, onDone }: Done & { poleId: number; bundle?: Bundle }) {
  const { operators } = useAuth();
  const editing = !!bundle;
  const [f, setF] = useState({
    label: bundle?.label_text ?? "",
    conf: bundle?.ocr_confidence?.toString() ?? "",
    owner: bundle?.owner_operator_id?.toString() ?? "",
    condition: (bundle?.observed_condition ?? "unknown") as ObservedCondition,
    count: bundle?.cable_count?.toString() ?? "",
    notes: bundle?.notes ?? "",
  });
  const { busy, error, run } = useAction();

  async function submit(e: FormEvent) {
    e.preventDefault();
    const common = {
      observed_condition: f.condition,
      cable_count: f.count === "" ? null : Number(f.count),
      notes: f.notes.trim() || null,
    };
    const ok = editing
      ? await run(() => api.updateBundle(bundle!.id, { ...common, owner_operator_id: f.owner ? Number(f.owner) : null }))
      : await run(() =>
          api.createBundle(poleId, {
            ...common,
            label_text: f.label.trim() || null,
            ocr_confidence: f.conf === "" ? null : Number(f.conf),
            owner_operator_id: f.owner ? Number(f.owner) : null,
          }),
        );
    if (ok) onDone();
  }

  return (
    <Modal title={editing ? `Ubah bundel #${bundle!.id}` : "Catat bundel kabel"} onClose={onClose} footer={<Footer busy={busy} label={editing ? "Simpan perubahan" : "Simpan bundel"} onClose={onClose} />}>
      <form id="modal-form" onSubmit={submit} className="form-stack">
        {editing && <Notice tone="warn">Perubahan data membatalkan status terverifikasi. Tiang perlu diverifikasi ulang.</Notice>}
        {!editing && (
          <div className="row2">
            <Field label="Teks label" hint="Dari OCR atau dibaca petugas di lapangan.">
              <input value={f.label} onChange={(e) => setF({ ...f, label: e.target.value })} placeholder="FO ALFA 24C" />
            </Field>
            <Field label="Keyakinan OCR" hint="0–1. Kosongkan bila diketik petugas.">
              <input type="number" min={0} max={1} step={0.01} value={f.conf} onChange={(e) => setF({ ...f, conf: e.target.value })} />
            </Field>
          </div>
        )}
        <Field label="Pemilik" hint={editing ? "Isian petugas menimpa hasil OCR." : "Biarkan otomatis supaya sistem mencocokkan label ke alias operator. Pemilik hanya dipakai bila keyakinan cukup."}>
          <select value={f.owner} onChange={(e) => setF({ ...f, owner: e.target.value })}>
            <option value="">{editing ? "Belum diketahui" : "Otomatis dari label"}</option>
            {operators.map((o) => (
              <option key={o.id} value={o.id}>
                {o.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Kondisi teramati" hint={CONDITION_HINT[f.condition]}>
          <select value={f.condition} onChange={(e) => setF({ ...f, condition: e.target.value as ObservedCondition })}>
            {Object.entries(CONDITION_LABEL).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Jumlah kabel dalam bundel">
          <input type="number" min={0} value={f.count} onChange={(e) => setF({ ...f, count: e.target.value })} />
        </Field>
        <Field label="Catatan">
          <textarea rows={2} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} />
        </Field>
        <FormError message={error} />
      </form>
    </Modal>
  );
}

// ---- bukti -----------------------------------------------------------------
const EVIDENCE_HINT: Record<EvidenceType, string> = {
  operator_declaration: "Pernyataan operator dari sistem manajemen jaringannya (jumlah pelanggan, nomor port).",
  physical_termination: "Ujung terpotong, gulungan lapuk tanpa terminasi, atau kabel menuju bangunan yang sudah dibongkar.",
  optical_check: "Hanya di kotak FAT/ODP, dan hanya bila sumber lain bertentangan. Alat tidak bisa membaca lewat selubung kabel udara.",
};

export function EvidenceForm({ bundle, captures, onClose, onDone }: Done & { bundle: Bundle; captures: Capture[] }) {
  const [f, setF] = useState({ type: "physical_termination" as EvidenceType, assertion: "dead" as Assertion, detail: "", capture: "" });
  const { busy, error, run } = useAction();

  async function submit(e: FormEvent) {
    e.preventDefault();
    const ok = await run(() =>
      api.addEvidence(bundle.id, { type: f.type, assertion: f.assertion, detail: f.detail.trim() || null, capture_id: f.capture ? Number(f.capture) : null }),
    );
    if (ok) onDone();
  }

  return (
    <Modal title={`Catat bukti · bundel #${bundle.id}`} onClose={onClose} footer={<Footer busy={busy} label="Simpan bukti" onClose={onClose} />}>
      <form id="modal-form" onSubmit={submit} className="form-stack">
        <Field label="Sumber bukti" hint={EVIDENCE_HINT[f.type]}>
          <select value={f.type} onChange={(e) => setF({ ...f, type: e.target.value as EvidenceType })}>
            {Object.entries(EVIDENCE_LABEL).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </Field>
        <fieldset className="radio-row">
          <legend>Bukti ini menyatakan kabel</legend>
          {(["dead", "alive"] as Assertion[]).map((a) => (
            <label key={a} className="check">
              <input type="radio" name="assertion" checked={f.assertion === a} onChange={() => setF({ ...f, assertion: a })} />
              {ASSERTION_LABEL[a]}
            </label>
          ))}
        </fieldset>
        <Field label="Keterangan">
          <textarea rows={3} value={f.detail} onChange={(e) => setF({ ...f, detail: e.target.value })} placeholder="Apa yang terlihat atau dinyatakan, nomor surat, dsb." />
        </Field>
        <Field label="Foto pendukung" hint="Opsional. Hanya foto dari tiang yang sama.">
          <select value={f.capture} onChange={(e) => setF({ ...f, capture: e.target.value })}>
            <option value="">Tanpa foto</option>
            {captures.map((c) => (
              <option key={c.id} value={c.id}>
                Foto #{c.id} · {LIGHTING_LABEL[c.lighting]} · {fmtDateTime(c.taken_at ?? c.created_at)}
              </option>
            ))}
          </select>
        </Field>
        <p className="muted small">Mencatat bukti membatalkan status terverifikasi tiang ini sampai diverifikasi ulang.</p>
        <FormError message={error} />
      </form>
    </Modal>
  );
}

// ---- klaim -----------------------------------------------------------------
const NEEDS_MIGRATION: ClaimState[] = ["active", "migrating"];

export function ClaimForm({ bundleId, title, asOperator, onClose, onDone }: Done & { bundleId: number; title?: string; asOperator?: boolean }) {
  const { operators } = useAuth();
  const [f, setF] = useState({ state: "active" as ClaimState, proof: "", date: "", operator: "" });
  const { busy, error, run, setError } = useAction();
  const needsDate = NEEDS_MIGRATION.includes(f.state);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (f.proof.trim().length < 5) return setError("Bukti aktivitas wajib diisi: jumlah pelanggan atau nomor port yang dilayani kabel ini.");
    if (needsDate && !f.date) return setError("Kabel yang dinyatakan aktif atau sedang migrasi wajib punya tanggal rencana migrasi ke ducting.");
    if (!asOperator && !f.operator) return setError("Pilih operator yang mengajukan klaim.");
    const ok = await run(() =>
      api.submitClaim(bundleId, {
        declared_state: f.state,
        proof: f.proof.trim(),
        migration_date: f.date || null,
        operator_id: asOperator ? undefined : Number(f.operator),
      }),
    );
    if (ok) onDone();
  }

  return (
    <Modal title={title ?? `Ajukan klaim · bundel #${bundleId}`} onClose={onClose} footer={<Footer busy={busy} label="Ajukan klaim" onClose={onClose} />}>
      <form id="modal-form" onSubmit={submit} className="form-stack">
        <Notice title="Klaim bersifat mengikat">
          Klaim diajukan per bundel, wajib menyertakan bukti aktivitas, dan kabel yang dinyatakan aktif wajib punya tanggal rencana migrasi. Tanggal itu
          tercatat dan terlihat oleh Pemkot.
        </Notice>
        {!asOperator && (
          <Field label="Operator" required>
            <select value={f.operator} onChange={(e) => setF({ ...f, operator: e.target.value })}>
              <option value="">Pilih operator</option>
              {operators.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </select>
          </Field>
        )}
        <Field label="Status kabel yang dinyatakan" required>
          <select value={f.state} onChange={(e) => setF({ ...f, state: e.target.value as ClaimState })}>
            {Object.entries(CLAIM_STATE_LABEL).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Bukti aktivitas" required hint="Jumlah pelanggan atau nomor port/ONT. Tidak perlu membuka rute jaringan.">
          <textarea rows={2} value={f.proof} onChange={(e) => setF({ ...f, proof: e.target.value })} placeholder="Port OLT-03/2, 18 pelanggan" />
        </Field>
        <Field label="Tanggal rencana migrasi ke ducting" required={needsDate}>
          <input type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} />
        </Field>
        {f.state === "inactive" && <p className="muted small">Menyatakan tidak aktif dihitung sebagai satu sumber bahwa kabel tidak dipakai.</p>}
        <FormError message={error} />
      </form>
    </Modal>
  );
}

// ---- sanggahan -------------------------------------------------------------
export function DisputeForm({ bundleId, asOperator, onClose, onDone }: Done & { bundleId: number; asOperator?: boolean }) {
  const { operators } = useAuth();
  const [reason, setReason] = useState("");
  const [operator, setOperator] = useState("");
  const { busy, error, run, setError } = useAction();

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!asOperator && !operator) return setError("Pilih operator yang menyanggah.");
    const ok = await run(() => api.openDispute(bundleId, reason.trim(), asOperator ? undefined : Number(operator)));
    if (ok) onDone();
  }

  return (
    <Modal title={`Sanggah status · bundel #${bundleId}`} onClose={onClose} footer={<Footer busy={busy} label="Ajukan sanggahan" onClose={onClose} />}>
      <form id="modal-form" onSubmit={submit} className="form-stack">
        <p className="muted">Selama sanggahan terbuka, bundel tidak akan masuk usulan turun.</p>
        {!asOperator && (
          <Field label="Operator" required>
            <select value={operator} onChange={(e) => setOperator(e.target.value)}>
              <option value="">Pilih operator</option>
              {operators.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </select>
          </Field>
        )}
        <Field label="Alasan" required>
          <textarea rows={3} minLength={3} required value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Kabel masih melayani 20 pelanggan di gedung X." />
        </Field>
        <FormError message={error} />
      </form>
    </Modal>
  );
}

// ---- aduan keselamatan -----------------------------------------------------
export function HazardForm({ pole, poles, onClose, onDone }: Done & { pole?: { id: number; pole_code: string }; poles?: { id: number; pole_code: string }[] }) {
  const [f, setF] = useState({ pole: pole ? String(pole.id) : "", lat: "", lon: "", description: "", severity: "high" as Severity, source: "officer" as HazardSource, ref: "" });
  const { busy, error, run, setError } = useAction();
  const geo = useGeolocation();

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!f.pole && (!f.lat || !f.lon)) return setError("Pilih tiang atau isi koordinat lokasi.");
    const body: Record<string, unknown> = { description: f.description.trim(), severity: f.severity, source: f.source, external_ref: f.ref.trim() || null };
    if (f.pole) body.pole_id = Number(f.pole);
    if (f.lat && f.lon) Object.assign(body, { latitude: Number(f.lat), longitude: Number(f.lon) });
    const ok = await run(() => api.reportHazard(body));
    if (ok) onDone();
  }

  return (
    <Modal title="Catat aduan keselamatan" onClose={onClose} footer={<Footer busy={busy} label="Catat aduan" onClose={onClose} danger />}>
      <form id="modal-form" onSubmit={submit} className="form-stack">
        <Notice tone="danger">Kabel menjuntai ke badan jalan ditangani segera. Aduan dicatat tanpa menunggu klasifikasi dan menaikkan tiang ke atas antrean verifikasi.</Notice>
        {pole ? (
          <p>
            Tiang: <strong>{pole.pole_code}</strong>
          </p>
        ) : (
          <>
            <Field label="Tiang terkait" hint="Kosongkan bila lokasi tidak di tiang yang terdaftar.">
              <select value={f.pole} onChange={(e) => setF({ ...f, pole: e.target.value })}>
                <option value="">Tidak terkait tiang</option>
                {(poles ?? []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.pole_code}
                  </option>
                ))}
              </select>
            </Field>
            {!f.pole && (
              <>
                <div className="row2">
                  <Field label="Lintang">
                    <input inputMode="decimal" value={f.lat} onChange={(e) => setF({ ...f, lat: e.target.value })} />
                  </Field>
                  <Field label="Bujur">
                    <input inputMode="decimal" value={f.lon} onChange={(e) => setF({ ...f, lon: e.target.value })} />
                  </Field>
                </div>
                <button type="button" className="btn btn-sm" onClick={() => geo.locate((la, lo) => setF((x) => ({ ...x, lat: String(la), lon: String(lo) })))}>
                  Pakai lokasi perangkat
                </button>
                {geo.error && <p className="form-error">{geo.error}</p>}
              </>
            )}
          </>
        )}
        <Field label="Uraian" required>
          <textarea rows={3} minLength={3} required value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} placeholder="Kabel menjuntai setinggi kepala pengendara di depan pertokoan." />
        </Field>
        <div className="row2">
          <Field label="Tingkat bahaya">
            <select value={f.severity} onChange={(e) => setF({ ...f, severity: e.target.value as Severity })}>
              {Object.entries(SEVERITY_LABEL).map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Sumber laporan">
            <select value={f.source} onChange={(e) => setF({ ...f, source: e.target.value as HazardSource })}>
              {Object.entries(HAZARD_SOURCE_LABEL).map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <Field label="Nomor rujukan" hint="Nomor tiket Lapor! atau 112, bila ada.">
          <input value={f.ref} onChange={(e) => setF({ ...f, ref: e.target.value })} />
        </Field>
        <FormError message={error} />
      </form>
    </Modal>
  );
}

// ---- foto ------------------------------------------------------------------
export function UploadForm({ pole, onClose, onDone }: Done & { pole: Pole }) {
  const [file, setFile] = useState<File | null>(null);
  const [f, setF] = useState({ lighting: "day" as Lighting, takenAt: nowWib(), lat: String(pole.latitude), lon: String(pole.longitude) });
  const { busy, error, run, setError } = useAction();
  const geo = useGeolocation();

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return setError("Pilih foto JPEG atau PNG.");
    const form = new FormData();
    form.append("photo", file);
    form.append("lighting", f.lighting);
    if (f.takenAt) form.append("taken_at", fromWibInput(f.takenAt)!);
    if (f.lat && f.lon) {
      form.append("latitude", f.lat);
      form.append("longitude", f.lon);
    }
    const ok = await run(() => api.uploadCapture(pole.id, form));
    if (ok) onDone();
  }

  return (
    <Modal title={`Unggah foto · ${pole.pole_code}`} onClose={onClose} footer={<Footer busy={busy} label="Unggah" onClose={onClose} />}>
      <form id="modal-form" onSubmit={submit} className="form-stack">
        <Field label="Foto" required hint="JPEG atau PNG, maksimal 12 MB. Ambil siang dan malam supaya model diuji di dua kondisi cahaya.">
          <input type="file" accept="image/jpeg,image/png" capture="environment" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </Field>
        <fieldset className="radio-row">
          <legend>Kondisi cahaya</legend>
          {(["day", "night"] as Lighting[]).map((l) => (
            <label key={l} className="check">
              <input type="radio" name="lighting" checked={f.lighting === l} onChange={() => setF({ ...f, lighting: l })} />
              {LIGHTING_LABEL[l]}
            </label>
          ))}
        </fieldset>
        <Field label="Waktu pengambilan (WIB)">
          <input type="datetime-local" value={f.takenAt} onChange={(e) => setF({ ...f, takenAt: e.target.value })} />
        </Field>
        <div className="row2">
          <Field label="Geotag lintang">
            <input inputMode="decimal" value={f.lat} onChange={(e) => setF({ ...f, lat: e.target.value })} />
          </Field>
          <Field label="Geotag bujur">
            <input inputMode="decimal" value={f.lon} onChange={(e) => setF({ ...f, lon: e.target.value })} />
          </Field>
        </div>
        <button type="button" className="btn btn-sm" onClick={() => geo.locate((la, lo) => setF((x) => ({ ...x, lat: String(la), lon: String(lo) })))}>
          Pakai lokasi perangkat
        </button>
        {geo.error && <p className="form-error">{geo.error}</p>}
        <FormError message={error} />
      </form>
    </Modal>
  );
}

// ---- verifikasi ------------------------------------------------------------
export function VerifyModal({ pole, onClose, onDone }: Done & { pole: Pole }) {
  const [notes, setNotes] = useState("");
  const { busy, error, run } = useAction();
  const optical = pole.bundles.some((b) => b.classification?.needs_optical_check);
  const disputed = pole.bundles.some((b) => b.classification?.blocked_by_dispute);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const ok = await run(() => api.verify(pole.id, notes.trim() || null));
    if (ok) onDone();
  }

  return (
    <Modal title={`Verifikasi ${pole.pole_code}`} onClose={onClose} wide footer={<Footer busy={busy} label={`Kunci revisi ${pole.revision}`} onClose={onClose} />}>
      <form id="modal-form" onSubmit={submit} className="form-stack">
        <p>
          Verifikasi mengunci data tiang pada <strong>revisi {pole.revision}</strong>. Setelah dikunci, hasil di bawah menjadi kelas resmi. Perubahan data apa pun
          sesudahnya membatalkan status terverifikasi.
        </p>
        {pole.bundles.length === 0 && <Notice tone="warn">Tiang ini belum punya bundel tercatat.</Notice>}
        {optical && <Notice tone="warn">Ada bundel dengan sumber bukti bertentangan. Sebaiknya lakukan cek optik di kotak FAT/ODP sebelum mengunci.</Notice>}
        {disputed && <Notice tone="warn">Ada sanggahan terbuka. Bundel tersebut tidak akan masuk usulan turun sampai sanggahan selesai.</Notice>}
        <table className="table">
          <thead>
            <tr>
              <th>Bundel</th>
              <th>Hasil yang akan dikunci</th>
              <th>Alasan</th>
            </tr>
          </thead>
          <tbody>
            {pole.bundles.map((b) => (
              <tr key={b.id}>
                <td>
                  #{b.id}
                  {b.label_text && <div className="muted small">{b.label_text}</div>}
                </td>
                <td>{b.classification && <KlassBadge klass={b.classification.provisional} size="sm" />}</td>
                <td className="small">{b.classification?.reasons.filter((r) => !r.startsWith("Hasil sementara")).join(" ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="small">
          Kelas tiang setelah dikunci: <KlassBadge klass={pole.provisional} size="sm" /> ({KLASS_LABEL[pole.provisional].toLowerCase()} mengikuti bundel paling
          berhati-hati)
        </p>
        <Field label="Catatan verifikasi">
          <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Dicek di lapangan bersama tim." />
        </Field>
        <FormError message={error} />
      </form>
    </Modal>
  );
}

// ---- konfirmasi sederhana ----------------------------------------------------
export function ConfirmModal({
  title,
  label,
  children,
  onClose,
  onConfirm,
}: {
  title: string;
  label: string;
  children: React.ReactNode;
  onClose: () => void;
  onConfirm: () => Promise<unknown>;
}) {
  const { busy, error, run } = useAction();
  async function submit(e: FormEvent) {
    e.preventDefault();
    let success = false;
    await run(async () => {
      await onConfirm();
      success = true;
    });
    if (success) onClose();
  }
  return (
    <Modal title={title} onClose={onClose} footer={<Footer busy={busy} label={label} onClose={onClose} />}>
      <form id="modal-form" onSubmit={submit} className="form-stack">
        {children}
        <FormError message={error} />
      </form>
    </Modal>
  );
}

// ---- catatan tinjauan (terima/tolak klaim, selesaikan sanggahan) -------------
export function NoteModal({
  title,
  label,
  required,
  danger,
  intro,
  onClose,
  onSubmit,
}: {
  title: string;
  label: string;
  required?: boolean;
  danger?: boolean;
  intro?: React.ReactNode;
  onClose: () => void;
  onSubmit: (note: string) => Promise<unknown>;
}) {
  const [note, setNote] = useState("");
  const { busy, error, run } = useAction();
  async function submit(e: FormEvent) {
    e.preventDefault();
    let success = false;
    await run(async () => {
      await onSubmit(note.trim());
      success = true;
    });
    if (success) onClose();
  }
  return (
    <Modal title={title} onClose={onClose} footer={<Footer busy={busy} label={label} onClose={onClose} danger={danger} />}>
      <form id="modal-form" onSubmit={submit} className="form-stack">
        {intro}
        <Field label="Catatan" required={required}>
          <textarea rows={3} required={required} value={note} onChange={(e) => setNote(e.target.value)} />
        </Field>
        <FormError message={error} />
      </form>
    </Modal>
  );
}
