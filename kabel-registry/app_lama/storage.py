import hashlib
from pathlib import Path

from .config import get_settings

_SIGNATURES = (
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
)


class InvalidImage(ValueError):
    pass


def sniff_image(data: bytes) -> tuple[str, str]:
    """Tipe ditentukan dari isi file, bukan dari nama atau header klien."""
    for magic, content_type, ext in _SIGNATURES:
        if data.startswith(magic):
            return content_type, ext
    raise InvalidImage("Hanya JPEG atau PNG yang diterima.")


class LocalStorage:
    # shortcut: disk lokal; pindah ke S3/MinIO bila API berjalan di lebih dari satu instance.
    def __init__(self, base_dir: str | None = None):
        self.base = Path(base_dir or get_settings().storage_dir).resolve()
        self.base.mkdir(parents=True, exist_ok=True)

    def save(self, data: bytes) -> tuple[str, str, str]:
        """Simpan foto berdasarkan hash isinya. Mengembalikan (path relatif, sha256, content_type)."""
        content_type, ext = sniff_image(data)
        digest = hashlib.sha256(data).hexdigest()
        rel = Path(digest[:2]) / f"{digest}.{ext}"
        target = self.base / rel
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        return str(rel), digest, content_type

    def resolve(self, rel: str) -> Path:
        path = (self.base / rel).resolve()
        if self.base not in path.parents:
            raise FileNotFoundError(rel)
        return path


def get_storage() -> LocalStorage:
    return LocalStorage()
