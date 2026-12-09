import json
import os
import stat
from datetime import datetime

from cortex import config, init, paths


def test_defaults_when_missing(data):
    cfg = config.load()
    assert cfg is not config.DEFAULTS
    assert datetime.fromisoformat(cfg.pop("installed_at")).tzinfo is not None   # recién creada
    assert cfg == {k: v for k, v in config.DEFAULTS.items() if k != "installed_at"}


def test_roundtrip_and_mode(data):
    cfg = config.load()
    cfg["instance"]["name"] = "mi-cortex"
    config.save(cfg)
    assert config.load()["instance"]["name"] == "mi-cortex"
    assert stat.S_IMODE(paths.config_file().stat().st_mode) == 0o600


def test_new_default_keys_appear_in_old_config(data):
    paths.config_dir().mkdir(parents=True)
    paths.config_file().write_text(json.dumps({"instance": {"name": "viejo"}}))
    cfg = config.load()
    assert cfg["instance"]["name"] == "viejo"
    assert cfg["instance"]["timezone"] == "UTC"
    assert cfg["agent"]["models"] == {"claude": "opus", "codex": "gpt-6.2-astra"}
    assert "claude" not in cfg


# Config tal como lo escribe la versión en producción (antes de los agentes).
PRODUCTION = {
    "instance": {"name": "cortex", "timezone": "America/Santiago",
                 "base_url": "https://cortex.example.net"},
    "secrets_backend": "infisical",
    "infisical": {"url": "https://secrets.example.net", "project_id": "abc", "environment": "prod"},
    "claude": {"model": "claude-opus-5-5", "token_loaded_at": "2026-09-01"},
    "git_remote": {"url": "git@github.com:someone/vault.git"},
    "admin": {"password_hash": "scrypt$x"},
    "routines": {
        "consolidate": {"enabled": True, "schedule": "30 4 * * *", "model": ""},
        "clean": {"enabled": True, "schedule": "0 5 * * *", "model": "sonnet", "apply": True},
        "snapshot": {"enabled": False, "schedule": "0 * * * *", "model": ""},
    },
    "alert_url": "",
    "clients": {"tok": "laptop"},
    "setup_complete": True,
    "session_key": "k",
}


def write_production(mtime: float | None = None):
    paths.config_dir().mkdir(parents=True, exist_ok=True)
    paths.config_file().write_text(json.dumps(PRODUCTION))
    if mtime is not None:
        os.utime(paths.config_file(), (mtime, mtime))


def test_production_config_is_migrated(data):
    write_production(mtime=datetime(2026, 8, 25, 12, 0).timestamp())
    cfg = config.load()
    assert "claude" not in cfg
    assert cfg["agent"] == {"name": "claude",
                            "models": {"claude": "claude-opus-5-5", "codex": "gpt-6.2-astra"},
                            "claude_token_loaded_at": "2026-09-01"}
    assert cfg["routines"]["clean"] == {"enabled": True, "schedule": "0 5 * * *", "agent": "",
                                        "model": "sonnet", "apply": True}
    assert cfg["routines"]["snapshot"]["enabled"] is False
    installed = datetime.fromisoformat(cfg["installed_at"])
    assert installed.tzinfo is not None
    assert installed.replace(tzinfo=None) == datetime(2026, 8, 25, 12, 0)   # mtime en hora local
    assert config.needs_save()


def test_old_model_missing_falls_back_to_opus(data):
    paths.config_dir().mkdir(parents=True)
    paths.config_file().write_text(json.dumps({"claude": {"token_loaded_at": None}}))
    assert config.load()["agent"]["models"]["claude"] == "opus"


def test_migration_is_persisted_and_idempotent(data):
    write_production(mtime=datetime(2026, 8, 25, 12, 0).timestamp())
    first = config.load()
    config.save(first)
    stored = json.loads(paths.config_file().read_text())
    assert "claude" not in stored and stored["agent"]["models"]["claude"] == "claude-opus-5-5"
    assert stored["installed_at"] == first["installed_at"]
    assert not config.needs_save()
    # cargar y guardar otra vez no cambia nada (aunque cambie el mtime del archivo)
    os.utime(paths.config_file(), (0, 0))
    assert config.load() == first
    config.save(config.load())
    assert json.loads(paths.config_file().read_text()) == stored


def test_agent_section_wins_over_a_stray_claude_key(data):
    paths.config_dir().mkdir(parents=True)
    paths.config_file().write_text(json.dumps({"agent": {"name": "codex"},
                                               "claude": {"model": "viejo"}}))
    cfg = config.load()
    assert cfg["agent"]["name"] == "codex" and cfg["agent"]["models"]["claude"] == "opus"
    assert "claude" not in cfg


def test_init_persists_migration_once(data, capsys):
    write_production(mtime=datetime(2026, 8, 25, 12, 0).timestamp())
    init.main()
    stored = json.loads(paths.config_file().read_text())
    assert "claude" not in stored and stored["installed_at"].startswith("2026-08-25T12:00:00")
    assert not config.needs_save()
    init.main()
    assert json.loads(paths.config_file().read_text())["installed_at"] == stored["installed_at"]


def test_init_on_a_fresh_instance_saves_installed_at(data, capsys):
    init.main()
    stored = json.loads(paths.config_file().read_text())
    assert datetime.fromisoformat(stored["installed_at"]).tzinfo is not None
