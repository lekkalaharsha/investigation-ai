"""The installed model, if any: found, fingerprinted and started in the background (FR-14.2, 15.9)."""

import hashlib
import json
import sys
import threading
from pathlib import Path

from app.llm.client import Model, ModelError
from app.llm.server import LlamaServer
from app.logging_setup import get_logger

log = get_logger()


def verified_model(folder: Path) -> tuple[Path, str] | None:
    """The model to start and its release id, only if every model file matches manifest.json (FR-15.9).
    An unlisted or changed file means nothing is started."""
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        listed = {str(e["file"]): str(e["sha256"]) for e in manifest["files"]}
        present = sorted(folder.glob("*.gguf"))
        if not present or {p.name for p in present} != set(listed):
            return None
        for path in present:
            with path.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != listed[path.name]:
                    return None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return present[0], f"{present[0].stem}:{listed[present[0].name][:16]}"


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
            checked = verified_model(self._models)
            if checked is None:
                self.state = "failed"
                log.error("model_not_verified")
                return
            model_file, release = checked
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
