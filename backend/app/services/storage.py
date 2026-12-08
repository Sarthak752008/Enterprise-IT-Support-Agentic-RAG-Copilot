"""Document storage abstraction with local filesystem implementation."""

from abc import ABC, abstractmethod
from pathlib import Path
import re
import uuid

from app.core.config import get_settings


class StorageBackend(ABC):
    """Abstract storage interface for uploaded knowledge base files."""

    @abstractmethod
    def save(self, *, organization_id: str, filename: str, content: bytes) -> str:
        """Persist file bytes and return a safe storage key."""

    @abstractmethod
    def read(self, storage_key: str) -> bytes:
        """Read file bytes by storage key."""

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        """Delete file by storage key if it exists."""


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from a client filename."""
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    return cleaned or "document.bin"


class LocalFileStorage(StorageBackend):
    """Local filesystem storage outside the frontend public directory."""

    def __init__(self, root_dir: str | None = None) -> None:
        settings = get_settings()
        self.root = Path(root_dir or settings.upload_storage_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve_safe_path(self, storage_key: str) -> Path:
        candidate = (self.root / storage_key).resolve()
        if not candidate.is_relative_to(self.root):
            raise ValueError("Invalid storage key path traversal attempt")
        return candidate

    def save(self, *, organization_id: str, filename: str, content: bytes) -> str:
        safe_org = re.sub(r"[^A-Za-z0-9_-]", "_", organization_id)
        safe_name = sanitize_filename(filename)
        storage_key = f"{safe_org}/{uuid.uuid4().hex}_{safe_name}"
        target = self._resolve_safe_path(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return storage_key

    def read(self, storage_key: str) -> bytes:
        target = self._resolve_safe_path(storage_key)
        return target.read_bytes()

    def delete(self, storage_key: str) -> None:
        target = self._resolve_safe_path(storage_key)
        if target.exists() and target.is_file():
            target.unlink()
