import { useMemo, useState } from "react";
import { api } from "../api";
import { PoleMap, type MapPoint } from "../components/PoleMap";
import { ErrorBox, KlassBadge, Loading, PageHeader } from "../components/ui";
import { useAction, useResource } from "../hooks";
import { KLASS_LABEL, KLASS_ORDER } from "../labels";
import type { Klass } from "../types";

export default function Peta() {
  const poles = useResource(() => api.poles());
  const segments = useResource(api.segments);
  const hazards = useResource(() => api.hazards("open"));
  const [segment, setSegment] = useState("");
  const [shown, setShown] = useState<Record<Klass, boolean>>({ green: true, yellow: true, red: true, pending: true });
  const [mode, setMode] = useState<"official" | "provisional">("official");
  const [showHazards, setShowHazards] = useState(true);
  const dl = useAction();

  const points = useMemo<MapPoint[]>(() => {
    return (poles.data ?? [])
      .filter((p) => !segment || String(p.segment_id) === segment)
      .map((p) => ({ p, k: mode === "official" ? p.klass : p.provisional }))
      .filter(({ k }) => shown[k])
      .map(({ p, k }) => ({
        id: p.id,
        lat: p.latitude,
        lon: p.longitude,
        klass: k,
        label: p.pole_code,
        verified: p.human_verified,
        href: `/tiang/${p.id}`,
        detail: (
          <div className="muted">
            {p.bundle_count} bundel · {p.human_verified ? "terverifikasi" : "belum diverifikasi"}
            {mode === "provisional" && p.klass === "pending" && <div>Kelas resmi: menunggu verifikasi</div>}
          </div>
        ),
      }));
  }, [poles.data, segment, shown, mode]);

  const counts = useMemo(() => {
    const c: Record<Klass, number> = { green: 0, yellow: 0, red: 0, pending: 0 };
    for (const p of poles.data ?? []) if (!segment || String(p.segment_id) === segment) c[mode === "official" ? p.klass : p.provisional]++;
    return c;
  }, [poles.data, segment, mode]);

  async function downloadGeojson() {
    const data = await dl.run(api.geojson);
    if (!data) return;
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/geo+json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `registri-kabel-${new Date().toISOString().slice(0, 10)}.geojson`;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  if (poles.error) return <ErrorBox message={poles.error} onRetry={poles.reload} />;

  return (
    <>
      <PageHeader
        title="Peta tiang"
        subtitle="Warna titik menunjukkan kelas tiang. Klik titik untuk membuka detailnya."
        actions={
          <button className="btn btn-sm" onClick={downloadGeojson} disabled={dl.busy}>
            Unduh GeoJSON
          </button>
        }
      />
      <div className="toolbar">
        <select value={segment} onChange={(e) => setSegment(e.target.value)} aria-label="Ruas">
          <option value="">Semua ruas</option>
          {(segments.data ?? []).map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
        <div className="seg-toggle" role="group" aria-label="Mode warna">
          <button className={mode === "official" ? "on" : ""} onClick={() => setMode("official")}>
            Kelas resmi
          </button>
          <button className={mode === "provisional" ? "on" : ""} onClick={() => setMode("provisional")} title="Hasil aturan sebelum diverifikasi petugas">
            Hasil sementara
          </button>
        </div>
        {KLASS_ORDER.filter((k) => mode === "official" || k !== "pending").map((k) => (
          <label key={k} className="check">
            <input type="checkbox" checked={shown[k]} onChange={() => setShown((s) => ({ ...s, [k]: !s[k] }))} />
            <KlassBadge klass={k} size="sm" /> {counts[k]}
          </label>
        ))}
        <label className="check">
          <input type="checkbox" checked={showHazards} onChange={() => setShowHazards((v) => !v)} />
          Aduan keselamatan ({hazards.data?.length ?? 0})
        </label>
      </div>
      {dl.error && <ErrorBox message={dl.error} />}
      {mode === "provisional" && (
        <p className="small muted">
          Mode hasil sementara memperlihatkan kelas yang <em>akan</em> berlaku setelah petugas memverifikasi. Belum menjadi dasar keputusan. {KLASS_LABEL.pending} tidak
          ditampilkan di mode ini.
        </p>
      )}
      <div className="panel panel-flush">
        {poles.loading ? <Loading /> : <PoleMap points={points} hazards={showHazards ? hazards.data ?? [] : []} height="calc(100vh - 260px)" />}
      </div>
    </>
  );
}
