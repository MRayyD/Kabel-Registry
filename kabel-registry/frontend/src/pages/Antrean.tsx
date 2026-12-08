import { Link } from "react-router-dom";
import { api } from "../api";
import { Chip, Confidence, Empty, ErrorBox, KlassBadge, Loading, PageHeader } from "../components/ui";
import { useResource } from "../hooks";
import { LOW_CONFIDENCE } from "../labels";

export default function Antrean() {
  const q = useResource(api.queue);
  const segments = useResource(api.segments);
  const segName = (id: number | null) => segments.data?.find((s) => s.id === id)?.name ?? "–";

  return (
    <>
      <PageHeader
        title="Antrean verifikasi"
        subtitle="Tiang yang belum terverifikasi, diurutkan: aduan keselamatan terbuka dulu, lalu keyakinan deteksi model terendah, lalu yang paling lama menunggu."
        actions={
          <button className="btn btn-sm" onClick={q.reload}>
            Muat ulang
          </button>
        }
      />
      {q.error && <ErrorBox message={q.error} onRetry={q.reload} />}
      {q.loading && <Loading />}
      {q.data && q.data.length === 0 && <Empty>Semua tiang sudah terverifikasi. Tidak ada antrean.</Empty>}
      {q.data && q.data.length > 0 && (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th className="num">#</th>
                <th>Tiang</th>
                <th>Ruas</th>
                <th>Alasan prioritas</th>
                <th>Keyakinan deteksi terendah</th>
                <th>Hasil sementara</th>
                <th className="num">Bundel</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {q.data.map((p, i) => (
                <tr key={p.id}>
                  <td className="num muted">{i + 1}</td>
                  <td>
                    <Link to={`/tiang/${p.id}`} className="strong">
                      {p.pole_code}
                    </Link>
                  </td>
                  <td className="small">{segName(p.segment_id)}</td>
                  <td>
                    {p.has_open_hazard ? (
                      <Chip tone="danger">Aduan keselamatan terbuka</Chip>
                    ) : p.min_detection_confidence !== null && p.min_detection_confidence < LOW_CONFIDENCE ? (
                      <Chip tone="warn">Deteksi model ragu</Chip>
                    ) : p.bundle_count === 0 ? (
                      <Chip>Belum ada bundel</Chip>
                    ) : (
                      <span className="muted small">Urutan waktu</span>
                    )}
                  </td>
                  <td>
                    <Confidence value={p.min_detection_confidence} threshold={LOW_CONFIDENCE} />
                  </td>
                  <td>
                    <KlassBadge klass={p.provisional} size="sm" />
                  </td>
                  <td className="num">{p.bundle_count}</td>
                  <td>
                    <Link to={`/tiang/${p.id}`} className="btn btn-xs">
                      Periksa
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
