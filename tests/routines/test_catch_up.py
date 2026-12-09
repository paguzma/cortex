"""Recuperación de rutinas perdidas (contenedor apagado a la hora programada)."""
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from cortex import config, paths
from cortex.routines import report, runner
from cortex.routines.base import Result
from cortex.secrets import LocalBackend

UTC = ZoneInfo("UTC")
SCL = ZoneInfo("America/Santiago")


def at(*args, tz=UTC):
    return datetime(*args, tzinfo=tz)


def setup_cfg(tz="UTC", installed="2026-12-01T00:00:00+00:00", credential=True, **routines):
    cfg = config.load()
    cfg["instance"]["timezone"] = tz
    cfg["installed_at"] = installed
    for name, changes in routines.items():
        cfg["routines"][name].update(changes)
    config.save(cfg)
    if credential:
        LocalBackend(paths.secrets_file()).set("CLAUDE_CODE_OAUTH_TOKEN", "t")
    return config.load()


def reported(name, ts: datetime, status="ok"):
    report.write_report(name, Result(status, "done"), config.load(), now=ts)


def report_all(ts):
    for name in runner.CATCH_UP_ORDER:
        reported(name, ts)


def test_nothing_missed_when_every_routine_ran(ready):
    cfg = setup_cfg()
    now = at(2026, 12, 9, 10, 0)
    reported("consolidate", at(2026, 12, 9, 4, 31))
    reported("clean", at(2026, 12, 9, 5, 2))
    reported("snapshot", at(2026, 12, 9, 10, 0, 5))
    assert runner.missed(cfg, now) == []


def test_a_failed_run_is_not_missed(ready):
    cfg = setup_cfg()
    report_all(at(2026, 12, 9, 9, 59))
    reported("clean", at(2026, 12, 9, 5, 1), status="fail")
    assert runner.missed(cfg, at(2026, 12, 9, 9, 30)) == []


def test_missed_one(ready):
    cfg = setup_cfg()
    report_all(at(2026, 12, 9, 9, 0, 3))
    reported("consolidate", at(2026, 12, 8, 4, 31))                 # anoche no corrió
    assert runner.missed(cfg, at(2026, 12, 9, 9, 20)) == [("consolidate", at(2026, 12, 9, 4, 30))]


def test_missing_report_is_missed_in_order(ready):
    cfg = setup_cfg()
    out = runner.missed(cfg, at(2026, 12, 9, 9, 20))
    assert out == [("consolidate", at(2026, 12, 9, 4, 30)), ("clean", at(2026, 12, 9, 5, 0)),
                   ("snapshot", at(2026, 12, 9, 9, 0))]


def test_slot_before_installed_at_is_not_missed(ready):
    cfg = setup_cfg(installed="2026-12-09T06:00:00+00:00")
    assert [n for n, _ in runner.missed(cfg, at(2026, 12, 9, 9, 20))] == ["snapshot"]
    cfg = setup_cfg(installed="2026-12-09T09:10:00+00:00")
    assert runner.missed(cfg, at(2026, 12, 9, 9, 20)) == []


def test_ten_minute_grace(ready):
    cfg = setup_cfg(consolidate={"enabled": False}, clean={"enabled": False})
    assert runner.missed(cfg, at(2026, 12, 9, 9, 9, 59)) == []
    assert runner.missed(cfg, at(2026, 12, 9, 9, 10)) == [("snapshot", at(2026, 12, 9, 9, 0))]


def test_disabled_and_no_credential_are_skipped(ready):
    cfg = setup_cfg(credential=False, snapshot={"enabled": False})
    assert runner.missed(cfg, at(2026, 12, 9, 9, 20)) == []        # consolidate/clean sin credencial
    cfg["routines"]["snapshot"]["enabled"] = True
    assert [n for n, _ in runner.missed(cfg, at(2026, 12, 9, 9, 20))] == ["snapshot"]


def test_invalid_schedule_is_skipped(ready):
    cfg = setup_cfg(snapshot={"schedule": "*/60 * * * *"})
    assert "snapshot" not in [n for n, _ in runner.missed(cfg, at(2026, 12, 9, 9, 20))]


def test_several_missed_nights_are_one_slot(ready):
    cfg = setup_cfg(installed="2026-11-01T00:00:00+00:00")
    report_all(at(2026, 12, 9, 9, 0, 3))
    reported("consolidate", at(2026, 12, 2, 4, 31))                 # una semana apagado
    assert runner.missed(cfg, at(2026, 12, 9, 9, 20)) == [("consolidate", at(2026, 12, 9, 4, 30))]


def test_timezone_of_the_instance(ready):
    # 04:30 en Santiago (UTC-3 en diciembre) es 07:30 UTC.
    cfg = setup_cfg(tz="America/Santiago", clean={"enabled": False}, snapshot={"enabled": False})
    reported("consolidate", at(2026, 12, 8, 7, 31))                 # corrió ayer
    assert runner.missed(cfg, at(2026, 12, 9, 7, 35)) == []           # 04:35 SCL: dentro del margen
    assert runner.missed(cfg, at(2026, 12, 9, 7, 25)) == []           # 04:25 SCL: aún no toca
    out = runner.missed(cfg, at(2026, 12, 9, 7, 45))
    assert out == [("consolidate", at(2026, 12, 9, 4, 30, tz=SCL))]
    # en UTC el mismo instante ya pasó las 04:30 locales hace horas: el de UTC es otro slot
    cfg = setup_cfg(tz="UTC", clean={"enabled": False}, snapshot={"enabled": False})
    assert runner.missed(cfg, at(2026, 12, 9, 7, 45)) == [("consolidate", at(2026, 12, 9, 4, 30))]


def test_naive_now_uses_the_instance_timezone(ready):
    cfg = setup_cfg(tz="America/Santiago", clean={"enabled": False}, snapshot={"enabled": False})
    reported("consolidate", at(2026, 12, 8, 7, 31))
    assert runner.missed(cfg, datetime(2026, 12, 9, 4, 45)) == [
        ("consolidate", at(2026, 12, 9, 4, 30, tz=SCL))]


@pytest.fixture
def fakes(monkeypatch):
    calls = []

    def fake(name):
        def run(ctx):
            calls.append(name)
            return Result("ok", f"{name} done")
        return run
    for name, spec in list(runner.ROUTINES.items()):
        monkeypatch.setitem(runner.ROUTINES, name, runner.Spec(fake(name), spec.needs_agent))
    monkeypatch.setattr(runner.snapshot, "snapshot",
                        lambda ctx, msg: Result("ok", "git: 0 changes"))
    return calls


def test_catch_up_runs_each_missed_routine_once_in_order(ready, fakes, capsys):
    setup_cfg(installed="2026-11-01T00:00:00+00:00")
    now = at(2026, 12, 9, 9, 20)
    assert runner.catch_up(now) == 0
    assert fakes == ["consolidate", "clean", "snapshot"]
    rep = report.read_report("consolidate")
    assert rep["catch_up"] is True
    assert rep["summary"].startswith("catch-up (was due 2026-12-09 04:30) · consolidate done")
    # una segunda pasada no repite nada
    assert runner.catch_up(now + timedelta(minutes=15)) == 0
    assert fakes == ["consolidate", "clean", "snapshot"]


def test_catch_up_summary_uses_the_instance_timezone(ready, fakes):
    setup_cfg(tz="America/Santiago", clean={"enabled": False}, snapshot={"enabled": False})
    assert runner.catch_up(at(2026, 12, 9, 7, 45)) == 0
    assert report.read_report("consolidate")["summary"].startswith(
        "catch-up (was due 2026-12-09 04:30) · ")


def test_catch_up_skips_a_routine_that_ran_while_waiting(ready, fakes):
    setup_cfg()
    due = at(2026, 12, 9, 4, 30)
    reported("consolidate", at(2026, 12, 9, 5, 10))                 # la corrida programada terminó
    assert runner.run_routine("consolidate", catch_up_due=due) is None
    assert fakes == []


def test_catch_up_exit_code_on_failure(ready, fakes, monkeypatch):
    setup_cfg(consolidate={"enabled": False}, clean={"enabled": False})
    monkeypatch.setitem(runner.ROUTINES, "snapshot",
                        runner.Spec(lambda ctx: Result("fail", "boom"), False))
    assert runner.catch_up(at(2026, 12, 9, 9, 20)) == 1
    assert report.read_report("snapshot")["catch_up"] is True


def test_main_catch_up_flag(ready, fakes, monkeypatch):
    setup_cfg(installed=(datetime.now(UTC) + timedelta(days=1)).isoformat())
    assert runner.main(["--catch-up"]) == 0                           # instalada "mañana": nada
    assert fakes == []
    assert runner.main(["--catch-up", "x"]) == 2
