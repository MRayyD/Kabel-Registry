import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { ConfirmModal, HazardForm } from "../components/forms";
import { PoleMap } from "../components/PoleMap";
import { Chip, Empty, ErrorBox, Loading, PageHeader, Tabs } from "../components/ui";
import { coord, fmtDateTime } from "../format";
import { useResource } from "../hooks";
import { HAZARD_SOURCE_LABEL, SEVERITY_LABEL } from "../labels";
import type { Hazard, HazardStatus } from "../types";

const SEV_ORDER = { high: 0, medium: 1, low: 2 };

export default function Aduan() {
  const { can } = useAuth();
  const staff = can("officer");
  const [status, setStatus] = useState<HazardStatus>("open");
  const hazards = useResource(() => api.hazards(status), [status]);
  const poles = useResource(() => api.poles());
  const [adding, setAdding] = useState(false);
  const [resolving, setResolving] = useState<Hazard | null>(null);
  const code = (id: number | null) => (id ? poles.data?.find((p) => p.id === id)?.pole_code ?? `#${id}` : null);
  const rows = [...(hazards.data ?? [])].sort((a, b) => SEV_ORDER[a.severity] - SEV_ORDER[b.severity] || b.id - a.id);

  return (
    <>
      <PageHeader
        title="Aduan keselamatan"
        subtitle="Kabel menjuntai ke badan jalan ditangani sebagai urusan keselamatan, terpisah dari klasifikasi. Sistem mencatat, tidak menunda."
        actions={
          staff && (
            <button className="btn btn-danger" onClick={() => setAdding(true)}>
              Catat aduan
            </button>
          )
        }
      />
      <Tabs
        value={status}
        onChange={setStatus}
        options={[
          { value: "open", label: "Terbuka" },
          { value: "resolved", label: "Selesai" },
        ]}
      />
      {hazards.error && <ErrorBox message={hazards.error} onRetry={hazards.reload} />}
      {hazards.loading && <Loading />}
      {hazards.data && rows.length === 0 && <Empty>{status === "open" ? "Tidak ada aduan keselamatan terbuka." : "Belum ada aduan yang diselesaikan."}</Empty>}
      {rows.length > 0 && (
        <div className="grid-2 grid-2-wide">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Tingkat</th>
                  <th>Uraian</th>
                  <th>Lokasi</th>
                  <th>Sumber</th>
                  <th>Dicatat</th>
                  {staff && status === "open" && <th />}
                </tr>
              </thead>
              <tbody>
                {rows.map((h) => (
                  <tr key={h.id}>
                    <td>
                      <Chip tone={h.severity === "high" ? "danger" : h.severity === "medium" ? "warn" : "neutral"}>{SEVERITY_LABEL[h.severity]}</Chip>
                    </td>
                    <td className="small">{h.description}</td>
                    <td className="small">
                      {h.pole_id ? <Link to={`/tiang/${h.pole_id}`} className="nowrap">{code(h.pole_id)}</Link> : h.latitude !== null ? <span className="mono">{coord(h.latitude, h.longitude!)}</span> : "–"}
                    </td>
                    <td className="small">
                      {HAZARD_SOURCE_LABEL[h.source]}
                      {h.external_ref && <div className="muted">{h.external_ref}</div>}
                    </td>
                    <td className="small nowrap">
                      {fmtDateTime(h.created_at)}
                      {h.resolved_at && <div className="muted">selesai {fmtDateTime(h.resolved_at)}</div>}
                    </td>
                    {staff && status === "open" && (
                      <td>
                        <button className="btn btn-xs" onClick={() => setResolving(h)}>
                          Selesai
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="panel panel-flush">
            <PoleMap points={[]} hazards={rows} height={420} />
          </div>
        </div>
      )}
      {adding && <HazardForm poles={poles.data ?? []} onClose={() => setAdding(false)} onDone={() => (setAdding(false), hazards.reload())} />}
      {resolving && (
        <ConfirmModal
          title="Tandai aduan selesai"
          label="Tandai selesai"
          onClose={() => setResolving(null)}
          onConfirm={async () => {
            await api.resolveHazard(resolving.id);
            hazards.reload();
          }}
        >
          <p>{resolving.description}</p>
          <p className="muted small">Pastikan kabel sudah diamankan di lapangan sebelum menandai selesai.</p>
        </ConfirmModal>
      )}
    </>
  );
}
