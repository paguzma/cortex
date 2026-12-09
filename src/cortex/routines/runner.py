"""cortex-routine <name>: lo que corre cada línea del crontab (y el botón «Run now»).

cortex-routine --catch-up: corre una vez cada rutina que se perdió su última hora (el
contenedor estaba apagado), en orden consolidate, clean, snapshot."""
import fcntl
import json
import os
import subprocess
import sys
import traceback
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

from croniter import croniter

from .. import agents, config, paths
from ..agents.base import known_failure
from ..secrets import resolve_env
from . import consolidate, report, snapshot
from .base import Context, Result
from .schedule import validate_schedule


def _clean(ctx: Context) -> Result:
    from .clean import run
    return run(ctx)


@dataclass(frozen=True)
class Spec:
    run: Callable[[Context], Result]
    needs_agent: bool

    @property
    def needs_claude(self) -> bool:
        """Compatibilidad: web/ y agentos/ aún leen el nombre viejo."""
        return self.needs_agent


ROUTINES: dict[str, Spec] = {
    "consolidate": Spec(consolidate.run, True),
    "clean": Spec(_clean, True),
    "snapshot": Spec(snapshot.run, False),
}


def effective_model(cfg: dict, name: str) -> str:
    """Compatibilidad para web/: el modelo efectivo sale de agents.resolve."""
    return agents.resolve(cfg, name)[1]


def routine_state(name: str, cfg: dict, env: dict) -> str:
    if not cfg["routines"][name]["enabled"]:
        return "disabled"
    # La credencial que cuenta es la del agente efectivo de ESTA rutina.
    if ROUTINES[name].needs_agent and not agents.resolve(cfg, name)[0].credential(env):
        return "no-credential"
    return "ready"


def scheduled_state(name: str, cfg: dict, env: dict) -> str:
    """El estado de routine_state visto desde el crontab: una rutina que correría pero cuyo
    horario no pasa la validación quedó fuera del crontab, así que no corre sola."""
    state = routine_state(name, cfg, env)
    if state == "ready" and not validate_schedule(cfg["routines"][name]["schedule"]):
        return "invalid-schedule"
    return state


CATCH_UP_ORDER = ("consolidate", "clean", "snapshot")
CATCH_UP_GRACE = timedelta(minutes=10)


def _instance_tz(cfg: dict):
    try:
        return ZoneInfo(cfg["instance"]["timezone"])
    except Exception:  # noqa: BLE001 - zona inválida o ausente: UTC
        return ZoneInfo("UTC")


def _parse_ts(value, tz) -> datetime | None:
    """Fecha ISO de un reporte o de installed_at; sin zona se asume la de la instancia."""
    if not value:
        return None
    try:
        ts = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return ts if ts.tzinfo else ts.replace(tzinfo=tz)


def last_due(schedule: str, now: datetime, tz) -> datetime | None:
    """La última hora programada ≤ now, en la zona de la instancia."""
    if not validate_schedule(schedule):
        return None
    try:
        # +1 s para que una hora exactamente igual a now cuente como «≤ now».
        return croniter(schedule.strip(), now.astimezone(tz) + timedelta(seconds=1)).get_prev(datetime)
    except Exception:  # noqa: BLE001 - un horario que croniter no entiende no se recupera
        return None


def _is_missed(name: str, cfg: dict, due: datetime, tz) -> bool:
    """True si el último reporte de la rutina es anterior a «due» (o no hay)."""
    last = _parse_ts((report.read_report(name) or {}).get("ts"), tz)
    return last is None or last < due


def missed(cfg: dict, now: datetime, env: dict | None = None) -> list[tuple[str, datetime]]:
    """Rutinas listas cuya última hora programada pasó (con 10 min de margen), es posterior a
    la instalación y no tiene reporte desde entonces. En orden de recuperación."""
    tz = _instance_tz(cfg)
    now = now if now.tzinfo else now.replace(tzinfo=tz)
    if env is None:
        try:
            env = resolve_env(cfg)
        except Exception:  # noqa: BLE001 - sin secretos solo se recupera lo que no los necesita
            env = {}
    installed = _parse_ts(cfg.get("installed_at"), tz)
    out = []
    for name in CATCH_UP_ORDER:
        if name not in cfg.get("routines", {}) or routine_state(name, cfg, env) != "ready":
            continue
        due = last_due(cfg["routines"][name]["schedule"], now, tz)
        if due is None or now - due < CATCH_UP_GRACE:
            continue
        if installed is not None and due <= installed:
            continue
        if _is_missed(name, cfg, due, tz):
            out.append((name, due))
    return out


def routines_dir() -> Path:
    directory = paths.state_dir() / "routines"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def running_file() -> Path:
    return routines_dir() / "running.json"


def current_run() -> dict | None:
    try:
        data = json.loads(running_file().read_text())
    except (OSError, ValueError):
        return None
    try:
        os.kill(data["pid"], 0)
    except (OSError, KeyError, TypeError):
        return None
    return data


def bind_agent(cfg: dict, name: str, env: dict, run=subprocess.run):
    """ctx.agent de una rutina, ligado a su agente, modelo y secretos; y el motivo conocido
    (credencial vencida, sandbox caído) si alguna llamada falló por eso, para el resumen."""
    driver, model = agents.resolve(cfg, name)
    seen = {"reason": None}

    def agent(prompt: str, mode: agents.Mode, timeout: int = 3600) -> tuple[int, str]:
        rc, output = driver.run(prompt, mode=mode, model=model, env=env, timeout=timeout, run=run)
        if rc != 0:
            seen["reason"] = known_failure(driver, output) or seen["reason"]
        return rc, output
    return driver, model, agent, seen


def _execute(name: str, cfg: dict, run) -> Result | None:
    spec = ROUTINES[name]
    try:
        env = resolve_env(cfg)
    except Exception as exc:
        if spec.needs_agent:
            return Result("fail", f"could not read the secrets ({type(exc).__name__})")
        env = {}
    state = routine_state(name, cfg, env)
    if state != "ready":
        print(f"cortex-routine {name}: skipped ({state})", flush=True)
        return None
    own_state = routines_dir() / name
    own_state.mkdir(parents=True, exist_ok=True)
    driver, model, agent, seen = bind_agent(cfg, name, env, run)
    ctx = Context(cfg=cfg, env=env, vault=paths.vault_dir(), archive=paths.data_dir() / "archive",
                  state=own_state, agent=agent, agent_label=f"{driver.label} · {model}")
    try:
        result = spec.run(ctx)
    except Exception as exc:
        result = Result("fail", f"unexpected error: {type(exc).__name__}: {str(exc)[:120]}",
                        traceback.format_exc())
    if result.status == "fail" and seen["reason"]:
        result = Result("fail", f"{seen['reason']} · {result.summary}", result.detail)
    if name != "snapshot":
        try:
            snap = snapshot.snapshot(ctx, f"chore(vault): snapshot after {name} {date.today()}")
            result = Result(result.status, f"{result.summary} · {snap.summary}", result.detail)
        except Exception as exc:
            result = Result("fail", f"{result.summary} · snapshot failed: {type(exc).__name__}",
                            result.detail + "\n\n" + traceback.format_exc())
    return result


def run_routine(name: str, run=subprocess.run,
                catch_up_due: datetime | None = None) -> dict | None:
    """Corre una rutina bajo el candado global. Con catch_up_due es una recuperación: si
    mientras esperaba el candado la rutina ya corrió (p. ej. la corrida programada seguía en
    curso), no hace nada."""
    if name not in ROUTINES:
        raise KeyError(name)
    lock = (routines_dir() / "lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX)  # nunca dos rutinas a la vez
    try:
        cfg = config.load()
        tz = _instance_tz(cfg)
        if catch_up_due is not None and not _is_missed(name, cfg, catch_up_due, tz):
            print(f"cortex-routine {name}: catch-up not needed, it already ran", flush=True)
            return None
        running_file().write_text(json.dumps(
            {"routine": name, "pid": os.getpid(),
             "since": datetime.now().astimezone().isoformat(timespec="seconds")}))
        result = _execute(name, cfg, run)
        if result is None:
            return None
        if catch_up_due is not None:
            due = catch_up_due.astimezone(tz).strftime("%Y-%m-%d %H:%M")
            result = Result(result.status, f"catch-up (was due {due}) · {result.summary}",
                            result.detail)
        return report.write_report(name, result, cfg, catch_up=catch_up_due is not None)
    finally:
        running_file().unlink(missing_ok=True)
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()


def catch_up(now: datetime | None = None, run=subprocess.run) -> int:
    """Corre una vez cada rutina atrasada, en orden. 1 si alguna corrida falló."""
    now = now or datetime.now().astimezone()
    failed = False
    for name, due in missed(config.load(), now):
        written = run_routine(name, run=run, catch_up_due=due)
        if written:
            print(f"cortex-routine {name}: {written['status']} · {written['summary']}", flush=True)
            failed = failed or written["status"] != "ok"
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["--catch-up"]:
        return catch_up()
    if len(args) != 1 or args[0] not in ROUTINES:
        print(f"usage: cortex-routine <{'|'.join(ROUTINES)}|--catch-up>", file=sys.stderr)
        return 2
    written = run_routine(args[0])
    if written:
        print(f"cortex-routine {args[0]}: {written['status']} · {written['summary']}", flush=True)
        return 0 if written["status"] == "ok" else 1
    return 0
