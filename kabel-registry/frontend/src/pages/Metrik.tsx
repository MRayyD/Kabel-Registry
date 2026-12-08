import { Link } from "react-router-dom";
import { api, mapLimit } from "../api";
import { ErrorBox, Loading, Notice, PageHeader, StatCard } from "../components/ui";
import { num, pct } from "../format";
import { useResource } from "../hooks";
import { DETECTION_LABEL, LIGHTING_LABEL, LOW_CONFIDENCE, OWNER_ACCEPT, OWNER_SOURCE_LABEL } from "../labels";
import type { Capture, Detection, Lighting, Pole, Summary } from "../types";

interface Data {
  summary: Summary;
  poles: Pole[];
  captures: (Capture & { dets: Detection[] })[];
}

const mean = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : NaN);

export default function Metrik() {
  const r = useResource<Data>(async () => {
    const [summary, briefs] = await Promise.all([api.summary(), api.poles()]);
    const poles = await mapLimit(briefs, 6, (b) => api.pole(b.id));
    const caps = (await mapLimit(briefs, 6, (b) => api.captures(b.id))).flat();
    const dets = await mapLimit(caps, 6, (c) => api.detections(c.id));
    return { summary, poles, captures: caps.map((c, i) => ({ ...c, dets: dets[i] })) };
  });

  if (r.error) return <ErrorBox message={r.error} onRetry={r.reload} />;
  if (!r.data) return <Loading label="Menghitung metrik dari seluruh tiang, foto, dan deteksi…" />;
  const { summary, poles, captures } = r.data;
  const demo = poles.some((p) => p.pole_code.startsWith("DEMO-"));

  // Cakupan identifikasi pemilik
  const bundles = poles.flatMap((p) => p.bundles);
  const bySource: Record<string, number> = { ocr: 0, manual: 0, claim: 0, none: 0 };
  bundles.forEach((b) => (bySource[b.owner_operator_id ? b.owner_source ?? "manual" : "none"] += 1));
  const ownerless = bySource.none;

  // OCR label
  const labelled = bundles.filter((b) => b.label_text && b.ocr_confidence !== null);
  const ocrLow = labelled.filter((b) => (b.ocr_confidence ?? 0) < OWNER_ACCEPT).length;

  // Deteksi model per kondisi cahaya
  const lights: Lighting[] = ["day", "night"];
  const poleBundles = Object.fromEntries(poles.map((p) => [p.id, p.bundles.length]));
  const perLight = lights.map((l) => {
    const cs = captures.filter((c) => c.lighting === l && c.dets.length > 0);
    const ds = cs.flatMap((c) => c.dets);
    const countErr = cs.map((c) => Math.abs(c.dets.filter((d) => d.kind === "bundle").length - (poleBundles[c.pole_id] ?? 0)));
    return {
      l,
      photos: captures.filter((c) => c.lighting === l).length,
      withDets: cs.length,
      dets: ds.length,
      meanConf: mean(ds.map((d) => d.confidence)),
      low: ds.filter((d) => d.confidence < LOW_CONFIDENCE).length,
      mae: mean(countErr),
      exact: countErr.filter((e) => e === 0).length,
      byKind: (["pole", "fat", "bundle", "label"] as const).map((k) => {
        const kd = ds.filter((d) => d.kind === k);
        return { k, n: kd.length, mean: mean(kd.map((d) => d.confidence)), low: kd.filter((d) => d.confidence < LOW_CONFIDENCE).length };
      }),
    };
  });

  const green = summary.bundles_by_class.green ?? 0;

  return (
    <>
      <PageHeader
        title="Metrik uji prototipe"
        subtitle="Metrik dari Laporan Progres Tahap I, dihitung dari data yang ada di registri saat ini."
        actions={
          <button className="btn btn-sm" onClick={r.reload}>
            Hitung ulang
          </button>
        }
      />
      {demo && (
        <Notice tone="warn" title="Sedang memakai data contoh">
          Registri berisi tiang berkode DEMO-. Angka di halaman ini hanya ilustrasi cara metrik dihitung, bukan hasil uji lapangan.
        </Notice>
      )}

      <h2 className="section-title">Metrik utama</h2>
      <section className="stats stats-4">
        <StatCard
          label="False positive rate kelas hijau"
          value="Belum dapat dihitung"
          sub={`Butuh pemeriksaan ulang ${green} bundel hijau bersama operator. Target mendekati nol.`}
          tone="warn"
        />
        <StatCard label="Bundel tanpa pemilik tertelusur" value={pct(ownerless, bundles.length, 1)} sub={`${ownerless} dari ${bundles.length} bundel. Ukuran besarnya masalah.`} />
        <StatCard label="Tiang terverifikasi" value={pct(summary.poles_human_verified, summary.poles_total)} sub={`${summary.poles_human_verified} dari ${summary.poles_total} tiang`} to="/antrean" />
        <StatCard label="Waktu per tiang" value="Belum dicatat" sub="Ukur dengan stopwatch di lapangan, bandingkan dengan pencatatan manual." />
      </section>

      <div className="grid-2">
        <section className="panel">
          <h2>Cakupan identifikasi pemilik</h2>
          <p className="small muted">Asal pemilik yang tercatat di tiap bundel. Klaim yang belum ditinjau belum dihitung di sini.</p>
          <table className="table">
            <tbody>
              {(["ocr", "manual", "claim"] as const).map((s) => (
                <tr key={s}>
                  <td>Pemilik {OWNER_SOURCE_LABEL[s]}</td>
                  <td className="num">{bySource[s]}</td>
                  <td className="num muted">{pct(bySource[s], bundles.length)}</td>
                </tr>
              ))}
              <tr className="strong-row">
                <td>Tanpa pemilik</td>
                <td className="num">{ownerless}</td>
                <td className="num">{pct(ownerless, bundles.length)}</td>
              </tr>
            </tbody>
          </table>
          <h3>Pembacaan label (OCR)</h3>
          <dl className="kv">
            <dt>Bundel berlabel terbaca</dt>
            <dd>{labelled.length}</dd>
            <dt>Rata-rata keyakinan OCR</dt>
            <dd>{num(mean(labelled.map((b) => b.ocr_confidence!)))}</dd>
            <dt>Di bawah ambang {OWNER_ACCEPT}</dt>
            <dd>
              {ocrLow} ({pct(ocrLow, labelled.length)}) · pemilik tidak dipakai, petugas mengisi manual
            </dd>
          </dl>
        </section>

        <section className="panel">
          <h2>Deteksi model per kondisi cahaya</h2>
          <p className="small muted">
            Menguji asumsi A3: model mampu mendeteksi tiang, FAT, dan jumlah kabel, termasuk malam. Ini <strong>keyakinan model</strong>, bukan akurasi. Precision dan recall
            butuh anotasi kebenaran lapangan.
          </p>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th />
                  {perLight.map((x) => (
                    <th key={x.l} className="num">
                      {LIGHTING_LABEL[x.l]}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Foto (yang sudah dideteksi)</td>
                  {perLight.map((x) => (
                    <td key={x.l} className="num">
                      {x.photos} ({x.withDets})
                    </td>
                  ))}
                </tr>
                <tr>
                  <td>Rata-rata keyakinan</td>
                  {perLight.map((x) => (
                    <td key={x.l} className="num">
                      {num(x.meanConf)}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td>Deteksi di bawah {LOW_CONFIDENCE}</td>
                  {perLight.map((x) => (
                    <td key={x.l} className="num">
                      {pct(x.low, x.dets)}
                    </td>
                  ))}
                </tr>
                {perLight[0].byKind.map((k, i) => (
                  <tr key={k.k}>
                    <td className="indent">{DETECTION_LABEL[k.k]}</td>
                    {perLight.map((x) => (
                      <td key={x.l} className="num">
                        {num(x.byKind[i].mean)} <span className="muted small">n={x.byKind[i].n}</span>
                      </td>
                    ))}
                  </tr>
                ))}
                <tr className="strong-row">
                  <td>Galat jumlah bundel (rata-rata selisih)</td>
                  {perLight.map((x) => (
                    <td key={x.l} className="num">
                      {num(x.mae)}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td>Foto dengan jumlah bundel tepat</td>
                  {perLight.map((x) => (
                    <td key={x.l} className="num">
                      {pct(x.exact, x.withDets)}
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
          <p className="small muted">Galat jumlah bundel membandingkan jumlah bundel yang dideteksi model di satu foto dengan jumlah bundel yang dicatat petugas di tiang itu.</p>
        </section>
      </div>

      <section className="panel">
        <h2>Cara mengisi false positive rate kelas hijau</h2>
        <ol className="steps">
          <li>
            Ambil semua bundel di <Link to="/usulan">usulan turun</Link> pada ruas pilot. Belum ada yang dipotong.
          </li>
          <li>Periksa ulang tiap bundel bersama operator pemiliknya, atau lewat cek optik di kotak FAT/ODP.</li>
          <li>Hitung bundel hijau yang ternyata masih aktif, bagi dengan jumlah bundel hijau. Targetnya nol pada ruas pilot.</li>
          <li>Catat hasil pemeriksaan sebagai bukti baru di tiap bundel, supaya jejaknya tersimpan di registri.</li>
        </ol>
      </section>
    </>
  );
}
