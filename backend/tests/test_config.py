"""M0.4 - config is validated and the app refuses to start on a bad file."""

from pathlib import Path

import pytest
import yaml

from app.config import CONFIG_DIR, ConfigError, load_settings


def _copy_config(tmp_path: Path, name: str, **changes: object) -> Path:
    for f in ("app.yaml", "analysis.yaml", "models.yaml"):
        data = yaml.safe_load((CONFIG_DIR / f).read_text(encoding="utf-8"))
        if f == name:
            data.update(changes)
        (tmp_path / f).write_text(yaml.safe_dump(data), encoding="utf-8")
    return tmp_path


def test_shipped_config_loads() -> None:
    s = load_settings()
    assert s.app.server.host == "127.0.0.1"
    assert s.app.session_timeout_minutes == 30
    assert s.app.auth.max_failed_logins == 5
    assert s.analysis.night_window.start_hour == 2
    assert s.analysis.call_bank_match.window_minutes == 15


@pytest.mark.parametrize("section", ["server", "postgres", "llm"])
def test_non_loopback_host_is_refused(tmp_path: Path, section: str) -> None:
    current = yaml.safe_load((CONFIG_DIR / "app.yaml").read_text(encoding="utf-8"))[section]
    cfg = _copy_config(tmp_path, "app.yaml", **{section: {**current, "host": "0.0.0.0"}})
    with pytest.raises(ConfigError, match="host"):
        load_settings(cfg)


def test_outbound_network_cannot_be_switched_on(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path, "app.yaml", network={"allow_outbound": True})
    with pytest.raises(ConfigError, match="allow_outbound"):
        load_settings(cfg)


def test_misspelt_key_is_refused(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path, "analysis.yaml", nigth_window={"start_hour": 1, "end_hour": 2})
    with pytest.raises(ConfigError, match="nigth_window"):
        load_settings(cfg)


def test_missing_file_is_a_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match=r"app\.yaml"):
        load_settings(tmp_path)


def test_invalid_yaml_is_a_config_error(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path, "app.yaml")
    (cfg / "app.yaml").write_text("server: [", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"app\.yaml"):
        load_settings(cfg)


@pytest.mark.parametrize("minutes", [0, -5, 100000])
def test_idle_lock_cannot_be_disabled(tmp_path: Path, minutes: int) -> None:
    cfg = _copy_config(tmp_path, "app.yaml", session_timeout_minutes=minutes)
    with pytest.raises(ConfigError, match="session_timeout_minutes"):
        load_settings(cfg)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("server: { host: 127.0.0.1, port: 0 }", "server: { host: 127.0.0.1, port: 8000 }"),
        ("/pgdata", "/other"),
    ],
)
def test_settings_that_would_have_no_effect_are_refused(tmp_path: Path, old: str, new: str) -> None:
    for f in CONFIG_DIR.glob("*.yaml"):
        text = f.read_text(encoding="utf-8")
        (tmp_path / f.name).write_text(text.replace(old, new), encoding="utf-8")
    assert new in (tmp_path / "app.yaml").read_text(encoding="utf-8")
    with pytest.raises(ConfigError):
        load_settings(tmp_path)
