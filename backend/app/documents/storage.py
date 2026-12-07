import os
from pathlib import Path

from app.core.config import get_settings


class LocalDocumentStorage:
    def __init__(self, root: str | None = None) -> None:
        self.root = Path(root or get_settings().document_storage_root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def write(self, storage_key: str, content: bytes) -> None:
        destination = self._resolve(storage_key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as file:
            file.write(content)

    def read(self, storage_key: str) -> bytes:
        return self._resolve(storage_key).read_bytes()

    def delete(self, storage_key: str) -> None:
        destination = self._resolve(storage_key)
        try:
            destination.unlink()
        except FileNotFoundError:
            return

    def _resolve(self, storage_key: str) -> Path:
        destination = (self.root / storage_key).resolve()
        if self.root not in destination.parents:
            raise ValueError("Storage key resolves outside the document root.")
        return destination


def build_storage_key(document_id: str, extension: str) -> str:
    return os.path.join(document_id[:2], document_id, f"original{extension}")
