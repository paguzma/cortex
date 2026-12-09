"""Los agentes que corren las rutinas (Claude, Codex) detrás de una interfaz común."""
from .base import MCP_INTERNAL_URL, MCP_WHITELIST, Driver, Mode
from .claude import ClaudeDriver
from .codex import CodexDriver

DEFAULT_AGENT = "claude"

DRIVERS: dict[str, Driver] = {"claude": ClaudeDriver(), "codex": CodexDriver()}

__all__ = ["DRIVERS", "DEFAULT_AGENT", "Driver", "MCP_INTERNAL_URL", "MCP_WHITELIST", "Mode",
           "global_driver", "model_for", "resolve"]


def _section(cfg: dict, key: str) -> dict:
    value = cfg.get(key) if isinstance(cfg, dict) else None
    return value if isinstance(value, dict) else {}


def global_driver(cfg: dict) -> Driver:
    """El agente de la instancia. Un nombre desconocido (config editada a mano) cae en Claude."""
    return DRIVERS.get(_section(cfg, "agent").get("name") or DEFAULT_AGENT, DRIVERS[DEFAULT_AGENT])


def model_for(cfg: dict, driver: Driver) -> str:
    """El modelo global de un agente: el de la config, o su default."""
    agent = _section(cfg, "agent")
    model = _section(agent, "models").get(driver.name)
    # Config de antes de los agentes: {"claude": {"model": ...}} sin sección «agent».
    if not model and "agent" not in cfg and driver.name == "claude":
        model = _section(cfg, "claude").get("model")
    return model or driver.default_model


def resolve(cfg: dict, routine: str | None) -> tuple[Driver, str]:
    """Driver y modelo efectivos de una rutina (o los globales, sin rutina).

    En la rutina, «agent» y «model» vacíos heredan: el agente global, y el modelo global del
    agente efectivo.
    """
    driver = global_driver(cfg)
    own = _section(_section(cfg, "routines"), routine) if routine else {}
    if own.get("agent") in DRIVERS:
        driver = DRIVERS[own["agent"]]
    return driver, own.get("model") or model_for(cfg, driver)
