import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import select

from . import models  # noqa: F401  (mendaftarkan tabel ke metadata)
from .config import get_settings
from .db import Base, SessionLocal, engine
from .domain import Role
from .models import User
from .routers import auth, master, poles, reports, workflow
from .security import hash_password

log = logging.getLogger("kabel_registry")


def bootstrap_admin() -> None:
    s = get_settings()
    if not (s.admin_email and s.admin_password):
        return
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)) is None:
            db.add(User(email=s.admin_email.lower(), name="Admin", password_hash=hash_password(s.admin_password), role=Role.ADMIN))
            db.commit()
            log.info("Akun admin awal dibuat: %s", s.admin_email)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if get_settings().secret_key == "dev-only-change-me":
        log.warning("KR_SECRET_KEY masih nilai bawaan. Ganti sebelum dipakai di luar pengembangan.")
    # shortcut: create_all, tanpa migrasi; ganti dengan Alembic sebelum skema berubah di data nyata.
    Base.metadata.create_all(engine)
    bootstrap_admin()
    yield


app = FastAPI(
    title="Registri Kabel Udara Bandung",
    version="0.1.0",
    description="Backend registri terverifikasi: inventaris tiang dan bundel kabel, klasifikasi hijau/kuning/merah, "
    "verifikasi petugas, klaim operator. Sistem hanya memberi masukan; keputusan potong ada pada manusia.",
    lifespan=lifespan,
)

if get_settings().cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

for r in (auth.router, master.router, poles.router, workflow.router, reports.router):
    app.include_router(r)
    # Alias di bawah /api untuk dashboard web: satu origin dengan halaman, jadi tidak perlu CORS.
    app.include_router(r, prefix="/api", include_in_schema=False)


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}


app.add_api_route("/api/health", health, include_in_schema=False)


def mount_frontend(target: FastAPI, dist_dir: str) -> bool:
    """Sajikan build dashboard di /app bila frontend/dist ada. Rute klien jatuh ke index.html."""
    dist = Path(dist_dir).resolve()
    index = dist / "index.html"
    if not index.is_file():
        return False

    def spa(path: str = ""):
        candidate = (dist / path).resolve()
        if path and dist in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(index)

    target.add_api_route("/app", spa, include_in_schema=False)
    target.add_api_route("/app/{path:path}", spa, include_in_schema=False)
    target.add_api_route("/", lambda: RedirectResponse("/app/"), include_in_schema=False)
    return True


if mount_frontend(app, get_settings().frontend_dist):
    log.info("Dashboard disajikan di /app")
