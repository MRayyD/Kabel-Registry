import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { CaptureViewer, useAuthImage } from "../components/Photo";
import { Empty, ErrorBox, Loading, PageHeader } from "../components/ui";
import { coord, fmtDateTime } from "../format";
import { useAction, useResource } from "../hooks";
import { ASSERTION_LABEL, EVIDENCE_LABEL } from "../labels";
import type { Capture, CutList } from "../types";

function MiniPhoto({ id, onOpen }: { id: number; onOpen: () => void }) {
  const { url } = useAuthImage(id);
  return (
    <button className="mini-photo" onClick={onOpen} aria-label={`Foto #${id}`}>
      {url ? <img src={url} alt={`Foto #${id}`} /> : <span>#{id}</span>}
    </button>
  );
}

function toCsv(list: CutList): string {
  const esc = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const head = ["kode_tiang", "bundel", "pemilik", "lintang", "bujur", "diverifikasi_wib", "alasan", "bukti", "foto"];
  const rows = list.items.map((i) => [
    i.pole_code,
    i.bundle_id,
    i.owner ?? "tidak diketahui",
    i.latitude,
    i.longitude,
    fmtDateTime(i.verified_at),
    i.reasons.join(" | "),
    i.evidence.map((e) => `${EVIDENCE_LABEL[e.type]}: ${ASSERTION_LABEL[e.assertion]}${e.detail ? ` (${e.detail})` : ""}`).join(" | "),
    i.photo_capture_ids.join(" "),
  ]);
  // titik koma dan BOM supaya terbaca rapi di Excel berbahasa Indonesia
  return "﻿" + [head, ...rows].map((r) => r.map(esc).join(";")).join("\r\n");
}

export default function Usulan() {
  const { user } = useAuth();
  const list = useResource(api.cutList);
  const [photo, setPhoto] = useState<number | null>(null);
  const cap = useAction();
  const [capture, setCapture] = useState<Capture | null>(null);

  async function openPhoto(id: number) {
    setPhoto(id);
    const c = await cap.run(async () => {
      const all = list.data?.items.find((i) => i.photo_capture_ids.includes(id));
      if (!all) return null;
      return (await api.captures(all.pole_id)).find((x) => x.id === id) ?? null;
    });
    setCapture(c ?? null);
  }

  function downloadCsv() {
    if (!list.data) return;
    const blob = new Blob([toCsv(list.data)], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `usulan-turun-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  if (list.error) return <ErrorBox message={list.error} onRetry={list.reload} />;
  if (!list.data) return <Loading />;
  const d = list.data;

  return (
    <div className="cutlist">
      <PageHeader
        title="Usulan bundel untuk diturunkan"
        subtitle={`${d.count} bundel · dibuat ${fmtDateTime(d.generated_at)}`}
        actions={
          <>
            <button className="btn btn-sm" onClick={downloadCsv} disabled={!d.count}>
              Unduh CSV
            </button>
            <button className="btn btn-sm btn-primary" onClick={() => window.print()} disabled={!d.count}>
              Cetak
            </button>
          </>
        }
      />

      <div className="print-only print-head">
        <h1>Usulan Bundel Kabel Udara untuk Diturunkan</h1>
        <p>
          Registri Kabel Udara Kota Bandung · {d.count} bundel · dicetak {new Date().toLocaleString("id-ID", { timeZone: "Asia/Jakarta" })} WIB oleh {user?.name}
        </p>
      </div>

      <div className="disclaimer" role="note">
        <strong>{d.disclaimer}</strong>
      </div>

      {d.count === 0 ? (
        <Empty>
          Belum ada bundel yang layak diusulkan. Bundel masuk ke sini bila kelasnya hijau, tiangnya sudah diverifikasi petugas, dan tidak ada sanggahan terbuka.
        </Empty>
      ) : (
        <div className="table-wrap">
          <table className="table cut-table">
            <thead>
              <tr>
                <th>No</th>
                <th>Tiang</th>
                <th>Pemilik</th>
                <th>Dasar usulan</th>
                <th>Bukti tercatat</th>
                <th className="no-print">Foto</th>
                <th className="print-only">Keputusan petugas</th>
              </tr>
            </thead>
            <tbody>
              {d.items.map((i, n) => (
                <tr key={i.bundle_id}>
                  <td>{n + 1}</td>
                  <td>
                    <Link to={`/tiang/${i.pole_id}#bundel-${i.bundle_id}`} className="strong">
                      {i.pole_code}
                    </Link>
                    <div className="small">Bundel #{i.bundle_id}</div>
                    <div className="small mono">{coord(i.latitude, i.longitude)}</div>
                    <div className="small muted">Diverifikasi {fmtDateTime(i.verified_at)}</div>
                  </td>
                  <td>{i.owner ?? <span className="muted">Tidak diketahui</span>}</td>
                  <td className="small">
                    {i.reasons.map((r, k) => (
                      <div key={k}>{r}</div>
                    ))}
                  </td>
                  <td className="small">
                    <ul className="plain-list">
                      {i.evidence.map((e, k) => (
                        <li key={k}>
                          <strong>{EVIDENCE_LABEL[e.type]}</strong>: {ASSERTION_LABEL[e.assertion].toLowerCase()}
                          {e.detail && <> · {e.detail}</>}
                        </li>
                      ))}
                    </ul>
                  </td>
                  <td className="no-print">
                    <div className="mini-photos">
                      {i.photo_capture_ids.slice(0, 2).map((id) => (
                        <MiniPhoto key={id} id={id} onOpen={() => openPhoto(id)} />
                      ))}
                      {i.photo_capture_ids.length === 0 && <span className="muted small">–</span>}
                    </div>
                  </td>
                  <td className="print-only decision-cell">
                    □ Diturunkan
                    <br />□ Ditunda
                    <br />
                    Paraf: ______
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="print-only print-foot">
        <div className="signatures">
          <div>
            Petugas lapangan
            <br />
            <br />
            <br />
            (________________________)
          </div>
          <div>
            Diskominfo Kota Bandung
            <br />
            <br />
            <br />
            (________________________)
          </div>
        </div>
      </div>

      {photo !== null && capture && (
        <CaptureViewer
          capture={capture}
          onClose={() => {
            setPhoto(null);
            setCapture(null);
          }}
        />
      )}
      {cap.error && <ErrorBox message={cap.error} />}
    </div>
  );
}
