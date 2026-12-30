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
# Por el MCP, basic-memory deja «--» en un solo guion; escrito a mano conserva los dos.
RX_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})--?(?=[^-])")
RX_FENCE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")


@dataclass(frozen=True)
class Procedure:
    key: str        # estable: no cambia cuando el episodio se archiva
    episode: str    # nombre del archivo, sin .md
    day: date
    title: str
    steps: str


def _fence(line: str, opened: str) -> str:
    """El marcador del bloque de código abierto después de esta línea; "" si no hay ninguno."""
    match = RX_FENCE.match(line)
    if not match:
        return opened
    mark, rest = match.groups()
    if opened:   # solo cierra el mismo carácter, igual de largo o más, y sin nada detrás
        return "" if mark[0] == opened[0] and len(mark) >= len(opened) and not rest.strip() else opened
    return "" if mark[0] == "`" and "`" in rest else mark   # ```npm run x``` es código en línea


def split_section(text: str) -> tuple[list[str], list[str]]:
    """(líneas dentro de «## Procedimiento», el resto). Un «##» dentro de un bloque de código no corta."""
    inside: list[str] = []
    outside: list[str] = []
    active, fence = False, ""
    for line in text.splitlines():
        fence = _fence(line, fence)
        if not fence and re.match(r"^#{1,2}\s", line):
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
    fence = ""
    for line in split_section(text)[0]:
        fence = _fence(line, fence)
        if not fence and line.startswith("### "):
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
