import { useEffect, useRef, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { KLASS_COLOR, KLASS_LABEL, KLASS_ORDER } from "../labels";
import type { Klass } from "../types";

export function KlassBadge({ klass, size = "md", title }: { klass: Klass; size?: "sm" | "md"; title?: string }) {
  return (
    <span className={`klass klass-${klass} klass-${size}`} title={title}>
      <span className="klass-dot" aria-hidden />
      {KLASS_LABEL[klass]}
    </span>
  );
}

/** Kelas resmi, plus hasil sementara bila tiang belum diverifikasi. */
export function KlassPair({ klass, provisional }: { klass: Klass; provisional: Klass }) {
  return (
    <span className="klass-pair">
      <KlassBadge klass={klass} size="sm" />
      {klass === "pending" && (
        <span className="muted small">
          sementara <KlassBadge klass={provisional} size="sm" />
        </span>
      )}
    </span>
  );
}

export function Chip({ children, tone = "neutral", title }: { children: ReactNode; tone?: "neutral" | "warn" | "danger" | "ok" | "info"; title?: string }) {
  return (
    <span className={`chip chip-${tone}`} title={title}>
      {children}
    </span>
  );
}

export function PageHeader({ title, subtitle, actions, crumbs }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode; crumbs?: { to: string; label: string }[] }) {
  return (
    <header className="page-header">
      <div>
        {crumbs && (
          <nav className="crumbs" aria-label="Jejak halaman">
            {crumbs.map((c) => (
              <span key={c.to}>
                <Link to={c.to}>{c.label}</Link>
                <span aria-hidden> / </span>
              </span>
            ))}
          </nav>
        )}
        <h1>{title}</h1>
        {subtitle && <p className="page-sub">{subtitle}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export function Loading({ label = "Memuat data…" }: { label?: string }) {
  return (
    <div className="state-box" role="status">
      <span className="spinner" aria-hidden /> {label}
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="state-box state-error" role="alert">
      <span>{message}</span>
      {onRetry && (
        <button className="btn btn-sm" onClick={onRetry}>
          Coba lagi
        </button>
      )}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="state-box state-empty">{children}</div>;
}

export function Notice({ tone = "info", title, children }: { tone?: "info" | "warn" | "danger"; title?: string; children: ReactNode }) {
  return (
    <div className={`notice notice-${tone}`}>
      {title && <strong>{title}</strong>}
      <div>{children}</div>
    </div>
  );
}

export function StatCard({ label, value, sub, to, tone }: { label: string; value: ReactNode; sub?: ReactNode; to?: string; tone?: "warn" | "danger" | "ok" }) {
  const body = (
    <>
      <span className="stat-label">{label}</span>
      <span className="stat-value">{value}</span>
      {sub && <span className="stat-sub">{sub}</span>}
    </>
  );
  const cls = `stat-card${tone ? ` stat-${tone}` : ""}${to ? " stat-link" : ""}`;
  return to ? (
    <Link to={to} className={cls}>
      {body}
    </Link>
  ) : (
    <div className={cls}>{body}</div>
  );
}

/** Batang bertumpuk sebaran kelas, dengan angka dan label teks (tidak bergantung warna saja). */
export function ClassBar({ counts, title }: { counts: Record<Klass, number>; title: string }) {
  const total = KLASS_ORDER.reduce((s, k) => s + (counts[k] ?? 0), 0);
  return (
    <figure className="classbar">
      <figcaption>
        <span>{title}</span>
        <span className="muted">{total} total</span>
      </figcaption>
      <div className="classbar-track" role="img" aria-label={KLASS_ORDER.map((k) => `${KLASS_LABEL[k]} ${counts[k] ?? 0}`).join(", ")}>
        {total === 0 && <div className="classbar-empty">Belum ada data</div>}
        {KLASS_ORDER.map((k) =>
          counts[k] ? (
            <div key={k} className="classbar-seg" style={{ width: `${(counts[k] / total) * 100}%`, background: KLASS_COLOR[k] }} title={`${KLASS_LABEL[k]}: ${counts[k]}`} />
          ) : null,
        )}
      </div>
      <ul className="classbar-legend">
        {KLASS_ORDER.map((k) => (
          <li key={k}>
            <span className="legend-swatch" style={{ background: KLASS_COLOR[k] }} />
            {KLASS_LABEL[k]} <strong>{counts[k] ?? 0}</strong>
          </li>
        ))}
      </ul>
    </figure>
  );
}

export function Modal({ title, onClose, children, footer, wide }: { title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    const first = ref.current?.querySelector<HTMLElement>("input, select, textarea, button");
    first?.focus();
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal${wide ? " modal-wide" : ""}`} role="dialog" aria-modal="true" aria-label={title} ref={ref}>
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="btn-icon" onClick={onClose} aria-label="Tutup">
            ×
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

export function Field({ label, hint, children, required }: { label: string; hint?: ReactNode; children: ReactNode; required?: boolean }) {
  return (
    <label className="field">
      <span className="field-label">
        {label}
        {required && <span className="req"> *</span>}
      </span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

export function FormError({ message }: { message: string | null }) {
  return message ? (
    <p className="form-error" role="alert">
      {message}
    </p>
  ) : null;
}

export function Tabs<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode }[] }) {
  return (
    <div className="tabs" role="tablist">
      {options.map((o) => (
        <button key={o.value} role="tab" aria-selected={value === o.value} className={`tab${value === o.value ? " tab-active" : ""}`} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Confidence({ value, threshold }: { value: number | null | undefined; threshold?: number }) {
  if (value === null || value === undefined) return <span className="muted">–</span>;
  const low = threshold !== undefined && value < threshold;
  return (
    <span className={`conf${low ? " conf-low" : ""}`} title={low ? `Di bawah ambang ${threshold}` : undefined}>
      {value.toFixed(2).replace(".", ",")}
      {low && " rendah"}
    </span>
  );
}
