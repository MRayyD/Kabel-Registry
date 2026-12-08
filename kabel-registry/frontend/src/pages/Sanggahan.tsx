import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { NoteModal } from "../components/forms";
import { Chip, Empty, ErrorBox, Loading, PageHeader, Tabs } from "../components/ui";
import { fmtDateTime } from "../format";
import { useResource } from "../hooks";
import { DISPUTE_STATUS_LABEL } from "../labels";
import type { Dispute, DisputeStatus } from "../types";
import { useBundlePoles } from "./Klaim";

export default function Sanggahan() {
  const { user, can, operatorName } = useAuth();
  const isOperator = user?.role === "operator";
  const staff = can("officer");
  const [status, setStatus] = useState<DisputeStatus | "">("open");
  const disputes = useResource(() => api.disputes(status), [status]);
  const where = useBundlePoles((disputes.data ?? []).map((d) => d.bundle_id), isOperator);
  const [resolving, setResolving] = useState<Dispute | null>(null);

  return (
    <>
      <PageHeader
        title={isOperator ? "Sanggahan kami" : "Sanggahan"}
        subtitle="Selama sanggahan terbuka, bundel tidak akan masuk usulan turun walaupun kelasnya hijau."
      />
      <Tabs
        value={status}
        onChange={setStatus}
        options={[
          { value: "open", label: "Terbuka" },
          { value: "resolved", label: "Selesai" },
          { value: "", label: "Semua" },
        ]}
      />
      {disputes.error && <ErrorBox message={disputes.error} onRetry={disputes.reload} />}
      {disputes.loading && <Loading />}
      {disputes.data && disputes.data.length === 0 && <Empty>Tidak ada sanggahan dengan status ini.</Empty>}
      {disputes.data && disputes.data.length > 0 && (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Sanggahan</th>
                <th>Tiang · bundel</th>
                {!isOperator && <th>Operator</th>}
                <th>Alasan</th>
                <th>Status</th>
                {staff && <th />}
              </tr>
            </thead>
            <tbody>
              {disputes.data.map((d) => {
                const w = where.data?.[d.bundle_id];
                return (
                  <tr key={d.id}>
                    <td>
                      #{d.id}
                      <div className="muted small nowrap">{fmtDateTime(d.created_at)}</div>
                    </td>
                    <td>
                      {w?.pole_id ? <Link to={`/bundel/${d.bundle_id}`}>{w.pole_code}</Link> : w?.pole_code ?? "–"} · #{d.bundle_id}
                    </td>
                    {!isOperator && <td>{operatorName(d.operator_id)}</td>}
                    <td className="small">{d.reason}</td>
                    <td>
                      <Chip tone={d.status === "open" ? "warn" : "neutral"}>{DISPUTE_STATUS_LABEL[d.status]}</Chip>
                      {d.resolution_note && <div className="small muted">{d.resolution_note}</div>}
                      {d.resolved_at && <div className="small muted">{fmtDateTime(d.resolved_at)}</div>}
                    </td>
                    {staff && (
                      <td>
                        {d.status === "open" && (
                          <button className="btn btn-xs" onClick={() => setResolving(d)}>
                            Selesaikan
                          </button>
                        )}
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {resolving && (
        <NoteModal
          title={`Selesaikan sanggahan #${resolving.id}`}
          label="Tandai selesai"
          required
          intro={<p className="muted">Catat hasil pemeriksaan ulang. Bila status bundel perlu berubah, catat bukti baru di halaman tiangnya.</p>}
          onClose={() => setResolving(null)}
          onSubmit={async (note) => {
            await api.resolveDispute(resolving.id, note);
            disputes.reload();
          }}
        />
      )}
    </>
  );
}
