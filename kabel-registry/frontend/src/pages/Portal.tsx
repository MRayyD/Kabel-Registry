import { useMemo, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { ClaimForm, DisputeForm } from "../components/forms";
import { PoleMap, type MapPoint } from "../components/PoleMap";
import { Chip, Empty, ErrorBox, Loading, Notice, PageHeader, Tabs } from "../components/ui";
import { fmtDateTime } from "../format";
import { useResource } from "../hooks";
import { CLAIM_STATE_LABEL, CLAIM_STATUS_LABEL } from "../labels";
import type { PortalBundle } from "../types";

export default function Portal() {
  const { user, operatorName } = useAuth();
  const portal = useResource(api.portal);
  const [tab, setTab] = useState<"unclaimed" | "mine">("unclaimed");
  const [claiming, setClaiming] = useState<PortalBundle | null>(null);
  const [disputing, setDisputing] = useState<PortalBundle | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // yang jendela klaimnya masih buka ditampilkan lebih dulu, karena hanya itu yang masih bisa diklaim
  const rows = useMemo(
    () =>
      (portal.data ?? [])
        .filter((b) => b.ownership === tab)
        .sort((a, b) => Number(b.claim_window_open) - Number(a.claim_window_open) || a.pole_code.localeCompare(b.pole_code) || a.bundle_id - b.bundle_id),
    [portal.data, tab],
  );
  const counts = useMemo(
    () => ({
      unclaimed: (portal.data ?? []).filter((b) => b.ownership === "unclaimed").length,
      mine: (portal.data ?? []).filter((b) => b.ownership === "mine").length,
    }),
    [portal.data],
  );
  const points = useMemo<MapPoint[]>(() => {
    const byPole = new Map<string, PortalBundle[]>();
    rows.forEach((b) => byPole.set(b.pole_code, [...(byPole.get(b.pole_code) ?? []), b]));
    return [...byPole.entries()].map(([code, bs]) => ({
      id: code,
      lat: bs[0].latitude,
      lon: bs[0].longitude,
      // warna netral: kelas registri tidak ditampilkan ke operator
      klass: "pending" as const,
      label: code,
      tooltip: `${code} · ${bs.length} bundel`,
    }));
  }, [rows]);

  const done = (msg: string) => {
    setClaiming(null);
    setDisputing(null);
    setNotice(msg);
    portal.reload();
  };

  return (
    <>
      <PageHeader title={`Portal klaim · ${operatorName(user?.operator_id)}`} subtitle="Klaim bundel kabel milik organisasi Anda sebelum jendela klaim ruasnya ditutup." />
      <Notice title="Aturan klaim">
        Klaim diajukan per bundel pada tiang tertentu dan wajib menyertakan bukti aktivitas (jumlah pelanggan atau nomor port). Kabel yang dinyatakan aktif wajib punya tanggal
        rencana migrasi ke ducting. Bundel yang tidak diklaim sampai jendela klaim tutup dianggap terbengkalai dan dapat diusulkan turun.
      </Notice>
      {notice && (
        <Notice tone="info">
          {notice}{" "}
          <button className="link" onClick={() => setNotice(null)}>
            Tutup
          </button>
        </Notice>
      )}
      <Tabs
        value={tab}
        onChange={setTab}
        options={[
          { value: "unclaimed", label: `Belum bertuan (${counts.unclaimed})` },
          { value: "mine", label: `Milik kami (${counts.mine})` },
        ]}
      />
      {portal.error && <ErrorBox message={portal.error} onRetry={portal.reload} />}
      {portal.loading && <Loading />}
      {portal.data && rows.length === 0 && (
        <Empty>{tab === "unclaimed" ? "Tidak ada bundel belum bertuan saat ini." : "Belum ada bundel yang tercatat milik organisasi Anda."}</Empty>
      )}
      {rows.length > 0 && (
        <div className="grid-2 grid-2-wide">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Tiang</th>
                  <th>Label di lapangan</th>
                  <th>Jendela klaim</th>
                  <th>Klaim kami</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map((b) => (
                  <tr key={b.bundle_id}>
                    <td>
                      <strong className="nowrap">{b.pole_code}</strong>
                      <div className="small muted">
                        Bundel #{b.bundle_id}
                        {b.street_name ? ` · ${b.street_name}` : ""}
                      </div>
                    </td>
                    <td>{b.label_text ?? <span className="muted">Tanpa label</span>}</td>
                    <td className="small">
                      {b.claim_window_end ? (
                        b.claim_window_open ? (
                          <Chip tone="ok">Buka s.d. {fmtDateTime(b.claim_window_end)}</Chip>
                        ) : (
                          <Chip tone="danger">Tutup {fmtDateTime(b.claim_window_end)}</Chip>
                        )
                      ) : (
                        <span className="muted">Belum diatur</span>
                      )}
                    </td>
                    <td className="small">
                      {b.my_claims.length === 0 && <span className="muted">–</span>}
                      {b.my_claims.map((c) => (
                        <div key={c.id}>
                          {CLAIM_STATE_LABEL[c.state]} · <Chip tone={c.status === "accepted" ? "ok" : c.status === "rejected" ? "danger" : "warn"}>{CLAIM_STATUS_LABEL[c.status]}</Chip>
                        </div>
                      ))}
                    </td>
                    <td className="nowrap">
                      {b.claim_window_open ? (
                        <button className="btn btn-xs btn-primary" onClick={() => setClaiming(b)}>
                          Ajukan klaim
                        </button>
                      ) : (
                        <span className="muted small">Jendela tutup</span>
                      )}{" "}
                      {b.ownership === "mine" && (
                        <button className="btn btn-xs btn-ghost" onClick={() => setDisputing(b)}>
                          Sanggah
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="panel panel-flush">
            <PoleMap points={points} height={420} legend={false} />
          </div>
        </div>
      )}
      {claiming && (
        <ClaimForm
          asOperator
          bundleId={claiming.bundle_id}
          title={`Klaim bundel #${claiming.bundle_id} · ${claiming.pole_code}`}
          onClose={() => setClaiming(null)}
          onDone={() => done("Klaim terkirim. Petugas akan meninjau bukti yang Anda lampirkan.")}
        />
      )}
      {disputing && (
        <DisputeForm asOperator bundleId={disputing.bundle_id} onClose={() => setDisputing(null)} onDone={() => done("Sanggahan terkirim. Selama terbuka, bundel ini tidak masuk usulan turun.")} />
      )}
    </>
  );
}
