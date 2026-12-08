import { useEffect, useState } from "react";
import { api } from "../api";
import { useResource } from "../hooks";
import { DETECTION_LABEL, LIGHTING_LABEL, LOW_CONFIDENCE } from "../labels";
import { fmtDateTime } from "../format";
import type { Capture } from "../types";
import { Confidence, Loading, Modal } from "./ui";

/** Foto butuh header Authorization, jadi diambil sebagai blob lalu ditampilkan lewat object URL. */
export function useAuthImage(captureId: number | null) {
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (captureId === null) return;
    let objectUrl: string | null = null;
    let alive = true;
    setFailed(false);
    api.photo(captureId).then(
      (blob) => {
        if (!alive) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      },
      () => alive && setFailed(true),
    );
    return () => {
      alive = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [captureId]);
  return { url, failed };
}

export function Thumb({ capture, onOpen }: { capture: Capture; onOpen: () => void }) {
  const { url, failed } = useAuthImage(capture.id);
  return (
    <button className="thumb" onClick={onOpen} aria-label={`Buka foto #${capture.id}`}>
      {url ? <img src={url} alt={`Foto tiang #${capture.id}`} /> : <span className="thumb-ph">{failed ? "Foto tidak tersedia" : "Memuat…"}</span>}
      <span className={`thumb-tag light-${capture.lighting}`}>{LIGHTING_LABEL[capture.lighting]}</span>
    </button>
  );
}

const KIND_COLOR: Record<string, string> = { pole: "#2f6f8f", fat: "#7a4fa0", bundle: "#c45a1c", label: "#b08a00" };

/** Foto dengan kotak deteksi model. Deteksi hanya masukan, bukan bukti. */
export function CaptureViewer({ capture, onClose }: { capture: Capture; onClose: () => void }) {
  const { url, failed } = useAuthImage(capture.id);
  const dets = useResource(() => api.detections(capture.id), [capture.id]);
  const [hidden, setHidden] = useState<Record<string, boolean>>({});
  const list = dets.data ?? [];
  const kinds = [...new Set(list.map((d) => d.kind))];

  return (
    <Modal title={`Foto #${capture.id} · ${LIGHTING_LABEL[capture.lighting]}`} onClose={onClose} wide>
      <div className="viewer">
        <div className="viewer-img">
          {url ? (
            <div className="det-stage">
              <img src={url} alt={`Foto tiang #${capture.id}`} />
              {list
                .filter((d) => d.x !== null && d.y !== null && d.w !== null && d.h !== null && !hidden[d.kind])
                .map((d) => (
                  <div
                    key={d.id}
                    className={`det-box${d.confidence < LOW_CONFIDENCE ? " det-low" : ""}`}
                    style={{
                      left: `${d.x! * 100}%`,
                      top: `${d.y! * 100}%`,
                      width: `${d.w! * 100}%`,
                      height: `${d.h! * 100}%`,
                      borderColor: KIND_COLOR[d.kind],
                    }}
                    title={`${DETECTION_LABEL[d.kind]} ${d.confidence.toFixed(2)}`}
                  >
                    <span style={{ background: KIND_COLOR[d.kind] }}>
                      {DETECTION_LABEL[d.kind]} {d.confidence.toFixed(2)}
                    </span>
                  </div>
                ))}
            </div>
          ) : (
            <div className="thumb-ph big">{failed ? "Foto tidak tersedia" : "Memuat foto…"}</div>
          )}
        </div>
        <aside className="viewer-side">
          <dl className="kv">
            <dt>Diambil</dt>
            <dd>{fmtDateTime(capture.taken_at)}</dd>
            <dt>Diunggah</dt>
            <dd>{fmtDateTime(capture.created_at)}</dd>
            <dt>Geotag</dt>
            <dd>{capture.latitude !== null ? `${capture.latitude.toFixed(5)}, ${capture.longitude?.toFixed(5)}` : "–"}</dd>
            <dt>Ukuran</dt>
            <dd>{(capture.size_bytes / 1024).toFixed(0)} KB</dd>
          </dl>
          <h3>Deteksi model</h3>
          <p className="muted small">Hasil model hanya membantu menghitung dan memprioritaskan. Tidak pernah dihitung sebagai bukti.</p>
          {dets.loading && <Loading />}
          {!dets.loading && list.length === 0 && <p className="muted">Belum ada hasil deteksi untuk foto ini.</p>}
          {kinds.length > 0 && (
            <div className="det-filters">
              {kinds.map((k) => (
                <label key={k} className="check">
                  <input type="checkbox" checked={!hidden[k]} onChange={() => setHidden((h) => ({ ...h, [k]: !h[k] }))} />
                  <span className="legend-swatch" style={{ background: KIND_COLOR[k] }} />
                  {DETECTION_LABEL[k]} ({list.filter((d) => d.kind === k).length})
                </label>
              ))}
            </div>
          )}
          {list.length > 0 && (
            <table className="table compact">
              <thead>
                <tr>
                  <th>Objek</th>
                  <th>Keyakinan</th>
                  <th>Teks OCR</th>
                </tr>
              </thead>
              <tbody>
                {list.map((d) => (
                  <tr key={d.id}>
                    <td>{DETECTION_LABEL[d.kind]}</td>
                    <td>
                      <Confidence value={d.confidence} threshold={LOW_CONFIDENCE} />
                    </td>
                    <td>{d.ocr_text ?? "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {list[0]?.model_version && <p className="muted small">Model: {list[0].model_version}</p>}
        </aside>
      </div>
    </Modal>
  );
}
