"""Piezas de las pruebas de agentes. Nunca se llama a un CLI real: `run` es un falso."""
import subprocess

import pytest


class Recorder:
    """Un subprocess.run falso que guarda cada llamada y responde lo que se le pida."""

    def __init__(self, rc=0, stdout="salida", stderr="", exc=None):
        self.rc, self.stdout, self.stderr, self.exc = rc, stdout, stderr, exc
        self.calls: list[tuple[list[str], dict]] = []

    def __call__(self, cmd, **kwargs):
        self.calls.append((cmd, kwargs))
        if self.exc:
            raise self.exc
        return subprocess.CompletedProcess(cmd, self.rc, self.stdout, self.stderr)

    @property
    def cmd(self) -> list[str]:
        return self.calls[-1][0]

    @property
    def kwargs(self) -> dict:
        return self.calls[-1][1]


@pytest.fixture
def recorder():
    return Recorder()
