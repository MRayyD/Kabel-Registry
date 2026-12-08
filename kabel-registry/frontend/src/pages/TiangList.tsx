import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { PoleForm } from "../components/forms";
import { Chip, Empty, ErrorBox, KlassPair, Loading, PageHeader } from "../components/ui";
import { useResource } from "../hooks";
import { KLASS_LABEL, KLASS_ORDER } from "../labels";
import type { Klass } from "../types";

export default function TiangList() {
  const { can } = useAuth();
  const nav = useNavigate();
  const poles = useResource(() => api.poles());
  const segments = useResource(api.segments);
  const [segment, setSegment] = useState("");
  const [klass, setKlass] = useState<Klass | "">("");
  const [q, setQ] = useState("");
  const [onlyUnverified, setOnlyUnverified] = useState(false);
  const [adding, setAdding] = useState(false);

  const segName = (id: number | null) => segments.data?.find((s) => s.id === id)?.name ?? "–";
  const rows = useMemo(
    () =>
      (poles.data ?? []).filter(
        (p) =>
          (!segment || String(p.segment_id) === segment) &&
          (!klass || p.klass === klass) &&
          (!q || p.pole_code.toLowerCase().includes(q.toLowerCase())) &&
          (!onlyUnverified || !p.human_verified),
      ),
    [poles.data, segment, klass, q, onlyUnverified],
  );

  return (
    <>
      <PageHeader
        title="Tiang"
        subtitle="Inventaris tiang dan status klasifikasinya."
        actions={
          can("officer") && (
            <button className="btn btn-primary" onClick={() => setAdding(true)}>
              Tambah tiang
            </button>
          )
        }
      />
      <div className="toolbar">
        <input type="search" placeholder="Cari kode tiang" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Cari kode tiang" />
        <select value={segment} onChange={(e) => setSegment(e.target.value)} aria-label="Ruas">
          <option value="">Semua ruas</option>
          {(segments.data ?? []).map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
        <select value={klass} onChange={(e) => setKlass(e.target.value as Klass | "")} aria-label="Kelas">
          <option value="">Semua kelas</option>
          {KLASS_ORDER.map((k) => (
            <option key={k} value={k}>
              {KLASS_LABEL[k]}
            </option>
          ))}
        </select>
        <label className="check">
          <input type="checkbox" checked={onlyUnverified} onChange={() => setOnlyUnverified((v) => !v)} /> Hanya yang belum diverifikasi
        </label>
        <span className="muted small toolbar-count">{rows.length} tiang</span>
      </div>

      {poles.error && <ErrorBox message={poles.error} onRetry={poles.reload} />}
      {poles.loading && <Loading />}
      {!poles.loading && rows.length === 0 && <Empty>Tidak ada tiang yang cocok dengan saringan.</Empty>}
      {rows.length > 0 && (
        <div className="table-wrap">
          <table className="table hover">
            <thead>
              <tr>
                <th>Kode</th>
                <th>Ruas</th>
                <th>Kelas</th>
                <th>Verifikasi</th>
                <th className="num">Bundel</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.id} onClick={() => nav(`/tiang/${p.id}`)} className="clickable">
                  <td>
                    <Link to={`/tiang/${p.id}`} onClick={(e) => e.stopPropagation()} className="strong">
                      {p.pole_code}
                    </Link>
                  </td>
                  <td className="small">{segName(p.segment_id)}</td>
                  <td>
                    <KlassPair klass={p.klass} provisional={p.provisional} />
                  </td>
                  <td>{p.human_verified ? <Chip tone="ok">Terverifikasi</Chip> : <Chip>Belum</Chip>}</td>
                  <td className="num">{p.bundle_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {adding && <PoleForm segments={segments.data ?? []} onClose={() => setAdding(false)} onDone={(p) => nav(`/tiang/${p.id}`)} />}
    </>
  );
}
