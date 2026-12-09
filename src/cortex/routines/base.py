"""Tipos compartidos por todas las rutinas."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..agents.base import Mode

STATUSES = ("ok", "fail")


@dataclass
class Result:
    status: str          # "ok" | "fail"
    summary: str         # una línea, para la tabla de rutinas
    detail: str = ""     # texto libre; se corta a 20 KB al guardarse

    def __post_init__(self) -> None:
        if self.status not in STATUSES:
            raise ValueError(f"status must be ok or fail, not {self.status!r}")


@dataclass
class Context:
    cfg: dict                 # config.load()
    env: dict[str, str]       # secretos resueltos (secrets.resolve_env)
    vault: Path               # /data/vault
    archive: Path             # /data/archive (repo git del historial de limpiar)
    state: Path               # /data/state/routines/<rutina> (estado propio de la rutina)
    # agent(prompt, mode, timeout) -> (rc, output): ya ligado al agente, modelo y secretos
    # efectivos de la rutina. Las rutinas no saben qué agente corre.
    agent: Callable[[str, Mode, int], tuple[int, str]] = field(repr=False, default=None)
    agent_label: str = ""     # «Codex · gpt-6.2-astra», para los reportes
