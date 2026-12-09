"""Driver de Codex (modo headless, `codex exec`).

Codex lee archivos por la shell: con la shell apagada, sin búsqueda web y sin imágenes, el
modelo no tiene más mundo que el prompt y, en modo mcp, las tools de la lista blanca.
"""
import json
import os
import re
import subprocess
from pathlib import Path

from .. import paths
from .base import EXPIRED_TAIL, MCP_INTERNAL_URL, MCP_WHITELIST, Mode, check_with, fresh_cwd

SESSION = "chatgpt-session"
API_KEY = "CODEX_API_KEY"

# Errores de autenticación del CLI. Conservador: solo frases de sesión o credencial, nunca
# un «401» suelto.
EXPIRED_PATTERNS = (
    r"\b401\b[^\n]{0,40}unauthorized",
    r"refresh token",
    r"not logged in",
    r"please run [`'\"]?codex login",
    r"log out and sign in again",
)


# Herramientas que Codex trae prendidas por defecto y que ningún agente de cortex usa: se
# apagan en los dos modos. Una tupla para poder ajustarla según la versión del CLI.
FEATURES_OFF = ("features.apps=false", "features.browser_use=false",
                "features.computer_use=false")

# bubblewrap sin namespaces de usuario: el sandbox read-only no puede levantar en este host.
SANDBOX_PATTERNS = ("no permissions to create new namespace",)


def _toml_list(items) -> str:
    return "[" + ", ".join(json.dumps(i) for i in items) + "]"


def config_toml() -> str:
    """El config.toml de cortex: es suyo entero, se reescribe antes de cada corrida."""
    return "\n".join([
        "# Generado por cortex antes de cada corrida: los cambios a mano se pierden.",
        'cli_auth_credentials_store = "file"',
        "check_for_update_on_startup = false",
        "",
        "[history]",
        'persistence = "none"',
        "",
        "[analytics]",
        "enabled = false",
        "",
        "[mcp_servers.cortex]",
        f"url = {json.dumps(MCP_INTERNAL_URL)}",
        "enabled = false",
        f"enabled_tools = {_toml_list(MCP_WHITELIST)}",
        'default_tools_approval_mode = "approve"',
        "",
    ])


class CodexDriver:
    name = "codex"
    label = "Codex"
    default_model = "gpt-6.2-astra"
    expired_message = "Codex session expired: sign in again"
    sandbox_message = "Codex sandbox unavailable on this host"

    def home(self) -> Path:
        return paths.codex_home()

    def has_session(self) -> bool:
        """Una sesión de ChatGPT: auth.json con refresh token (el CLI la renueva solo)."""
        try:
            data = json.loads((self.home() / "auth.json").read_text())
        except (OSError, ValueError):
            return False
        tokens = data.get("tokens") if isinstance(data, dict) else None
        return isinstance(tokens, dict) and bool(tokens.get("refresh_token"))

    def credential(self, env: dict[str, str]) -> str | None:
        if self.has_session():
            return SESSION
        return API_KEY if env.get(API_KEY) else None

    def child_env(self, env: dict[str, str]) -> dict[str, str]:
        """El entorno del proceso, los secretos y el CODEX_HOME de cortex.

        Con sesión de ChatGPT la API key se quita: gana la suscripción, para que el CLI no
        cobre por uso sin que nadie lo haya pedido.
        """
        out = {**os.environ, **env, "CODEX_HOME": str(self.home())}
        if self.has_session():
            out.pop(API_KEY, None)
        return out

    def write_config(self) -> Path:
        home = self.home()
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        target = home / "config.toml"
        tmp = target.with_name("config.toml.tmp")
        tmp.write_text(config_toml())
        tmp.replace(target)
        return target

    def command(self, mode: Mode, model: str) -> list[str]:
        if mode not in ("text", "mcp"):
            raise ValueError(f"unknown agent mode {mode!r}")
        cmd = ["codex", "exec", "-", "--ephemeral", "--skip-git-repo-check",
               "-s", "read-only", "-m", model,
               "-c", 'approval_policy="never"',
               "-c", "features.shell_tool=false",
               "-c", 'web_search="disabled"',
               "-c", "features.view_image=false"]
        for flag in FEATURES_OFF:
            cmd += ["-c", flag]
        if mode == "mcp":   # el servidor cortex está en config.toml, apagado salvo aquí
            cmd += ["-c", "mcp_servers.cortex.enabled=true"]
        return cmd

    def run(self, prompt: str, *, mode: Mode, model: str, env: dict[str, str],
            timeout: int = 3600, run=subprocess.run) -> tuple[int, str]:
        cmd = self.command(mode, model)
        self.write_config()
        # El prompt va por stdin («-»): por argv, más de 128 KiB hace fallar exec con E2BIG.
        try:
            result = run(cmd, cwd=str(fresh_cwd(self.name)), env=self.child_env(env),
                         input=prompt, capture_output=True, text=True, timeout=timeout)
        except FileNotFoundError:
            return 127, "the Codex CLI is not installed"
        except subprocess.TimeoutExpired:
            return 124, f"Codex did not finish within {timeout} s"
        # stdout es solo la respuesta final; stderr trae la traza (con el prompt). Solo se
        # suma si falló, para explicar por qué.
        if result.returncode == 0:
            return 0, result.stdout or ""
        return result.returncode, (result.stdout or "") + (result.stderr or "")

    def check(self, env: dict[str, str], model: str, run=subprocess.run) -> tuple[bool, str]:
        return check_with(self, env, model, run=run)

    def expired(self, output: str) -> bool:
        tail = (output or "")[-EXPIRED_TAIL:].lower()
        return any(re.search(p, tail) for p in EXPIRED_PATTERNS)

    def sandbox_unavailable(self, output: str) -> bool:
        tail = (output or "")[-EXPIRED_TAIL:].lower()
        return any(p in tail for p in SANDBOX_PATTERNS)
