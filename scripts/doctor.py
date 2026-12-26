#!/usr/bin/env python3
"""Environment doctor for InvestigationAI. Stdlib only. Exit 1 if any FAIL.  Usage: python scripts/doctor.py [--json]"""
from __future__ import annotations

import ctypes
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
R: list[tuple[str, str, str]] = []


def add(s: str, c: str, d: str = "") -> None:
    R.append((s, c, d))


def run(cmd: list[str]) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        return p.returncode, (p.stdout or p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, str(e)


def env() -> dict[str, str]:
    out, p = dict(os.environ), ROOT / ".env"
    if p.exists():
        for ln in p.read_text(encoding="utf-8").splitlines():
            ln = ln.strip()
            if ln and not ln.startswith("#") and "=" in ln:
                k, v = ln.split("=", 1)
                out.setdefault(k.strip(), v.split("#", 1)[0].strip())
    return out


def ram_gb() -> float | None:
    if sys.platform == "win32":
        class MemStatus(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong)] + [
                (f"x{i}", ctypes.c_ulonglong) for i in range(6)
            ]

        m = MemStatus()
        m.length = ctypes.sizeof(MemStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):  # type: ignore[attr-defined]
            return m.total / 2**30
    elif Path("/proc/meminfo").exists():
        for ln in Path("/proc/meminfo").read_text().splitlines():
            if ln.startswith("MemTotal"):
                return int(ln.split()[1]) / 2**20
    return None


def powershell(script: str) -> str:
    return run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script])[1]


def bitlocker() -> tuple[str, str]:
    """NFR-Sec: encryption at rest. The shell property can be read without administrator rights."""
    drive = os.environ.get("LOCALAPPDATA", "C:")[:2]
    value = powershell(
        f"(New-Object -ComObject Shell.Application).NameSpace('{drive}').Self"
        ".ExtendedProperty('System.Volume.BitLockerProtection')"
    )
    if value in ("1", "3", "5"):  # on, encrypting, suspended with data encrypted
        return ("PASS" if value == "1" else "WARN"), f"{drive} " + {"1": "on", "3": "encrypting", "5": "suspended"}[value]
    return "WARN", f"{drive} is not protected - case data would be stored unencrypted"


def webview2() -> str:
    key = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    return powershell(
        f"foreach($r in 'HKLM:\\SOFTWARE\\WOW6432Node\\{key}','HKLM:\\SOFTWARE\\{key}','HKCU:\\SOFTWARE\\{key}')"
        "{$v=(Get-ItemProperty $r -ErrorAction SilentlyContinue).pv; if($v){$v;break}}"
    )


def main() -> int:
    e = env()
    add("PASS" if sys.version_info >= (3, 11) else "FAIL", "python >= 3.11", platform.python_version())
    add("PASS" if shutil.which("node") else "WARN", "node (UI build)", shutil.which("node") or "missing")
    r = ram_gb()
    add("PASS" if r and r >= 16 else "WARN", "RAM >= 16 GB", f"{r:.1f} GB" if r else "unknown")
    free = shutil.disk_usage(ROOT).free / 2**30
    add("PASS" if free >= 50 else "WARN", "free disk >= 50 GB", f"{free:.0f} GB")
    rc, out = run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"])
    add("PASS" if rc == 0 else "WARN", "NVIDIA GPU (optional)", out if rc == 0 else "none - CPU tier (3-4B model)")
    pg = e.get("PG_BIN_DIR", "") or str(ROOT / "vendor" / "pgsql" / "bin")
    pgctl = Path(pg) / ("pg_ctl.exe" if os.name == "nt" else "pg_ctl") if pg else None
    add("PASS" if pgctl and pgctl.exists() else "WARN", "PostgreSQL 16 binaries (PG_BIN_DIR)", pg or "not set")
    ls = e.get("LLAMA_SERVER", "")
    add("PASS" if ls and Path(ls).exists() else "WARN", "llama-server (LLAMA_SERVER)", ls or "not set")
    rel = ROOT / e.get("MODEL_RELEASE_DIR", "models/current")
    add("PASS" if (rel / "model.gguf").exists() else "WARN", "model release (model.gguf + MANIFEST.json)", str(rel))
    syn = ROOT / "data/synthetic/gold_qa.jsonl"
    add("PASS" if syn.exists() else "WARN", "synthetic data generated", str(syn) if syn.exists() else "run `make data`")
    if sys.platform == "win32":
        status, detail = bitlocker()
        add(status, "disk encryption (BitLocker)", detail)
        version = webview2()
        add("PASS" if version else "FAIL", "WebView2 runtime (app window)", version or "missing")
    ui = ROOT / "frontend/dist/index.html"
    add("PASS" if ui.exists() else "WARN", "UI built", "" if ui.exists() else "run `make ui`")
    host = e.get("BIND_HOST", "127.0.0.1")
    add("PASS" if host == "127.0.0.1" else "FAIL", "BIND_HOST is loopback", host)
    for mod in ("pdfplumber", "openpyxl"):
        try:
            __import__(mod)
            add("PASS", f"python module {mod}")
        except ImportError:
            add("WARN", f"python module {mod}", "pip install -e backend[dev] (needed from M2; the generator needs neither)")
    if "--json" in sys.argv:
        print(json.dumps([dict(zip(("status", "check", "detail"), x, strict=True)) for x in R], indent=1))
    else:
        for s, c, d in R:
            print(f"[{s:4}] {c}  {d}")
    return 1 if any(s == "FAIL" for s, _, _ in R) else 0


if __name__ == "__main__":
    sys.exit(main())
