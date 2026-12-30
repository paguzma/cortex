from datetime import date

import pytest

from cortex import config, paths
from cortex.routines.base import Context

TODAY = date(2026, 12, 30)
STEPS = "1. Reunir las horas.\n2. Generar el PDF.\n3. Revisar el total."


def episode(vault, day, title="Preparar la factura", steps=STEPS, folder="episodes", slug="facturas"):
    path = vault / folder / day[:4] / f"{day}--{slug}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\ntitle: x\ntype: episode\nstatus: active\ncreated: {day}\nupdated: {day}\n---\n\n"
                    f"## Qué pasó\nAlgo.\n\n## Procedimiento\n### {title}\n{steps}\n\n"
                    f"## Relaciones\n- sobre [[SCHEMA]]\n")
    return path


def skill(name="factura-mensual", body="1. Reunir las horas."):
    return f"---\nname: {name}\ndescription: Prepara la factura del mes.\n---\n\n{body}\n"


@pytest.fixture
def ctx(ready):
    state = paths.state_dir() / "routines" / "consolidate"
    state.mkdir(parents=True, exist_ok=True)
    return Context(cfg=config.load(), env={}, vault=paths.vault_dir(),
                   archive=paths.data_dir() / "archive", state=state)
