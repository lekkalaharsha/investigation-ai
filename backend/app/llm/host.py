"""The installed model, if any: found, fingerprinted and started in the background (FR-14.2, 15.9)."""

import hashlib
import sys
import threading
from pathlib import Path

from app.llm.client import Model, ModelError
from app.llm.server import LlamaServer
from app.logging_setup import get_logger

log = get_logger()


def release_of(model_file: Path) -> str:
    """Identifies exactly which weights answered: file name and the start of its SHA-256."""
    with model_file.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    return f"{model_file.stem}:{digest[:16]}"


class ModelHost:
    """state is 'absent' (nothing installed), 'loading', 'ready' or 'failed'."""

    def __init__(self, models_dir: Path, binary: Path, *, gpu_layers: int = 0) -> None:
        self._models, self._binary, self._gpu_layers = models_dir, binary, gpu_layers
        self._server: LlamaServer | None = None
        self.model: Model | None = None
        self.release: str | None = None
        self.state = "absent"
        self._thread: threading.Thread | None = None

    def find(self) -> Path | None:
        files = sorted(self._models.glob("*.gguf")) if self._models.is_dir() else []
        return files[0] if files and self._binary.is_file() else None

    def start(self) -> None:
        found = self.find()
        if found is None:
            return
        self.state = "loading"
        self._thread = threading.Thread(target=self._load, args=(found,), name="model", daemon=True)
        self._thread.start()

    def _load(self, model_file: Path) -> None:
        try:
            release = release_of(model_file)
            self._server = LlamaServer(self._binary, model_file, gpu_layers=self._gpu_layers)
            self.model = self._server.wait_until_ready()
            self.release, self.state = release, "ready"
        except (ModelError, OSError):
            self.state = "failed"
            log.exception("model_start_failed")

    def stop(self) -> None:
        if self._server:
            self._server.stop()
        self.model = None


def llama_binary(resource_root: Path) -> Path:
    return (
        resource_root
        / "vendor"
        / "llama"
        / ("llama-server.exe" if sys.platform == "win32" else "llama-server")
    )
