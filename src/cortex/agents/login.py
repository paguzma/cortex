"""Login de Codex por código de dispositivo (`codex login --device-auth`) para la UI.

El proceso corre desacoplado de la petición (sesión propia) y escribe en un log; su estado
mínimo (pid, inicio) queda en un JSON junto al log, así cualquier worker de uvicorn, o uno
reiniciado, sabe en qué va el login. El código de salida lo deja un `sh` envoltorio en un
archivo aparte: quien lanzó el proceso puede no ser quien pregunta.

Nunca se lee ni se devuelve el contenido de auth.json: solo si existe una sesión (la
detección es la del driver).
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from .. import paths
from .codex import CodexDriver

TIMEOUT = 15 * 60   # el código de dispositivo vence a los 15 minutos
STATES = ("idle", "pending", "connected", "failed", "expired")

RX_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]")
RX_URL = re.compile(r"https://[^\s\"'<>]+")
RX_CODE = re.compile(r"\b[A-Z0-9]{4}-[A-Z0-9]{4,6}\b")
# Cualquier cosa con forma de token o JWT que se cuele en una línea de error se tapa.
RX_SECRET = re.compile(r"[A-Za-z0-9_\-\.=+/]{32,}")


@dataclass
class LoginState:
    state: str = "idle"
    url: str | None = None
    code: str | None = None
    started_at: str | None = None
    detail: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


# --- puntos de inyección para las pruebas ---------------------------------------------------

_children: dict[int, subprocess.Popen] = {}


def _spawn(cmd: list[str], env: dict[str, str], log: Path, rc_file: Path) -> int:
    """Lanza el login desacoplado; un `sh` anota el código de salida al terminar."""
    script = '"$@" >>"$LOGIN_LOG" 2>&1; echo $? >"$LOGIN_RC"'
    proc = subprocess.Popen(["sh", "-c", script, "sh", *cmd],
                            env={**env, "LOGIN_LOG": str(log), "LOGIN_RC": str(rc_file)},
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True)
    _children[proc.pid] = proc
    return proc.pid


def _alive(pid: int) -> bool:
    child = _children.get(pid)
    if child is not None:   # lanzado por este worker: poll() además lo cosecha (sin zombis)
        if child.poll() is None:
            return True
        _children.pop(pid, None)
        return False
    try:
        os.kill(pid, 0)
    except (OSError, TypeError):
        return False
    return True


def _kill(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGTERM)   # sesión propia: el grupo es el pid
    except (OSError, TypeError):
        pass
    _alive(pid)


_clock = time.time


# --- archivos -----------------------------------------------------------------------------

def login_dir() -> Path:
    return paths.state_dir() / "agents" / "codex"


def log_file() -> Path:
    return login_dir() / "login.log"


def state_file() -> Path:
    return login_dir() / "login.json"


def rc_file() -> Path:
    return login_dir() / "login.rc"


def _driver() -> CodexDriver:
    return CodexDriver()


def _read_state() -> dict | None:
    try:
        data = json.loads(state_file().read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and "started" in data else None


def _read_rc() -> int | None:
    try:
        return int(rc_file().read_text().strip())
    except (OSError, ValueError):
        return None


def _log_text() -> str:
    try:
        return RX_ANSI.sub("", log_file().read_text(errors="replace"))
    except OSError:
        return ""


def parse(text: str) -> tuple[str | None, str | None]:
    """El link y el código del log (ya sin colores). El código va después de «one-time code»."""
    text = RX_ANSI.sub("", text)
    url = next(iter(RX_URL.findall(text)), None)
    anchor = text.lower().find("one-time code")
    match = RX_CODE.search(text, anchor if anchor >= 0 else 0)
    return (url.rstrip(".,)") if url else None), (match.group(0) if match else None)


def _last_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return "the login ended without output"
    return RX_SECRET.sub("[redacted]", lines[-1])[:200]


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


# --- API ----------------------------------------------------------------------------------

def status() -> LoginState:
    data = _read_state()
    if data is None:
        if _driver().has_session():
            return LoginState("connected", detail="signed in with ChatGPT")
        return LoginState("idle")
    started = float(data["started"])
    text = _log_text()
    url, code = parse(text)
    base = dict(url=url, code=code, started_at=_iso(started))
    rc = _read_rc()
    if rc is None and _alive(data.get("pid")):
        if _clock() - started > TIMEOUT:
            _kill(data.get("pid"))
            return LoginState("expired", detail="the code expired: sign in again", **base)
        return LoginState("pending", detail="waiting for you to enter the code", **base)
    if rc == 0 and _driver().has_session():
        return LoginState("connected", detail="signed in with ChatGPT", **base)
    if _clock() - started > TIMEOUT:
        return LoginState("expired", detail="the code expired: sign in again", **base)
    if rc == 0:
        return LoginState("failed", detail="the login finished but no session was saved", **base)
    if rc is None:
        return LoginState("failed", detail="the login process stopped: "
                          + _last_line(text), **base)
    return LoginState("failed", detail=_last_line(text), **base)


def start() -> LoginState:
    """Lanza un login; si ya hay uno en curso, devuelve ese (un login a la vez)."""
    current = status()
    if current.state == "pending":
        return current
    driver = _driver()
    driver.write_config()   # CODEX_HOME 0700 y config.toml con el store «file»
    directory = login_dir()
    directory.mkdir(parents=True, exist_ok=True)
    for stale in (rc_file(), state_file()):
        stale.unlink(missing_ok=True)
    log = log_file()
    log.write_text("")
    env = {**os.environ, "CODEX_HOME": str(driver.home())}
    started = _clock()
    pid = _spawn(["codex", "login", "--device-auth"], env, log, rc_file())
    tmp = state_file().with_suffix(".tmp")
    tmp.write_text(json.dumps({"pid": pid, "started": started}))
    tmp.replace(state_file())
    return status()


def cancel() -> LoginState:
    """Corta el login en curso y olvida su estado."""
    data = _read_state()
    if data is not None:
        if _read_rc() is None:
            _kill(data.get("pid"))
        for leftover in (state_file(), rc_file(), log_file()):
            leftover.unlink(missing_ok=True)
    return status()


def logout() -> LoginState:
    """Cierra la sesión de ChatGPT: borra auth.json (la UI pide confirmación antes)."""
    cancel()
    (_driver().home() / "auth.json").unlink(missing_ok=True)
    return status()
