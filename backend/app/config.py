"""Reads config/*.yaml. Any problem raises ConfigError before anything else starts."""

import os
import sys
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from app.core.config import Settings

# PyInstaller unpacks data files under sys._MEIPASS; in development they sit in the repository.
RESOURCE_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
CONFIG_DIR = RESOURCE_ROOT / "config"
UI_DIR = RESOURCE_ROOT / "frontend" / "dist"


class ConfigError(Exception):
    """The configuration is missing or unsafe."""


def _read(path: Path) -> Any:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeDecodeError) as e:
        raise ConfigError(f"cannot read {path.name}: {type(e).__name__}") from e


def load_settings(config_dir: Path = CONFIG_DIR) -> Settings:
    raw = {name: _read(config_dir / f"{name}.yaml") for name in ("app", "analysis", "models")}
    try:
        return Settings.model_validate(raw)
    except ValidationError as e:
        problems = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
        raise ConfigError(f"invalid configuration - {problems}") from e


def default_data_root() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        raise ConfigError("LOCALAPPDATA is not set")
    return Path(base) / "InvestigationAI"


def pg_bin_dir() -> Path:
    """Folder with initdb/pg_ctl: PG_BIN_DIR when set (dev), else the copy shipped with the app."""
    chosen = Path(os.environ.get("PG_BIN_DIR") or RESOURCE_ROOT / "vendor" / "pgsql" / "bin")
    if not (chosen / "pg_ctl.exe").exists() and not (chosen / "pg_ctl").exists():
        raise ConfigError("PostgreSQL 16 programs not found (see docs/ENVIRONMENT.md)")
    return chosen
