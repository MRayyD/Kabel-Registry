import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api, mapLimit } from "../api";
import { useAuth } from "../auth";
import { BundleForm, ClaimForm, DisputeForm, EvidenceForm, HazardForm, NoteModal, UploadForm, VerifyModal } from "../components/forms";
import { CaptureViewer, Thumb } from "../components/Photo";
import { PoleMap } from "../components/PoleMap";
import { Chip, Confidence, Empty, ErrorBox, KlassBadge, Loading, Notice, PageHeader } from "../components/ui";
import { coord, fmtDate, fmtDateTime, parseUtc, windowState } from "../format";
import { useResource } from "../hooks";
import {
  ASSERTION_LABEL,
  CLAIM_STATE_LABEL,
  CLAIM_STATUS_LABEL,
  CONDITION_HINT,
  CONDITION_LABEL,
  DISPUTE_STATUS_LABEL,
  EVIDENCE_LABEL,
  OWNER_ACCEPT,
  OWNER_SOURCE_LABEL,
  POLE_TYPE_LABEL,
  SEVERITY_LABEL,
} from "../labels";
import type { Assertion, Bundle, Capture, Claim, Dispute, Evidence, Hazard, Segment } from "../types";

type ModalState =
  | { k: "verify" }
  | { k: "bundle"; b?: Bundle }
  | { k: "evidence"; b: Bundle }
  | { k: "claim"; b: Bundle }
  | { k: "dispute"; b: Bundle }
  | { k: "upload" }
  | { k: "hazard" }
  | { k: "photo"; c: Capture }
  | { k: "review"; c: Claim; accept: boolean }
  | { k: "resolve"; d: Dispute }
  | null;

type Src = "operator" | "physical" | "optical" | "window";
type SlotState = Assertion | "none" | "open" | "unset" | "overridden";

const EV_SOURCE: Record<Evidence["type"], Src> = {
  operator_declaration: "operator",
  physical_termination: "physical",
  optical_check: "optical",
};

/** Cerminan build_inputs di backend: sinyal terbaru per sumber, ditambah jendela klaim. Untuk penjelasan visual saja. */
function sourceSlots(b: Bundle, ev: Evidence[], claims: Claim[], seg: Segment | undefined): { src: Src; label: string; state: SlotState }[] {
  const latest: Partial<Record<Src, { at: number; a: Assertion }>> = {};
  const offer = (s: Src, at: string, a: Assertion) => {
    const t = parseUtc(at)?.getTime() ?? 0;
    if (!latest[s] || t >= latest[s]!.at) latest[s] = { at: t, a };
  };
  ev.forEach((e) => offer(EV_SOURCE[e.type], e.created_at, e.assertion));
  const live = claims.filter((c) => c.bundle_id === b.id && c.status !== "rejected");
  live.forEach((c) => offer("operator", c.created_at, c.declared_state === "inactive" ? "dead" : "alive"));
  const hasOperator = live.length > 0 || ev.some((e) => e.type === "operator_declaration");
  const ws = windowState(seg?.claim_window_end, seg?.claim_window_start);
  const windowSlot: SlotState = ws === "closed" ? (hasOperator ? "overridden" : "dead") : ws === "unset" ? "unset" : "open";
  return [
    { src: "operator", label: "Operator", state: latest.operator?.a ?? "none" },
    { src: "physical", label: "Fisik di tiang", state: latest.physical?.a ?? "none" },
    { src: "optical", label: "Cek optik", state: latest.optical?.a ?? "none" },
    { src: "window", label: "Jendela klaim", state: windowSlot },
  ];
}

const SLOT_TEXT: Record<SlotState, string> = {
  dead: "Tidak dipakai",
  alive: "Masih dipakai",
  none: "Belum ada",
  open: "Masih buka",
  unset: "Belum diatur",
  overridden: "Tutup, ada pernyataan operator",
};

export default function TiangDetail() {
  const { id } = useParams();
  const poleId = Number(id);
  const loc = useLocation();
  const { can, operatorName } = useAuth();
  const staff = can("officer");

  const detail = useResource(async () => {
    const pole = await api.pole(poleId);
    const ev = await mapLimit(pole.bundles, 4, (b) => api.evidence(b.id));
    return { pole, evidence: Object.fromEntries(pole.bundles.map((b, i) => [b.id, ev[i]])) as Record<number, Evidence[]> };
  }, [poleId]);
  const caps = useResource(() => api.captures(poleId), [poleId]);
  const vers = useResource(() => api.verifications(poleId), [poleId]);
  const segs = useResource(api.segments);
  const hz = useResource(async () => {
    const [open, resolved] = await Promise.all([api.hazards("open"), api.hazards("resolved")]);
    return [...open, ...resolved].filter((h) => h.pole_id === poleId);
  }, [poleId]);
  const wf = useResource(async (): Promise<[Claim[], Dispute[]]> => (staff ? Promise.all([api.claims(), api.disputes()]) : [[], []]), [poleId, staff]);

  const [modal, setModal] = useState<ModalState>(null);
  const reloadAll = () => {
    detail.reload();
    caps.reload();
    vers.reload();
    hz.reload();
    wf.reload();
  };
  const done = () => {
    setModal(null);
    reloadAll();
  };

  useEffect(() => {
    if (!detail.data || !loc.hash) return;
    const el = document.getElementById(loc.hash.slice(1));
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "start" });
      el.classList.add("flash");
      setTimeout(() => el.classList.remove("flash"), 1800);
    }
  }, [detail.data, loc.hash]);

  if (detail.error) return <ErrorBox message={detail.error} onRetry={detail.reload} />;
  if (!detail.data) return <Loading />;
  const { pole, evidence } = detail.data;
  const seg = segs.data?.find((s) => s.id === pole.segment_id);
  const ws = windowState(seg?.claim_window_end, seg?.claim_window_start);
  const captures = caps.data ?? [];
  const [claims, disputes] = wf.data ?? [[], []];
  const openHazards = (hz.data ?? []).filter((h) => h.status === "open");

  return (
    <>
      <PageHeader
        crumbs={[{ to: "/tiang", label: "Tiang" }]}
        title={
          <span className="title-row">
            {pole.pole_code} <KlassBadge klass={pole.klass} />
            {pole.klass === "pending" && (
              <span className="muted small">
                hasil sementara <KlassBadge klass={pole.provisional} size="sm" />
              </span>
            )}
          </span>
        }
        subtitle={
          pole.human_verified ? (
            <Chip tone="ok">
              Terverifikasi {fmtDateTime(pole.verified_at)} · revisi {pole.revision}
            </Chip>
          ) : pole.verified_at ? (
            <Chip tone="warn">Data berubah sejak verifikasi {fmtDateTime(pole.verified_at)}. Perlu verifikasi ulang (revisi {pole.revision}).</Chip>
          ) : (
            <Chip>Belum pernah diverifikasi · revisi {pole.revision}</Chip>
          )
        }
        actions={
          staff && (
            <>
              <button className="btn btn-primary" onClick={() => setModal({ k: "verify" })} disabled={pole.human_verified}>
                {pole.human_verified ? "Sudah terverifikasi" : "Verifikasi tiang"}
              </button>
              <button className="btn" onClick={() => setModal({ k: "bundle" })}>
                Catat bundel
              </button>
              <button className="btn" onClick={() => setModal({ k: "upload" })}>
                Unggah foto
              </button>
              <button className="btn btn-danger-outline" onClick={() => setModal({ k: "hazard" })}>
                Aduan keselamatan
              </button>
            </>
          )
        }
      />

      {openHazards.length > 0 && (
        <Notice tone="danger" title="Aduan keselamatan terbuka">
          {openHazards.map((h) => (
            <div key={h.id}>
              {SEVERITY_LABEL[h.severity]}: {h.description} {h.external_ref && <span className="muted">({h.external_ref})</span>}
            </div>
          ))}
        </Notice>
      )}

      <div className="detail-grid">
        <div className="detail-side">
          <section className="panel">
            <h2>Data tiang</h2>
            <dl className="kv">
              <dt>Ruas</dt>
              <dd>{seg?.name ?? "–"}</dd>
              <dt>Jendela klaim</dt>
              <dd>
                {ws === "unset" && "Belum diatur"}
                {ws === "open" && <>Buka sampai {fmtDateTime(seg?.claim_window_end)}</>}
                {ws === "upcoming" && <>Mulai {fmtDateTime(seg?.claim_window_start)}</>}
                {ws === "closed" && <>Tutup sejak {fmtDateTime(seg?.claim_window_end)}</>}
              </dd>
              <dt>Jenis</dt>
              <dd>{POLE_TYPE_LABEL[pole.pole_type]}</dd>
              <dt>Jalan</dt>
              <dd>{pole.street_name ?? "–"}</dd>
              <dt>Koordinat</dt>
              <dd className="mono">{coord(pole.latitude, pole.longitude)}</dd>
              {pole.notes && (
                <>
                  <dt>Catatan</dt>
                  <dd>{pole.notes}</dd>
                </>
              )}
            </dl>
            <PoleMap
              height={200}
              legend={false}
              points={[{ id: pole.id, lat: pole.latitude, lon: pole.longitude, klass: pole.klass, label: pole.pole_code, verified: pole.human_verified }]}
              hazards={openHazards}
            />
          </section>

          <section className="panel">
            <h2>Foto ({captures.length})</h2>
            {caps.loading && <Loading />}
            {!caps.loading && captures.length === 0 && <p className="muted">Belum ada foto.</p>}
            <div className="thumbs">
              {captures.map((c) => (
                <Thumb key={c.id} capture={c} onOpen={() => setModal({ k: "photo", c })} />
              ))}
            </div>
          </section>

          <section className="panel">
            <h2>Riwayat verifikasi</h2>
            {(vers.data ?? []).length === 0 && <p className="muted">Belum ada verifikasi.</p>}
            <ol className="timeline">
              {(vers.data ?? []).map((v) => (
                <li key={v.id}>
                  <div className="timeline-head">
                    <KlassBadge klass={v.result.pole_class} size="sm" />
                    <span>revisi {v.revision}</span>
                  </div>
                  <div className="muted small">{fmtDateTime(v.created_at)}</div>
                  {v.notes && <div className="small">{v.notes}</div>}
                </li>
              ))}
            </ol>
          </section>

          {(hz.data ?? []).some((h) => h.status === "resolved") && (
            <section className="panel">
              <h2>Aduan selesai</h2>
              {(hz.data ?? [])
                .filter((h: Hazard) => h.status === "resolved")
                .map((h) => (
                  <p key={h.id} className="small">
                    {h.description} <span className="muted">· selesai {fmtDateTime(h.resolved_at)}</span>
                  </p>
                ))}
            </section>
          )}
        </div>

        <div className="detail-main">
          <h2 className="section-title">Bundel kabel ({pole.bundles.length})</h2>
          {pole.bundles.length === 0 && <Empty>Belum ada bundel tercatat di tiang ini.{staff && " Gunakan tombol Catat bundel."}</Empty>}
          {pole.bundles.map((b) => {
            const c = b.classification;
            const ev = evidence[b.id] ?? [];
            const bClaims = claims.filter((x) => x.bundle_id === b.id);
            const bDisputes = disputes.filter((x) => x.bundle_id === b.id);
            return (
              <article key={b.id} id={`bundel-${b.id}`} className={`bundle-card edge-${c?.klass ?? "pending"}`}>
                <header className="bundle-head">
                  <div>
                    <h3>Bundel #{b.id}</h3>
                    {b.label_text && <span className="label-text">“{b.label_text}”</span>}
                  </div>
                  {c && (
                    <div className="bundle-klass">
                      <KlassBadge klass={c.klass} />
                      {c.klass === "pending" && (
                        <span className="muted small">
                          sementara <KlassBadge klass={c.provisional} size="sm" />
                        </span>
                      )}
                    </div>
                  )}
                </header>

                {c && (
                  <div className="flags">
                    {c.proposable_for_removal && <Chip tone="ok">Masuk usulan turun</Chip>}
                    {c.needs_optical_check && <Chip tone="warn">Perlu cek optik di FAT</Chip>}
                    {c.blocked_by_dispute && <Chip tone="warn">Diblokir sanggahan</Chip>}
                  </div>
                )}

                <div className="bundle-grid">
                  <dl className="kv">
                    <dt>Pemilik</dt>
                    <dd>
                      {b.owner_operator_id ? (
                        <>
                          {operatorName(b.owner_operator_id)}{" "}
                          <span className="muted small">
                            {OWNER_SOURCE_LABEL[b.owner_source ?? ""] ?? ""}
                            {b.owner_source === "ocr" && b.owner_match_confidence !== null && `, cocok ${b.owner_match_confidence.toFixed(2)}`}
                          </span>
                        </>
                      ) : (
                        <span className="muted">Belum diketahui</span>
                      )}
                    </dd>
                    <dt>Keyakinan OCR</dt>
                    <dd>
                      <Confidence value={b.ocr_confidence} threshold={OWNER_ACCEPT} />
                    </dd>
                    <dt>Kondisi teramati</dt>
                    <dd title={CONDITION_HINT[b.observed_condition]}>{CONDITION_LABEL[b.observed_condition]}</dd>
                    <dt>Jumlah kabel</dt>
                    <dd>{b.cable_count ?? "–"}</dd>
                    {b.notes && (
                      <>
                        <dt>Catatan</dt>
                        <dd>{b.notes}</dd>
                      </>
                    )}
                  </dl>
                  {c && (
                    <div className="reasoning">
                      <h4>Mengapa kelas ini</h4>
                      <ul>
                        {c.reasons.map((r, i) => (
                          <li key={i}>{r}</li>
                        ))}
                      </ul>
                      <h4>Tindakan</h4>
                      <ul>
                        {c.actions.map((r, i) => (
                          <li key={i}>{r}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>

                {staff && (
                  <div className="slots" aria-label="Sumber bukti bebas">
                    <span className="slots-title">Sumber bukti bebas · hijau butuh dua yang sejalan, salah satunya fisik</span>
                    <div className="slots-row">
                      {sourceSlots(b, ev, claims, seg).map((s) => (
                        <div key={s.src} className={`slot slot-${s.state}`}>
                          <span className="slot-label">{s.label}</span>
                          <span className="slot-state">{SLOT_TEXT[s.state]}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <h4>Bukti ({ev.length})</h4>
                {ev.length === 0 ? (
                  <p className="muted small">Belum ada bukti tercatat.</p>
                ) : (
                  <div className="table-wrap">
                    <table className="table compact">
                      <thead>
                        <tr>
                          <th>Sumber</th>
                          <th>Menyatakan</th>
                          <th>Keterangan</th>
                          <th>Foto</th>
                          <th>Dicatat</th>
                        </tr>
                      </thead>
                      <tbody>
                        {ev.map((e) => {
                          const cap = captures.find((x) => x.id === e.capture_id);
                          return (
                            <tr key={e.id}>
                              <td>{EVIDENCE_LABEL[e.type]}</td>
                              <td>
                                <span className={`assert assert-${e.assertion}`}>{ASSERTION_LABEL[e.assertion]}</span>
                              </td>
                              <td className="small">{e.detail ?? "–"}</td>
                              <td>
                                {cap ? (
                                  <button className="link" onClick={() => setModal({ k: "photo", c: cap })}>
                                    #{cap.id}
                                  </button>
                                ) : (
                                  "–"
                                )}
                              </td>
                              <td className="small nowrap">{fmtDateTime(e.created_at)}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}

                {staff && (bClaims.length > 0 || bDisputes.length > 0) && (
                  <>
                    <h4>Klaim dan sanggahan</h4>
                    <ul className="plain-list">
                      {bClaims.map((x) => (
                        <li key={`c${x.id}`}>
                          <Chip tone={x.status === "accepted" ? "ok" : x.status === "rejected" ? "danger" : "warn"}>{CLAIM_STATUS_LABEL[x.status]}</Chip>{" "}
                          Klaim {operatorName(x.operator_id)}: <strong>{CLAIM_STATE_LABEL[x.declared_state]}</strong>
                          {x.migration_date && <> · migrasi {fmtDate(x.migration_date)}</>}
                          {x.proof && <span className="muted"> · {x.proof}</span>}
                          {x.status === "submitted" && (
                            <span className="inline-actions">
                              <button className="btn btn-xs" onClick={() => setModal({ k: "review", c: x, accept: true })}>
                                Terima
                              </button>
                              <button className="btn btn-xs btn-ghost" onClick={() => setModal({ k: "review", c: x, accept: false })}>
                                Tolak
                              </button>
                            </span>
                          )}
                        </li>
                      ))}
                      {bDisputes.map((x) => (
                        <li key={`d${x.id}`}>
                          <Chip tone={x.status === "open" ? "warn" : "neutral"}>Sanggahan {DISPUTE_STATUS_LABEL[x.status].toLowerCase()}</Chip> {operatorName(x.operator_id)}: {x.reason}
                          {x.resolution_note && <span className="muted"> · {x.resolution_note}</span>}
                          {x.status === "open" && (
                            <span className="inline-actions">
                              <button className="btn btn-xs" onClick={() => setModal({ k: "resolve", d: x })}>
                                Selesaikan
                              </button>
                            </span>
                          )}
                        </li>
                      ))}
                    </ul>
                  </>
                )}

                {staff && (
                  <footer className="bundle-actions">
                    <button className="btn btn-sm" onClick={() => setModal({ k: "evidence", b })}>
                      Catat bukti
                    </button>
                    <button className="btn btn-sm btn-ghost" onClick={() => setModal({ k: "bundle", b })}>
                      Ubah bundel
                    </button>
                    <button className="btn btn-sm btn-ghost" onClick={() => setModal({ k: "claim", b })}>
                      Klaim atas nama operator
                    </button>
                    <button className="btn btn-sm btn-ghost" onClick={() => setModal({ k: "dispute", b })}>
                      Catat sanggahan
                    </button>
                  </footer>
                )}
              </article>
            );
          })}
          {!staff && (
            <p className="muted small">
              Klaim operator dan rincian sumber bukti hanya terlihat oleh petugas. <Link to="/usulan">Lihat usulan turun</Link>.
            </p>
          )}
        </div>
      </div>

      {modal?.k === "verify" && <VerifyModal pole={pole} onClose={() => setModal(null)} onDone={done} />}
      {modal?.k === "bundle" && <BundleForm poleId={pole.id} bundle={modal.b} onClose={() => setModal(null)} onDone={done} />}
      {modal?.k === "evidence" && <EvidenceForm bundle={modal.b} captures={captures} onClose={() => setModal(null)} onDone={done} />}
      {modal?.k === "claim" && <ClaimForm bundleId={modal.b.id} onClose={() => setModal(null)} onDone={done} />}
      {modal?.k === "dispute" && <DisputeForm bundleId={modal.b.id} onClose={() => setModal(null)} onDone={done} />}
      {modal?.k === "upload" && <UploadForm pole={pole} onClose={() => setModal(null)} onDone={done} />}
      {modal?.k === "hazard" && <HazardForm pole={pole} onClose={() => setModal(null)} onDone={done} />}
      {modal?.k === "photo" && <CaptureViewer capture={modal.c} onClose={() => setModal(null)} />}
      {modal?.k === "review" && (
        <NoteModal
          title={`${modal.accept ? "Terima" : "Tolak"} klaim #${modal.c.id}`}
          label={modal.accept ? "Terima klaim" : "Tolak klaim"}
          danger={!modal.accept}
          intro={<p>{modal.accept ? "Bila bundel belum punya pemilik, operator ini dicatat sebagai pemilik." : "Klaim yang ditolak tidak dihitung sebagai bukti."}</p>}
          onClose={() => setModal(null)}
          onSubmit={async (note) => {
            await api.reviewClaim(modal.c.id, modal.accept, note || null);
            reloadAll();
          }}
        />
      )}
      {modal?.k === "resolve" && (
        <NoteModal
          title={`Selesaikan sanggahan #${modal.d.id}`}
          label="Tandai selesai"
          required
          onClose={() => setModal(null)}
          onSubmit={async (note) => {
            await api.resolveDispute(modal.d.id, note);
            reloadAll();
          }}
        />
      )}
    </>
  );
}
