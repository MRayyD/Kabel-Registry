import { useMemo, useState } from "react";
import { api } from "../api";
import { PoleMap, type MapPoint } from "../components/PoleMap";
import { ClassBar, ErrorBox, Loading, Notice, PageHeader, StatCard } from "../components/ui";
import { pct } from "../format";
import { useResource } from "../hooks";

export default function Ringkasan() {
  const [loadedAt, setLoadedAt] = useState(new Date());
  const s = useResource(api.summary, [loadedAt]);
  const poles = useResource(() => api.poles(), [loadedAt]);
  const hazards = useResource(() => api.hazards("open"), [loadedAt]);

  const points = useMemo<MapPoint[]>(
    () =>
      (poles.data ?? []).map((p) => ({
        id: p.id,
        lat: p.latitude,
        lon: p.longitude,
        klass: p.klass,
        label: p.pole_code,
        verified: p.human_verified,
        href: `/tiang/${p.id}`,
        detail: <div className="muted">{p.bundle_count} bundel</div>,
      })),
    [poles.data],
  );

  if (s.error) return <ErrorBox message={s.error} onRetry={s.reload} />;
  if (!s.data) return <Loading />;
  const d = s.data;
  const day = d.captures_by_lighting.day ?? 0;
  const night = d.captures_by_lighting.night ?? 0;

  return (
    <>
      <PageHeader
        title="Ringkasan registri"
        subtitle={`Diperbarui ${loadedAt.toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" })} WIB`}
        actions={
          <button className="btn btn-sm" onClick={() => setLoadedAt(new Date())}>
            Muat ulang
          </button>
        }
      />

      <section className="stats stats-6">
        <StatCard label="Tiang terdaftar" value={d.poles_total} sub={`${d.poles_human_verified} terverifikasi petugas (${pct(d.poles_human_verified, d.poles_total)})`} to="/tiang" />
        <StatCard label="Bundel layak diusulkan turun" value={d.bundles_proposable_for_removal} sub="Hijau, terverifikasi, tanpa sanggahan" to="/usulan" tone="ok" />
        <StatCard label="Perlu cek optik" value={d.bundles_needing_optical_check} sub="Sumber bukti bertentangan" tone={d.bundles_needing_optical_check ? "warn" : undefined} />
        <StatCard label="Diblokir sanggahan" value={d.bundles_blocked_by_dispute} sub={`${d.disputes_open} sanggahan terbuka`} to="/sanggahan" tone={d.bundles_blocked_by_dispute ? "warn" : undefined} />
        <StatCard label="Klaim menunggu tinjauan" value={d.claims_awaiting_review} sub="Klaim operator yang belum diperiksa" to="/klaim" tone={d.claims_awaiting_review ? "warn" : undefined} />
        <StatCard label="Aduan keselamatan terbuka" value={d.hazards_open} sub="Ditangani di luar klasifikasi" to="/aduan" tone={d.hazards_open ? "danger" : undefined} />
      </section>

      <section className="grid-2">
        <div className="panel">
          <h2>Sebaran kelas</h2>
          <ClassBar title="Tiang (kelas resmi)" counts={d.poles_by_class} />
          <ClassBar title="Bundel (kelas resmi)" counts={d.bundles_by_class} />
          <p className="small">
            Kelas tiang mengikuti bundel paling berhati-hati di tiang itu. Tiang yang datanya berubah sejak verifikasi terakhir kembali ke <em>menunggu verifikasi</em>.
          </p>
          <h3>Foto lapangan</h3>
          <div className="lighting">
            <div>
              <span className="big-num">{day}</span> siang
            </div>
            <div>
              <span className="big-num">{night}</span> malam
            </div>
          </div>
          <Notice>Hijau berarti layak <strong>diusulkan</strong> turun, bukan perintah potong. Keputusan akhir ada pada petugas dan Diskominfo.</Notice>
        </div>
        <div className="panel panel-flush">
          {poles.loading ? <Loading /> : <PoleMap points={points} hazards={hazards.data ?? []} height={520} />}
        </div>
      </section>
    </>
  );
}
