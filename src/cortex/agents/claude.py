"""Driver de Claude Code (modo headless, `claude -p`).

Nunca usa --bare: con --bare la autenticación es solo por ANTHROPIC_API_KEY y el token de
suscripción dejaría de servir.
"""
import json
import os
import re
import subprocess
from pathlib import Path

from .. import paths
from .base import EXPIRED_TAIL, MCP_INTERNAL_URL, MCP_WHITELIST, Mode, check_with, fresh_cwd

CREDENTIAL_KEYS = ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")

# Errores de autenticación del CLI. Conservador: solo frases que el CLI escribe cuando la
# credencial no sirve, nunca un «401» suelto.
EXPIRED_PATTERNS = (
    r"invalid api key",
    r"oauth token (?:has )?expired",
    r"authentication_error",
    r"please run /login",
    r"\b401\b[^\n]{0,40}(?:unauthorized|authentication)",
)


class ClaudeDriver:
    name = "claude"
    label = "Claude"
    default_model = "opus"
    expired_message = "Claude token invalid"

    def credential(self, env: dict[str, str]) -> str | None:
        return next((key for key in CREDENTIAL_KEYS if env.get(key)), None)

    def child_env(self, env: dict[str, str]) -> dict[str, str]:
        """El entorno del proceso, los secretos, y solo UNA credencial de Claude.

        Si están las dos, gana el token de suscripción y la API key se quita, para que el
        CLI no cobre por API sin que nadie lo haya pedido.
        """
        out = {**os.environ, **env}
        if out.get("CLAUDE_CODE_OAUTH_TOKEN"):
            out.pop("ANTHROPIC_API_KEY", None)
        return out

    def mcp_config_file(self) -> Path:
        """Config MCP interna: el CLI habla con basic-memory directo, sin pasar por Caddy."""
        target = paths.state_dir() / "agents" / self.name / "mcp.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"mcpServers": {"cortex": {"type": "http",
                                                                "url": MCP_INTERNAL_URL}}}))
        return target

    def command(self, mode: Mode, model: str) -> list[str]:
        if mode not in ("text", "mcp"):
            raise ValueError(f"unknown agent mode {mode!r}")
        # Ninguna herramienta built-in (ni shell ni archivos). En mcp solo existe el MCP interno
        # (--strict-mcp-config ignora cualquier otro) y solo se aprueban las tools de la lista
        # blanca; en headless, todo lo demás queda denegado.
        cmd = ["claude", "-p", "--model", model, "--no-session-persistence",
               "--setting-sources", "user", "--tools", ""]
        if mode == "mcp":
            cmd += ["--mcp-config", str(self.mcp_config_file()), "--strict-mcp-config",
                    "--allowedTools", *(f"mcp__cortex__{tool}" for tool in MCP_WHITELIST)]
        return cmd

    def run(self, prompt: str, *, mode: Mode, model: str, env: dict[str, str],
            timeout: int = 3600, run=subprocess.run) -> tuple[int, str]:
        cmd = self.command(mode, model)
        # El prompt va por stdin: por argv, más de 128 KiB hace fallar exec con E2BIG.
        try:
            result = run(cmd, cwd=str(fresh_cwd(self.name)), env=self.child_env(env),
                         input=prompt, capture_output=True, text=True, timeout=timeout)
        except FileNotFoundError:
            return 127, "the Claude CLI is not installed"
        except subprocess.TimeoutExpired:
            return 124, f"Claude did not finish within {timeout} s"
        return result.returncode, (result.stdout or "") + (result.stderr or "")

    def check(self, env: dict[str, str], model: str, run=subprocess.run) -> tuple[bool, str]:
        return check_with(self, env, model, run=run)

    def expired(self, output: str) -> bool:
        tail = (output or "")[-EXPIRED_TAIL:].lower()
        return any(re.search(p, tail) for p in EXPIRED_PATTERNS)
