import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { FormError } from "../components/ui";

export default function Login() {
  const { login, user } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (user) return <Navigate to="/" replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      const from = (loc.state as { from?: string } | null)?.from;
      nav(from && from !== "/login" ? from : "/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-page">
      <div className="login-intro">
        <svg viewBox="0 0 32 32" width="44" height="44" aria-hidden>
          <rect width="32" height="32" rx="6" fill="#2b2925" />
          <rect x="14.5" y="5" width="3" height="23" fill="#c9a227" />
          <path d="M3 11 Q16 4 29 11" stroke="#faf8f4" strokeWidth="1.8" fill="none" />
          <path d="M3 15 Q16 8 29 15" stroke="#faf8f4" strokeWidth="1.8" fill="none" />
        </svg>
        <h1>Registri Kabel Udara Kota Bandung</h1>
        <p>
          Registri terverifikasi dengan gerbang keputusan hijau, kuning, dan merah sebelum kabel diturunkan. Setiap
          bundel kabel punya identitas tetap, dan statusnya ditetapkan dari minimal dua sumber bukti yang saling bebas.
        </p>
        <ul className="login-klass">
          <li>
            <span className="klass-dot" style={{ background: "#2e7d4f" }} /> <strong>Hijau</strong> layak diusulkan turun
          </li>
          <li>
            <span className="klass-dot" style={{ background: "#c99a1e" }} /> <strong>Kuning</strong> ditahan, kabel aktif
          </li>
          <li>
            <span className="klass-dot" style={{ background: "#b8402e" }} /> <strong>Merah</strong> antrean klaim, jangan dipotong
          </li>
        </ul>
        <p className="muted small">Sistem hanya memberi masukan. Keputusan potong tetap pada petugas dan Diskominfo.</p>
      </div>
      <form className="login-card" onSubmit={submit}>
        <h2>Masuk</h2>
        <label className="field">
          <span className="field-label">Email</span>
          <input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
        </label>
        <label className="field">
          <span className="field-label">Kata sandi</span>
          <input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>
        <FormError message={error} />
        <button className="btn btn-primary btn-block" disabled={busy}>
          {busy ? "Memeriksa…" : "Masuk"}
        </button>
        <p className="muted small">Akun dibuat oleh admin. Operator masuk ke portal klaim; petugas dan pemantau ke dashboard.</p>
      </form>
    </div>
  );
}
