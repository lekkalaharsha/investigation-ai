"""Starts and stops llama-server with a model file, listening on this computer only (M3.1)."""

import socket
import subprocess
import time
import urllib.request
from pathlib import Path

from app.llm.client import LlamaClient, ModelError


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class LlamaServer:
    def __init__(
        self,
        binary: Path,
        model: Path,
        *,
        gpu_layers: int = 0,
        context: int = 8192,
        threads: int | None = None,
    ) -> None:
        if not binary.is_file() or not model.is_file():
            raise ModelError("model_files_missing")
        self.port = free_port()
        command = [str(binary), "-m", str(model), "--host", "127.0.0.1", "--port", str(self.port),
                   "-c", str(context), "-ngl", str(gpu_layers), "--jinja"]  # fmt: skip
        if threads:
            command += ["-t", str(threads)]
        self.process = subprocess.Popen(  # noqa: S603 - fixed program and arguments
            command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )  # fmt: skip
        self.url = f"http://127.0.0.1:{self.port}"
        self.name = model.stem

    def wait_until_ready(self, seconds: float = 180) -> LlamaClient:
        open_url = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise ModelError("model_server_stopped")
            try:
                with open_url(f"{self.url}/health", timeout=2) as response:
                    if response.status == 200:
                        return LlamaClient(self.url, self.name)
            except OSError:
                pass
            time.sleep(0.5)
        self.stop()
        raise ModelError("model_server_timeout")

    def stop(self) -> None:
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(10)
            except subprocess.TimeoutExpired:
                self.process.kill()
