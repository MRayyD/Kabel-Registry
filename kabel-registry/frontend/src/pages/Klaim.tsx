import { useState } from "react";
import { Link } from "react-router-dom";
import { api, mapLimit } from "../api";
import { useAuth } from "../auth";
import { NoteModal } from "../components/forms";
import { Chip, Empty, ErrorBox, Loading, PageHeader, Tabs } from "../components/ui";
import { fmtDate, fmtDateTime } from "../format";
import { useResource } from "../hooks";
import { CLAIM_STATE_LABEL, CLAIM_STATUS_LABEL } from "../labels";
import type { Claim, ClaimStatus } from "../types";

/** Peta bundle_id -> kode tiang. Petugas lewat /bundles, operator lewat portal. */
export function useBundlePoles(bundleIds: number[], isOperator: boolean) {
  const key = [...new Set(bundleIds)].sort((a, b) => a - b).join(",");
  return useResource(async () => {
    const ids = key ? key.split(",").map(Number) : [];
    const out: Record<number, { pole_id?: number; pole_code: string }> = {};
    if (!ids.length) return out;
    if (isOperator) {
      for (const p of await api.portal()) out[p.bundle_id] = { pole_code: p.pole_code };
      return out;
    }
    const poles = await api.poles();
    const code = Object.fromEntries(poles.map((p) => [p.id, p.pole_code]));
    const bundles = await mapLimit(ids, 6, (id) => api.bundle(id).catch(() => null));
    bundles.forEach((b) => b && (out[b.id] = { pole_id: b.pole_id, pole_code: code[b.pole_id] ?? `#${b.pole_id}` }));
    return out;
  }, [key, isOperator]);
}

export default function Klaim() {
  const { user, can, operatorName } = useAuth();
  const isOperator = user?.role === "operator";
  const staff = can("officer");
  const [status, setStatus] = useState<ClaimStatus | "">(isOperator ? "" : "submitted");
  const claims = useResource(() => api.claims(status), [status]);
  const where = useBundlePoles((claims.data ?? []).map((c) => c.bundle_id), isOperator);
  const [review, setReview] = useState<{ c: Claim; accept: boolean } | null>(null);

  return (
    <>
      <PageHeader
        title={isOperator ? "Riwayat klaim" : "Klaim operator"}
        subtitle={
          isOperator
            ? "Klaim yang diajukan organisasi Anda dan status tinjauannya."
            : "Klaim yang diterima dihitung sebagai pernyataan operator. Klaim yang baru diajukan pun sudah menahan bundel dari kelas hijau."
        }
      />
      <Tabs
        value={status}
        onChange={setStatus}
        options={[
          { value: "submitted", label: "Menunggu tinjauan" },
          { value: "accepted", label: "Diterima" },
          { value: "rejected", label: "Ditolak" },
          { value: "", label: "Semua" },
        ]}
      />
      {claims.error && <ErrorBox message={claims.error} onRetry={claims.reload} />}
      {claims.loading && <Loading />}
      {claims.data && claims.data.length === 0 && <Empty>Tidak ada klaim dengan status ini.</Empty>}
      {claims.data && claims.data.length > 0 && (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Klaim</th>
                <th>Tiang · bundel</th>
                {!isOperator && <th>Operator</th>}
                <th>Status kabel</th>
                <th>Bukti aktivitas</th>
                <th>Migrasi</th>
                <th>Tinjauan</th>
                {staff && <th />}
              </tr>
            </thead>
            <tbody>
              {claims.data.map((c) => {
                const w = where.data?.[c.bundle_id];
                return (
                  <tr key={c.id}>
                    <td>
                      #{c.id}
                      <div className="muted small nowrap">{fmtDateTime(c.created_at)}</div>
                    </td>
                    <td>
                      {w?.pole_id ? <Link to={`/bundel/${c.bundle_id}`}>{w.pole_code}</Link> : w?.pole_code ?? "–"} · #{c.bundle_id}
                    </td>
                    {!isOperator && <td>{operatorName(c.operator_id)}</td>}
                    <td>{CLAIM_STATE_LABEL[c.declared_state]}</td>
                    <td className="small">{c.proof ?? <span className="muted">tidak ada</span>}</td>
                    <td className="nowrap">{fmtDate(c.migration_date)}</td>
                    <td>
                      <Chip tone={c.status === "accepted" ? "ok" : c.status === "rejected" ? "danger" : "warn"}>{CLAIM_STATUS_LABEL[c.status]}</Chip>
                      {c.review_note && <div className="small muted">{c.review_note}</div>}
                    </td>
                    {staff && (
                      <td className="nowrap">
                        {c.status === "submitted" && (
                          <>
                            <button className="btn btn-xs" onClick={() => setReview({ c, accept: true })}>
                              Terima
                            </button>{" "}
                            <button className="btn btn-xs btn-ghost" onClick={() => setReview({ c, accept: false })}>
                              Tolak
                            </button>
                          </>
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
      {review && (
        <NoteModal
          title={`${review.accept ? "Terima" : "Tolak"} klaim #${review.c.id}`}
          label={review.accept ? "Terima klaim" : "Tolak klaim"}
          danger={!review.accept}
          intro={
            <p>
              {operatorName(review.c.operator_id)} menyatakan kabel <strong>{CLAIM_STATE_LABEL[review.c.declared_state].toLowerCase()}</strong>
              {review.c.proof ? <> dengan bukti “{review.c.proof}”</> : " tanpa bukti aktivitas"}.{" "}
              {review.accept ? "Bila bundel belum punya pemilik, operator ini dicatat sebagai pemilik." : "Klaim yang ditolak tidak dihitung sebagai bukti."}
            </p>
          }
          onClose={() => setReview(null)}
          onSubmit={async (note) => {
            await api.reviewClaim(review.c.id, review.accept, note || null);
            claims.reload();
          }}
        />
      )}
    </>
  );
}
