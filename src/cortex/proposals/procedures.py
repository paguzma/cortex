"""Los procedimientos que `mem-close` anota en los episodios. Solo lee; no decide nada."""
import hashlib
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ..routines import secret_scan

FOLDERS = ("episodes", "_archive")   # a los 30 días el consolidador archiva los episodios
WINDOW_DAYS = 180
MAX_PROCEDURES = 60
MAX_CHARS = 2000
SECTION = "## procedimiento"
RX_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})--")
RX_FENCE = re.compile(r"^\s*(```|~~~)")


@dataclass(frozen=True)
class Procedure:
    key: str        # estable: no cambia cuando el episodio se archiva
    episode: str    # nombre del archivo, sin .md
    day: date
    title: str
    steps: str


def split_section(text: str) -> tuple[list[str], list[str]]:
    """(líneas dentro de «## Procedimiento», el resto). Un «##» dentro de un bloque de código no corta."""
    inside: list[str] = []
    outside: list[str] = []
    active = fenced = False
    for line in text.splitlines():
        if RX_FENCE.match(line):
            fenced = not fenced
        elif not fenced and re.match(r"^#{1,2}\s", line):
            active = line.strip().lower() == SECTION
            if active:
                continue
        (inside if active else outside).append(line)
    return inside, outside


def _parse(stem: str, text: str) -> list[Procedure]:
    match = RX_DATE.match(stem)
    if not match:
        return []
    try:
        day = date.fromisoformat(match.group(1))
    except ValueError:
        return []
    blocks: list[tuple[str, list[str]]] = []
    fenced = False
    for line in split_section(text)[0]:
        if RX_FENCE.match(line):
            fenced = not fenced
        if not fenced and line.startswith("### "):
            blocks.append((line[4:].strip(), []))
        elif blocks:
            blocks[-1][1].append(line)
    out = []
    for title, lines in blocks:
        steps = "\n".join(lines).strip()
        if not title or not steps or secret_scan.scan_text(f"{title}\n{steps}"):
            continue
        if len(steps) > MAX_CHARS:
            steps = steps[:MAX_CHARS] + "\n[cut]"
        key = hashlib.sha1(f"{stem}\n{title}".encode()).hexdigest()[:10]
        out.append(Procedure(key, stem, day, title, steps))
    return out


def read(vault: Path, today: date, skip: set[str] = frozenset()) -> list[Procedure]:
    """Los más recientes primero, sin los que ya respaldan una propuesta (`skip`)."""
    found: dict[str, Procedure] = {}
    for folder in FOLDERS:
        directory = vault / folder
        if not directory.exists():
            continue
        for path in sorted(directory.rglob("*.md")):
            for p in _parse(path.stem, path.read_text(encoding="utf-8", errors="ignore")):
                if p.key not in skip and (today - p.day).days <= WINDOW_DAYS:
                    found.setdefault(p.key, p)
    return sorted(found.values(), key=lambda p: (p.day, p.key), reverse=True)[:MAX_PROCEDURES]
