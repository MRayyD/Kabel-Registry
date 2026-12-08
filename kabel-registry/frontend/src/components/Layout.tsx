import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth";
import { ROLE_LABEL } from "../labels";
import type { Role } from "../types";

interface NavItem {
  to: string;
  label: string;
  roles: Role[];
}

const GROUPS: { title: string; items: NavItem[] }[] = [
  {
    title: "Pemantauan",
    items: [
      { to: "/", label: "Ringkasan", roles: ["officer", "viewer"] },
      { to: "/peta", label: "Peta", roles: ["officer", "viewer"] },
      { to: "/tiang", label: "Tiang", roles: ["officer", "viewer"] },
      { to: "/metrik", label: "Metrik uji", roles: ["officer", "viewer"] },
    ],
  },
  {
    title: "Kerja petugas",
    items: [
      { to: "/antrean", label: "Antrean verifikasi", roles: ["officer"] },
      { to: "/klaim", label: "Klaim operator", roles: ["officer"] },
      { to: "/sanggahan", label: "Sanggahan", roles: ["officer"] },
      { to: "/aduan", label: "Aduan keselamatan", roles: ["officer", "viewer"] },
    ],
  },
  {
    title: "Keputusan",
    items: [{ to: "/usulan", label: "Usulan turun", roles: ["officer", "viewer"] }],
  },
  {
    title: "Portal operator",
    items: [
      { to: "/portal", label: "Bundel & klaim", roles: ["operator"] },
      { to: "/klaim", label: "Riwayat klaim", roles: ["operator"] },
      { to: "/sanggahan", label: "Sanggahan kami", roles: ["operator"] },
    ],
  },
  {
    title: "Pengaturan",
    items: [{ to: "/master", label: "Data master", roles: ["officer"] }],
  },
];

export function Layout() {
  const { user, logout, operatorName } = useAuth();
  const [open, setOpen] = useState(false);
  if (!user) return null;
  // Admin melihat semua menu kecuali portal operator (portal butuh akun yang terhubung ke operator).
  const visible = (i: NavItem) =>
    user.role === "admin" ? !(i.roles.length === 1 && i.roles[0] === "operator") : i.roles.includes(user.role);

  return (
    <div className={`shell${open ? " nav-open" : ""}`}>
      <aside className="sidebar">
        <div className="brand">
          <svg viewBox="0 0 32 32" width="28" height="28" aria-hidden>
            <rect width="32" height="32" rx="6" fill="#2b2925" />
            <rect x="14.5" y="5" width="3" height="23" fill="#c9a227" />
            <path d="M3 11 Q16 4 29 11" stroke="#faf8f4" strokeWidth="1.8" fill="none" />
            <path d="M3 15 Q16 8 29 15" stroke="#faf8f4" strokeWidth="1.8" fill="none" />
          </svg>
          <div>
            <strong>Registri Kabel Udara</strong>
            <span>Kota Bandung · prototipe</span>
          </div>
        </div>
        <nav onClick={() => setOpen(false)}>
          {GROUPS.map((g) => {
            const items = g.items.filter(visible);
            if (!items.length) return null;
            return (
              <div className="nav-group" key={g.title}>
                <span className="nav-title">{g.title}</span>
                {items.map((i) => (
                  <NavLink key={i.to + i.label} to={i.to} end={i.to === "/"} className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
                    {i.label}
                  </NavLink>
                ))}
              </div>
            );
          })}
        </nav>
        <div className="sidebar-foot">
          Sistem hanya memberi masukan. Keputusan potong ada pada petugas dan Diskominfo.
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <button className="btn-icon nav-toggle" onClick={() => setOpen((o) => !o)} aria-label="Menu">
            ☰
          </button>
          <div className="topbar-spacer" />
          <div className="user-chip">
            <span className="user-name">{user.name}</span>
            <span className="user-role">
              {ROLE_LABEL[user.role]}
              {user.operator_id ? ` · ${operatorName(user.operator_id)}` : ""}
            </span>
          </div>
          <button className="btn btn-sm btn-ghost" onClick={logout}>
            Keluar
          </button>
        </header>
        <main className="content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
