"""Propuestas de skills y lo que la persona decidió. Lo descartado se guarda: así no vuelve."""
import fcntl
import json
import os
import tempfile
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .. import paths

PENDING, APPROVED, DISMISSED = "pending", "approved", "dismissed"


class StoreError(RuntimeError):
    pass


def proposals_file() -> Path:
    return paths.state_dir() / "skills" / "proposals.json"


def load() -> list[dict]:
    """Un archivo dañado es un error, no una lista vacía: escribir encima borraría lo descartado."""
    try:
        data = json.loads(proposals_file().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        raise StoreError(f"cannot read {proposals_file().name}: {type(exc).__name__}") from exc
    if not isinstance(data, list) or not all(isinstance(p, dict) and "id" in p for p in data):
        raise StoreError(f"{proposals_file().name} does not hold a list of proposals")
    return data


def pending() -> list[dict]:
    return [p for p in load() if p.get("status") == PENDING]


def get(proposal_id: str) -> dict | None:
    return next((p for p in load() if p["id"] == proposal_id), None)


@contextmanager
def _locked():
    """La rutina nocturna y la UI de setup son procesos distintos y escriben el mismo archivo."""
    target = proposals_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target.with_suffix(".lock"), "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield


def _save(items: list[dict]) -> None:
    target = proposals_file()
    fd, tmp = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(items, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def add(items: list[dict]) -> int:
    with _locked():
        current = load()
        known = {p["id"] for p in current}
        fresh = [dict(i, status=PENDING, ts=_now()) for i in items if i["id"] not in known]
        if fresh:
            _save(current + fresh)
    return len(fresh)


def decide(proposal_id: str, status: str, action: Callable[[], None] | None = None) -> bool:
    """Marca una propuesta pendiente. False si no existe o ya estaba decidida.

    `action` (publicar) corre bajo el mismo candado y solo si sigue pendiente: dos pestañas no
    pueden aprobar y descartar a la vez. Si lanza, la propuesta queda pendiente.
    """
    if status not in (APPROVED, DISMISSED):
        raise ValueError(f"unknown decision {status!r}")
    with _locked():
        items = load()
        item = next((p for p in items if p["id"] == proposal_id and p.get("status") == PENDING), None)
        if item is None:
            return False
        if action:
            action()
        item.update(status=status, decided=_now())
        _save(items)
    return True
