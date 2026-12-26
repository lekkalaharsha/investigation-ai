"""Starts the real app as its own process."""

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import psutil


class RunningApp:
    def __init__(self, data: Path) -> None:
        self.data = data
        self.ready_file = data / "ready.json"
        self.process = subprocess.Popen(
            [sys.executable, "-m", "app.desktop", "--headless", str(self.ready_file), "--data-dir", str(data)]
        )
        deadline = time.monotonic() + 60
        while not self.ready_file.exists():
            assert self.process.poll() is None, f"app ended early with {self.process.returncode}"
            assert time.monotonic() < deadline, "app did not start"
            time.sleep(0.1)
        info: dict[str, Any] = json.loads(self.ready_file.read_text())
        self.port: int = info["port"]
        self.http = httpx.Client(
            base_url=f"http://127.0.0.1:{self.port}/api",
            headers={"Authorization": f"Bearer {info['launch_token']}"},
            timeout=15,
        )

    def tree(self) -> list[psutil.Process]:
        me = psutil.Process(self.process.pid)
        return [me, *me.children(recursive=True), *postgres_of(self.data)]

    def kill(self) -> None:
        """Like Task Manager's End task: no clean-up code runs."""
        self.ready_file.unlink()
        me = psutil.Process(self.process.pid)
        for p in [*me.children(recursive=True), me]:
            if p.is_running() and p.name().lower().startswith("python"):
                p.kill()
        self.process.wait(10)

    def close(self) -> int:
        self.ready_file.unlink(missing_ok=True)
        return self.process.wait(40)


def postgres_of(data: Path) -> list[psutil.Process]:
    pid_file = data / "pgdata" / "postmaster.pid"
    if not pid_file.exists():
        return []
    main = psutil.Process(int(pid_file.read_text().split()[0]))
    return [main, *main.children(recursive=True)]
