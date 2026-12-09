"""Lo común a todos los agentes: modos, lista blanca del MCP y la interfaz de un driver."""
import shutil
import subprocess
from pathlib import Path
from typing import Literal, Protocol

from .. import paths

# text: el modelo no tiene ninguna herramienta. mcp: solo las tools de la lista blanca del MCP
# interno de cortex. No hay otro modo: ningún agente recibe shell ni herramientas de archivos.
Mode = Literal["text", "mcp"]
MODES = ("text", "mcp")

# Lo único que un agente puede hacer en el vault. Fuera: borrar notas, crear o borrar
# proyectos y todo lo demás que exponga basic-memory.
MCP_WHITELIST = ("read_note", "read_content", "view_note", "search_notes", "build_context",
                 "list_directory", "recent_activity", "write_note", "edit_note", "move_note")

# El MCP sin pasar por Caddy ni por el token: solo se alcanza desde dentro del contenedor.
MCP_INTERNAL_URL = "http://127.0.0.1:8766/mcp"

CHECK_PROMPT = "Reply with exactly one word: ok"
CHECK_TIMEOUT = 180
# El aviso de credencial vencida sale del final de la salida: ahí escriben los CLIs el error,
# y así un texto del modelo que hable de tokens no lo dispara.
EXPIRED_TAIL = 4000


class Driver(Protocol):
    name: str                 # "claude" | "codex"
    label: str                # "Claude" | "Codex"
    default_model: str
    expired_message: str      # resumen de una rutina que falló por credencial vencida

    def credential(self, env: dict[str, str]) -> str | None: ...

    def check(self, env: dict[str, str], model: str,
              run=subprocess.run) -> tuple[bool, str]: ...

    def run(self, prompt: str, *, mode: Mode, model: str, env: dict[str, str],
            timeout: int = 3600, run=subprocess.run) -> tuple[int, str]: ...

    def expired(self, output: str) -> bool: ...


def fresh_cwd(name: str) -> Path:
    """La carpeta de trabajo del agente, creada y vaciada: el agente no ve nada en disco."""
    cwd = paths.agent_cwd(name)
    cwd.mkdir(parents=True, exist_ok=True)
    for child in cwd.iterdir():
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()
    return cwd


def known_failure(driver: Driver, output: str) -> str | None:
    """El motivo conocido de una corrida fallida, para el resumen: el sandbox del agente no
    levanta en este host (si el driver lo sabe reconocer) o la credencial venció."""
    sandbox = getattr(driver, "sandbox_unavailable", None)
    if sandbox is not None and sandbox(output):
        return driver.sandbox_message
    if driver.expired(output):
        return driver.expired_message
    return None


def check_with(driver: Driver, env: dict[str, str], model: str,
               run=subprocess.run) -> tuple[bool, str]:
    """Prueba de conexión: una corrida mínima en modo text, igual que la de una rutina."""
    if not driver.credential(env):
        return False, f"no {driver.label} credential configured"
    rc, output = driver.run(CHECK_PROMPT, mode="text", model=model, env=env,
                            timeout=CHECK_TIMEOUT, run=run)
    if rc in (124, 127):   # el driver ya explica qué pasó (sin CLI, sin respuesta a tiempo)
        return False, output
    if rc != 0:
        reason = known_failure(driver, output)
        if reason:
            return False, reason
        return False, f"{driver.label} failed (exit {rc}): {output.strip()[:200]}"
    return True, f"{driver.label} answered using model {model}"
