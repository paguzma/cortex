"""Bloques de conexión de los clientes (Claude Code y Codex) para una instancia.

Los usan `cortex-quickstart` y la página Connect de la UI: así ambos entregan exactamente
lo mismo. Sin dependencias de la UI (Starlette) para que el comando cargue liviano.
"""
import json
from urllib.parse import urlsplit, urlunsplit

MARKETPLACE_NAME = "cortex"
PLUGINS = ("cortex", "my-skills")
TOKEN_ENV = "CORTEX_MCP_TOKEN"
AGENTS = ("claude", "codex")

# Bloque marcado para ~/.codex/AGENTS.md: el instalador reemplaza lo que haya entre los
# marcadores, así volver a instalar no lo duplica.
AGENTS_MD_START = "<!-- cortex:start -->"
AGENTS_MD_END = "<!-- cortex:end -->"
AGENTS_MD = f"""{AGENTS_MD_START}
## Memoria: cortex

Tu memoria vive en **cortex**, servida por el MCP `cortex`. No guardes memoria en archivos
locales: cortex es la única fuente de verdad.

- Al empezar una tarea con contexto personal o de proyectos, busca en la memoria antes de
  preguntar o asumir: skill `mem-search` (o las tools `search_notes`, `read_note`,
  `build_context`).
- Para guardar un hecho durable usa la skill `mem-save`; al cerrar una sesión de trabajo
  significativa, `mem-close`.
- Si el MCP `cortex` no responde, avisa a la persona en vez de seguir sin memoria en silencio.
{AGENTS_MD_END}
"""


def plugins_url(base_url: str, token: str) -> str:
    parts = urlsplit(base_url)
    return urlunsplit((parts.scheme, f"cortex:{token}@{parts.netloc}",
                       parts.path.rstrip("/") + "/plugins.git", "", ""))


def mcp_url(base_url: str) -> str:
    return base_url.rstrip("/") + "/mcp"


def client_settings(base_url: str, mcp_token: str, plugins_token: str) -> dict:
    """Bloque para ~/.claude/settings.json."""
    return {
        "env": {TOKEN_ENV: mcp_token},
        "extraKnownMarketplaces": {MARKETPLACE_NAME: {
            "source": {"source": "git", "url": plugins_url(base_url, plugins_token)},
            "autoUpdate": True,
        }},
        "enabledPlugins": {f"{p}@{MARKETPLACE_NAME}": True for p in PLUGINS},
    }


def _toml_str(value: str) -> str:
    # JSON y TOML comparten las comillas dobles y los escapes básicos
    return json.dumps(value, ensure_ascii=False)


def codex_config_toml(base_url: str) -> str:
    """Bloque para ~/.codex/config.toml. No lleva tokens: el MCP lee la variable de entorno.

    El marketplace no va aquí: se agrega con `codex plugin marketplace add`, que es lo que
    recomienda Codex en vez de editar config.toml a mano.
    """
    lines = [
        "[mcp_servers.cortex]",
        f"url = {_toml_str(mcp_url(base_url))}",
        f"bearer_token_env_var = {_toml_str(TOKEN_ENV)}",
        'default_tools_approval_mode = "auto"',
    ]
    for plugin in PLUGINS:
        lines += ["", f'[plugins."{plugin}@{MARKETPLACE_NAME}"]', "enabled = true"]
    return "\n".join(lines) + "\n"


def codex_env_instructions(mcp_token: str) -> dict:
    """Cómo dejar la variable en el entorno desde el que arranca Codex, por sistema."""
    return {
        # perfil del shell para el CLI; launchctl para la app de escritorio (no sobrevive un
        # reinicio del Mac: hay que repetirlo, o dejarlo en un LaunchAgent)
        "macos": (f"echo 'export {TOKEN_ENV}=\"{mcp_token}\"' >> ~/.zshrc\n"
                  f"launchctl setenv {TOKEN_ENV} \"{mcp_token}\""),
        "linux": f"echo 'export {TOKEN_ENV}=\"{mcp_token}\"' >> ~/.bashrc",
        "windows": f"[Environment]::SetEnvironmentVariable(\"{TOKEN_ENV}\", \"{mcp_token}\", \"User\")",
    }


def codex_marketplace_command(base_url: str, plugins_token: str) -> str:
    return f"codex plugin marketplace add {plugins_url(base_url, plugins_token)}"


def codex_client(base_url: str, mcp_token: str, plugins_token: str) -> dict:
    """Todo lo que necesita una persona con Codex (CLI o app, que comparten ~/.codex)."""
    return {
        "config_toml": codex_config_toml(base_url),
        "env": {TOKEN_ENV: mcp_token},
        "env_instructions": codex_env_instructions(mcp_token),
        "marketplace_url": plugins_url(base_url, plugins_token),
        "marketplace_command": codex_marketplace_command(base_url, plugins_token),
        "plugins": [f"{p}@{MARKETPLACE_NAME}" for p in PLUGINS],
        "agents_md": AGENTS_MD,
    }
