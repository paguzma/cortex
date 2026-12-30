"""Las reglas que un borrador debe cumplir. No dependen de lo que diga el modelo."""
import hashlib

from ..marketplace import SkillError, parse_frontmatter, validate_skill_md
from ..routines import secret_scan
from .procedures import Procedure

MIN_DAYS = 3            # días distintos en que se repitió
MAX_SKILL_CHARS = 8000
TODO = "TODO:"


def text_problem(text: str) -> str | None:
    """Lo que se exige al borrador y otra vez al aprobar, porque la persona pudo editarlo."""
    try:
        validate_skill_md(text)
    except SkillError as exc:
        return str(exc)
    if len(text) > MAX_SKILL_CHARS:
        return f"longer than {MAX_SKILL_CHARS} characters"
    found = secret_scan.scan_text(text)
    if found:   # dónde, nunca el valor
        return "looks like it holds a secret on line " + ", ".join(str(f.line) for f in found)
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
    name = str(fm["name"]).strip()
    if name in taken:
        return None, f"the name {name} is taken"
    evidence = sorted((offered[k] for k in keys), key=lambda p: p.day)
    return {"id": hashlib.sha1("\n".join([name, *keys]).encode()).hexdigest()[:12],
            "name": name, "description": str(fm["description"]).strip(), "text": text,
            "days": len(days),
            "evidence": [{"key": p.key, "episode": p.episode, "date": p.day.isoformat(),
                          "title": p.title, "steps": p.steps} for p in evidence]}, ""
