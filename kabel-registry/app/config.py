from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="KR_", extra="ignore")

    database_url: str = "sqlite:///./kabel_registry.db"
    secret_key: str = "dev-only-change-me"
    access_token_minutes: int = 60 * 8
    bcrypt_rounds: int = 12
    storage_dir: str = "./storage"
    max_upload_mb: int = 12

    # Pencocokan label pemilik (OCR) ke operator.
    owner_accept_threshold: float = 0.7  # keyakinan minimum agar pemilik dipakai
    owner_min_gap: float = 0.1  # selisih minimum dengan kandidat kedua

    # Deteksi dengan keyakinan di bawah ini diprioritaskan untuk dicek petugas.
    low_confidence_threshold: float = 0.6

    # Akun admin awal (dibuat saat startup bila belum ada pengguna).
    admin_email: str | None = None
    admin_password: str | None = None

    cors_origins: list[str] = []

    # Hasil build dashboard (frontend/dist). Bila ada, disajikan di /app.
    frontend_dist: str = str(Path(__file__).resolve().parent.parent / "frontend" / "dist")


@lru_cache
def get_settings() -> Settings:
    return Settings()
