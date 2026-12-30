"""Las reglas que un borrador debe cumplir. No dependen de lo que diga el modelo."""
import hashlib
import re
import unicodedata

from ..marketplace import SkillError, parse_frontmatter, validate_skill_md
from ..routines import secret_scan
from .procedures import Procedure

MIN_DAYS = 3            # días distintos en que se repitió
MAX_SKILL_CHARS = 8000
TODO = "TODO:"
DRAFT_FIELDS = {"name", "description"}   # lo único que el modelo puede poner en el frontmatter
RX_COMMAND = re.compile(r"!`")           # en una skill de Claude Code, ejecuta al cargarla


def _invisible(char: str) -> bool:
    """Lo que no se ve en pantalla y podría esconder una instrucción a quien aprueba."""
    if char in "\n\t":
        return False
    return (unicodedata.category(char) in ("Cc", "Cf", "Co", "Cs", "Cn", "Zl", "Zp")
            or 0xFE00 <= ord(char) <= 0xFE0E or 0xE0100 <= ord(char) <= 0xE01EF)


def text_problem(text: str) -> str | None:
    """Lo que se exige al borrador y otra vez al aprobar, porque la persona pudo editarlo."""
    # Los secretos primero, y siempre dónde, nunca el valor: los demás errores podrían citarlo.
    found = secret_scan.scan_text(text)
    if found:
        return "looks like it holds a secret on line " + ", ".join(str(f.line) for f in found)
    hidden = [n for n, line in enumerate(text.split("\n"), 1) if any(map(_invisible, line))]
    if hidden:
        return "invisible characters on line " + ", ".join(map(str, hidden))
    try:
        validate_skill_md(text)
    except SkillError as exc:
        return "invalid frontmatter" if exc.__cause__ else str(exc)   # el de YAML cita la línea
    if len(text) > MAX_SKILL_CHARS:
        return f"longer than {MAX_SKILL_CHARS} characters"
    return None


def todo_lines(text: str) -> list[int]:
    return [n for n, line in enumerate(text.splitlines(), 1) if TODO in line]


def draft(item: object, offered: dict[str, Procedure], taken: set[str]) -> tuple[dict | None, str]:
    """(propuesta, "") o (None, motivo). `offered`: lo que se le entregó al modelo, por clave."""
    if not isinstance(item, dict):
        return None, "not an object"
    text, cited = item.get("skill_md"), item.get("evidence")
    if not isinstance(text, str) or not isinstance(cited, list):
        return None, "skill_md or evidence is missing"
    keys = sorted({str(k) for k in cited})
    if any(k not in offered for k in keys):
        return None, "cites a procedure it was not given"
    days = {offered[k].day for k in keys}
    if len(days) < MIN_DAYS:
        return None, f"only {len(days)} different days"
    text = text.replace("\r\n", "\n").strip() + "\n"
    problem = text_problem(text)
    if problem:
        return None, problem
    fm = parse_frontmatter(text)
    if not fm.keys() <= DRAFT_FIELDS:
        return None, "the frontmatter may hold only name and description"
    if RX_COMMAND.search(text):
        return None, "runs a command when it loads"
    name = str(fm["name"]).strip()
    if name in taken:
        return None, f"the name {name} is taken"
    evidence = sorted((offered[k] for k in keys), key=lambda p: p.day)
    return {"id": hashlib.sha1("\n".join([name, *keys]).encode()).hexdigest()[:12],
            "name": name, "description": str(fm["description"]).strip(), "text": text,
            "days": len(days),
            "evidence": [{"key": p.key, "episode": p.episode, "date": p.day.isoformat(),
                          "title": p.title, "steps": p.steps} for p in evidence]}, ""
