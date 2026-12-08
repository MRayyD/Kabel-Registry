import type { ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "./auth";
import { Layout } from "./components/Layout";
import { Empty, Loading } from "./components/ui";
import Aduan from "./pages/Aduan";
import Antrean from "./pages/Antrean";
import BundleRedirect from "./pages/BundleRedirect";
import Klaim from "./pages/Klaim";
import Login from "./pages/Login";
import Master from "./pages/Master";
import Metrik from "./pages/Metrik";
import Peta from "./pages/Peta";
import Portal from "./pages/Portal";
import Ringkasan from "./pages/Ringkasan";
import Sanggahan from "./pages/Sanggahan";
import TiangDetail from "./pages/TiangDetail";
import TiangList from "./pages/TiangList";
import Usulan from "./pages/Usulan";
import type { Role } from "./types";

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth();
  const loc = useLocation();
  if (!ready) return <Loading label="Memeriksa sesi…" />;
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  return <>{children}</>;
}

function Only({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { can } = useAuth();
  return can(...roles) ? <>{children}</> : <Empty>Peran Anda tidak memiliki akses ke halaman ini.</Empty>;
}

function Home() {
  const { user } = useAuth();
  if (user?.role === "operator") return <Navigate to="/portal" replace />;
  if (user?.role === "service") {
    return (
      <Empty>
        Akun layanan model hanya dipakai lewat API (mengirim hasil deteksi ke <code>/captures/&#123;id&#125;/detections</code>). Tidak ada tampilan dashboard untuk peran ini.
      </Empty>
    );
  }
  return <Ringkasan />;
}

const READERS: Role[] = ["officer", "viewer"];
const STAFF: Role[] = ["officer"];

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route index element={<Home />} />
        <Route path="peta" element={<Only roles={READERS}><Peta /></Only>} />
        <Route path="tiang" element={<Only roles={READERS}><TiangList /></Only>} />
        <Route path="tiang/:id" element={<Only roles={READERS}><TiangDetail /></Only>} />
        <Route path="bundel/:id" element={<Only roles={READERS}><BundleRedirect /></Only>} />
        <Route path="metrik" element={<Only roles={READERS}><Metrik /></Only>} />
        <Route path="antrean" element={<Only roles={STAFF}><Antrean /></Only>} />
        <Route path="klaim" element={<Only roles={[...STAFF, "operator"]}><Klaim /></Only>} />
        <Route path="sanggahan" element={<Only roles={[...STAFF, "operator"]}><Sanggahan /></Only>} />
        <Route path="aduan" element={<Only roles={READERS}><Aduan /></Only>} />
        <Route path="usulan" element={<Only roles={READERS}><Usulan /></Only>} />
        <Route path="portal" element={<Only roles={["operator"]}><Portal /></Only>} />
        <Route path="master" element={<Only roles={STAFF}><Master /></Only>} />
        <Route path="*" element={<Empty>Halaman tidak ditemukan.</Empty>} />
      </Route>
    </Routes>
  );
}
