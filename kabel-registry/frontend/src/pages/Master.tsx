import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Chip, Empty, ErrorBox, Field, FormError, Loading, Modal, Notice, PageHeader, Tabs } from "../components/ui";
import { fmtDateTime, fromWibInput, toWibInput, windowState } from "../format";
import { useAction, useResource } from "../hooks";
import { OPERATOR_KIND_LABEL, ROLE_LABEL } from "../labels";
import type { Operator, Role, Segment } from "../types";

function Footer({ busy, label, onClose }: { busy: boolean; label: string; onClose: () => void }) {
  return (
    <>
      <button type="button" className="btn btn-ghost" onClick={onClose}>
        Batal
      </button>
      <button type="submit" form="master-form" className="btn btn-primary" disabled={busy}>
        {busy ? "Menyimpan…" : label}
      </button>
    </>
  );
}

const splitAliases = (s: string) =>
  s
    .split(",")
    .map((a) => a.trim())
    .filter(Boolean);

// ---- operator --------------------------------------------------------------
function OperatorModal({ op, onClose, onDone }: { op?: Operator; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState({ name: op?.name ?? "", kind: op?.kind ?? "major_isp", aliases: (op?.aliases ?? []).join(", "), contact: op?.contact ?? "" });
  const { busy, error, run } = useAction();
  async function submit(e: FormEvent) {
    e.preventDefault();
    const ok = op
      ? await run(() => api.updateOperator(op.id, { aliases: splitAliases(f.aliases), contact: f.contact.trim() || null }))
      : await run(() => api.createOperator({ name: f.name.trim(), kind: f.kind, aliases: splitAliases(f.aliases), contact: f.contact.trim() || null }));
    if (ok) onDone();
  }
  return (
    <Modal title={op ? `Ubah ${op.name}` : "Tambah operator"} onClose={onClose} footer={<Footer busy={busy} label="Simpan" onClose={onClose} />}>
      <form id="master-form" onSubmit={submit} className="form-stack">
        <Field label="Nama operator" required>
          <input value={f.name} disabled={!!op} onChange={(e) => setF({ ...f, name: e.target.value })} required />
        </Field>
        {!op && (
          <Field label="Jenis">
            <select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>
              {Object.entries(OPERATOR_KIND_LABEL).map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </select>
          </Field>
        )}
        <Field label="Alias tulisan label" hint="Pisahkan dengan koma. Dipakai mencocokkan teks label OCR ke operator, misalnya: ALFA, ALFANET.">
          <input value={f.aliases} onChange={(e) => setF({ ...f, aliases: e.target.value })} />
        </Field>
        <Field label="Kontak">
          <input value={f.contact} onChange={(e) => setF({ ...f, contact: e.target.value })} />
        </Field>
        <FormError message={error} />
      </form>
    </Modal>
  );
}

// ---- ruas & jendela klaim ----------------------------------------------------
function SegmentModal({ seg, poleCount, onClose, onDone }: { seg?: Segment; poleCount: number; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState({ name: seg?.name ?? "", start: toWibInput(seg?.claim_window_start), end: toWibInput(seg?.claim_window_end) });
  const { busy, error, run } = useAction();
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = { claim_window_start: fromWibInput(f.start), claim_window_end: fromWibInput(f.end) };
    const ok = seg ? await run(() => api.setClaimWindow(seg.id, body)) : await run(() => api.createSegment({ name: f.name.trim(), ...body }));
    if (ok) onDone();
  }
  return (
    <Modal title={seg ? `Jendela klaim · ${seg.name}` : "Tambah ruas"} onClose={onClose} footer={<Footer busy={busy} label="Simpan" onClose={onClose} />}>
      <form id="master-form" onSubmit={submit} className="form-stack">
        {!seg && (
          <Field label="Nama ruas" required>
            <input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required />
          </Field>
        )}
        <div className="row2">
          <Field label="Jendela klaim dibuka (WIB)">
            <input type="datetime-local" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} />
          </Field>
          <Field label="Jendela klaim ditutup (WIB)">
            <input type="datetime-local" value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} />
          </Field>
        </div>
        <p className="small muted">
          Setelah jendela tutup, bundel yang tidak diklaim dihitung punya satu sumber bukti bahwa kabel tidak dipakai. Panjang jendela adalah keputusan kebijakan Pemkot.
        </p>
        {seg && poleCount > 0 && (
          <Notice tone="warn">Mengubah jendela klaim mengubah dasar klasifikasi. Semua {poleCount} tiang di ruas ini perlu diverifikasi ulang.</Notice>
        )}
        <FormError message={error} />
      </form>
    </Modal>
  );
}

// ---- pengguna ----------------------------------------------------------------
function UserModal({ operators, onClose, onDone }: { operators: Operator[]; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState({ email: "", name: "", password: "", role: "officer" as Role, operator: "" });
  const { busy, error, run, setError } = useAction();
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (f.role === "operator" && !f.operator) return setError("Akun operator harus terhubung ke satu operator.");
    const ok = await run(() =>
      api.createUser({ email: f.email.trim(), name: f.name.trim(), password: f.password, role: f.role, operator_id: f.role === "operator" ? Number(f.operator) : null }),
    );
    if (ok) onDone();
  }
  return (
    <Modal title="Tambah pengguna" onClose={onClose} footer={<Footer busy={busy} label="Buat akun" onClose={onClose} />}>
      <form id="master-form" onSubmit={submit} className="form-stack">
        <Field label="Email" required>
          <input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} required />
        </Field>
        <Field label="Nama" required>
          <input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required />
        </Field>
        <Field label="Kata sandi awal" required hint="Minimal 8 karakter.">
          <input type="password" minLength={8} maxLength={72} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} required autoComplete="new-password" />
        </Field>
        <Field label="Peran">
          <select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value as Role })}>
            {(Object.keys(ROLE_LABEL) as Role[]).map((r) => (
              <option key={r} value={r}>
                {ROLE_LABEL[r]}
              </option>
            ))}
          </select>
        </Field>
        {f.role === "operator" && (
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
        <FormError message={error} />
      </form>
    </Modal>
  );
}

export default function Master() {
  const { can, user, operators, refreshOperators, operatorName } = useAuth();
  const isAdmin = user?.role === "admin";
  const [tab, setTab] = useState<"operators" | "segments" | "users">("operators");
  const segments = useResource(api.segments);
  const poles = useResource(() => api.poles());
  const users = useResource(async () => (isAdmin ? api.users() : []), [isAdmin]);
  const [modal, setModal] = useState<
    { k: "op"; op?: Operator } | { k: "seg"; seg?: Segment } | { k: "user" } | null
  >(null);
  const poleCount = (segId: number) => (poles.data ?? []).filter((p) => p.segment_id === segId).length;

  const close = () => setModal(null);

  return (
    <>
      <PageHeader title="Data master" subtitle="Operator dan alias labelnya, ruas jalan dan jendela klaimnya, serta akun pengguna." />
      <Tabs
        value={tab}
        onChange={setTab}
        options={[
          { value: "operators", label: `Operator (${operators.length})` },
          { value: "segments", label: `Ruas & jendela klaim (${segments.data?.length ?? 0})` },
          ...(isAdmin ? [{ value: "users" as const, label: `Pengguna (${users.data?.length ?? 0})` }] : []),
        ]}
      />

      {tab === "operators" && (
        <section>
          <div className="toolbar">
            {isAdmin && (
              <button className="btn btn-primary btn-sm" onClick={() => setModal({ k: "op" })}>
                Tambah operator
              </button>
            )}
            {!isAdmin && <span className="muted small">Operator baru dibuat oleh admin. Petugas dapat memperbarui alias dan kontak.</span>}
          </div>
          {operators.length === 0 ? (
            <Empty>Belum ada operator.</Empty>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Nama</th>
                    <th>Jenis</th>
                    <th>Alias label</th>
                    <th>Kontak</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {operators.map((o) => (
                    <tr key={o.id}>
                      <td className="strong">{o.name}</td>
                      <td>{OPERATOR_KIND_LABEL[o.kind] ?? o.kind}</td>
                      <td>
                        {o.aliases.map((a) => (
                          <Chip key={a}>{a}</Chip>
                        ))}
                      </td>
                      <td className="small">{o.contact ?? "–"}</td>
                      <td>
                        {can("officer") && (
                          <button className="btn btn-xs btn-ghost" onClick={() => setModal({ k: "op", op: o })}>
                            Ubah
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {tab === "segments" && (
        <section>
          <div className="toolbar">
            <button className="btn btn-primary btn-sm" onClick={() => setModal({ k: "seg" })}>
              Tambah ruas
            </button>
          </div>
          {segments.error && <ErrorBox message={segments.error} onRetry={segments.reload} />}
          {segments.loading && <Loading />}
          {segments.data && segments.data.length === 0 && <Empty>Belum ada ruas.</Empty>}
          {segments.data && segments.data.length > 0 && (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Ruas</th>
                    <th>Jendela klaim</th>
                    <th>Status</th>
                    <th className="num">Tiang</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {segments.data.map((s) => {
                    const st = windowState(s.claim_window_end, s.claim_window_start);
                    return (
                      <tr key={s.id}>
                        <td className="strong">{s.name}</td>
                        <td className="small">
                          {fmtDateTime(s.claim_window_start)} → {fmtDateTime(s.claim_window_end)}
                        </td>
                        <td>
                          {st === "open" && <Chip tone="ok">Buka</Chip>}
                          {st === "closed" && <Chip tone="danger">Tutup</Chip>}
                          {st === "upcoming" && <Chip tone="info">Belum dimulai</Chip>}
                          {st === "unset" && <Chip>Belum diatur</Chip>}
                        </td>
                        <td className="num">{poleCount(s.id)}</td>
                        <td>
                          <button className="btn btn-xs btn-ghost" onClick={() => setModal({ k: "seg", seg: s })}>
                            Atur jendela
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {tab === "users" && isAdmin && (
        <section>
          <div className="toolbar">
            <button className="btn btn-primary btn-sm" onClick={() => setModal({ k: "user" })}>
              Tambah pengguna
            </button>
          </div>
          {users.loading && <Loading />}
          {users.data && (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Nama</th>
                    <th>Email</th>
                    <th>Peran</th>
                    <th>Operator</th>
                  </tr>
                </thead>
                <tbody>
                  {users.data.map((u) => (
                    <tr key={u.id}>
                      <td className="strong">{u.name}</td>
                      <td className="small">{u.email}</td>
                      <td>{ROLE_LABEL[u.role]}</td>
                      <td className="small">{u.operator_id ? operatorName(u.operator_id) : "–"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {modal?.k === "op" && (
        <OperatorModal
          op={modal.op}
          onClose={close}
          onDone={() => {
            close();
            refreshOperators();
          }}
        />
      )}
      {modal?.k === "seg" && (
        <SegmentModal
          seg={modal.seg}
          poleCount={modal.seg ? poleCount(modal.seg.id) : 0}
          onClose={close}
          onDone={() => {
            close();
            segments.reload();
          }}
        />
      )}
      {modal?.k === "user" && (
        <UserModal
          operators={operators}
          onClose={close}
          onDone={() => {
            close();
            users.reload();
          }}
        />
      )}
    </>
  );
}
