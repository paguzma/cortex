"""Configuración no secreta de la instancia (/data/config/config.json)."""
import copy
import json
import os
from datetime import datetime
from pathlib import Path

from . import paths

DEFAULTS: dict = {
    "instance": {"name": "cortex", "timezone": "UTC", "base_url": ""},
    "secrets_backend": "local",
    "infisical": {"url": "", "project_id": "", "environment": "prod"},
    "agent": {"name": "claude", "models": {"claude": "opus", "codex": "gpt-6.2-astra"},
              "claude_token_loaded_at": None},
    "git_remote": {"url": ""},
    "admin": {"password_hash": None},
    "routines": {
        "consolidate": {"enabled": True, "schedule": "30 4 * * *", "agent": "",
                        "model": ""},
        "clean": {"enabled": True, "schedule": "0 5 * * *", "agent": "", "model": "",
                  "apply": False},
        "snapshot": {"enabled": True, "schedule": "0 * * * *", "agent": "", "model": ""},
    },
    "alert_url": "",
    "clients": {},
    "setup_complete": False,
    "session_key": None,
    "installed_at": None,
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def _iso(ts: datetime) -> str:
    return ts.astimezone().isoformat(timespec="seconds")


def _migrate(stored: dict) -> dict:
    """Formato de antes de los agentes: {"claude": {model, token_loaded_at}} pasa a «agent».
    Idempotente: un config ya migrado no cambia."""
    stored = copy.deepcopy(stored)
    old = stored.pop("claude", None)
    if isinstance(old, dict) and "agent" not in stored:
        stored["agent"] = {"name": "claude",
                           "models": {"claude": old.get("model") or "opus"},
                           "claude_token_loaded_at": old.get("token_loaded_at")}
    return stored


def needs_save(path: Path | None = None) -> bool:
    """True si el archivo guardado aún no tiene la forma actual (migración o installed_at
    pendientes de persistir); cortex-init lo guarda una vez."""
    path = path or paths.config_file()
    if not path.exists():
        return True
    try:
        stored = json.loads(path.read_text())
    except ValueError:
        return False
    return "claude" in stored or not stored.get("installed_at")


def load(path: Path | None = None) -> dict:
    path = path or paths.config_file()
    if not path.exists():
        cfg = copy.deepcopy(DEFAULTS)
        cfg["installed_at"] = _iso(datetime.now())
        return cfg
    cfg = _merge(DEFAULTS, _migrate(json.loads(path.read_text())))
    if not cfg.get("installed_at"):
        # Instalación anterior a este campo: la fecha del archivo es la mejor aproximación.
        cfg["installed_at"] = _iso(datetime.fromtimestamp(path.stat().st_mtime))
    return cfg


def save(cfg: dict, path: Path | None = None) -> None:
    path = path or paths.config_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
    os.replace(tmp, path)
