from cortex.proposals import procedures

from .conftest import STEPS, TODAY, episode


def test_reads_live_and_archived_episodes_newest_first(tmp_path):
    episode(tmp_path, "2026-10-30", folder="_archive")
    episode(tmp_path, "2026-12-29")
    found = procedures.read(tmp_path, TODAY)
    assert [p.day.isoformat() for p in found] == ["2026-12-29", "2026-10-30"]
    assert found[0].title == "Preparar la factura" and found[0].steps == STEPS


def test_the_key_survives_archiving(tmp_path):
    path = episode(tmp_path, "2026-11-01")
    [before] = procedures.read(tmp_path, TODAY)
    path.unlink()
    episode(tmp_path, "2026-11-01", folder="_archive")
    [after] = procedures.read(tmp_path, TODAY)
    assert before.key == after.key
    assert procedures.read(tmp_path, TODAY, skip={after.key}) == []


def test_several_procedures_in_one_episode(tmp_path):
    episode(tmp_path, "2026-12-01", steps="1. Uno.\n\n### Otro\n1. Dos.")
    assert {p.title: p.steps for p in procedures.read(tmp_path, TODAY)} == {
        "Preparar la factura": "1. Uno.", "Otro": "1. Dos."}


def test_ignores_episodes_without_the_section_undated_old_or_empty(tmp_path):
    folder = tmp_path / "episodes" / "2026"
    folder.mkdir(parents=True)
    (folder / "2026-12-01--nada.md").write_text("## Qué pasó\n1. No es un procedimiento.\n")
    (folder / "sin-fecha.md").write_text("## Procedimiento\n### X\n1. a\n")
    (folder / "2026-13-45--mala.md").write_text("## Procedimiento\n### X\n1. a\n")
    (folder / "2026-12-02--vacio.md").write_text("## Procedimiento\n### X\n\n## Relaciones\n")
    episode(tmp_path, "2026-06-01")
    assert procedures.read(tmp_path, TODAY) == []


def test_skips_a_procedure_with_a_secret(tmp_path):
    episode(tmp_path, "2026-12-01", steps="1. Entrar con password: Xy7!kQ2pLm9\n2. Seguir.")
    assert procedures.read(tmp_path, TODAY) == []


def test_limits(tmp_path):
    episode(tmp_path, "2026-12-01", steps="1. " + "a" * 5000)
    [p] = procedures.read(tmp_path, TODAY)
    assert p.steps.endswith("[cut]") and len(p.steps) < procedures.MAX_CHARS + 10
    for i in range(procedures.MAX_PROCEDURES + 5):
        episode(tmp_path, "2026-12-02", slug=f"s{i}")
    assert len(procedures.read(tmp_path, TODAY)) == procedures.MAX_PROCEDURES


def test_a_heading_inside_a_code_block_does_not_end_the_section():
    text = "## Procedimiento\n### X\n```\n## comentario\n```\n2. sigue\n## Relaciones\nfuera"
    inside, outside = procedures.split_section(text)
    assert "2. sigue" in inside and outside == ["## Relaciones", "fuera"]


def test_inline_backticks_and_nested_fences_do_not_swallow_the_section():
    for noise in ("```npm run x```", "~~~\n```\n~~~", "````\n```\n````"):
        text = f"## Qué pasó\n{noise}\n## Procedimiento\n### X\n1. a\n{noise}\n## Relaciones\nfuera"
        inside, outside = procedures.split_section(text)
        assert "1. a" in inside and "fuera" in outside and "fuera" not in inside, noise


def test_reads_episodes_named_by_the_mcp_with_a_single_dash(tmp_path):
    folder = tmp_path / "episodes" / "2026"
    folder.mkdir(parents=True)
    (folder / "2026-12-01-factura.md").write_text(f"## Procedimiento\n### Factura\n{STEPS}\n")
    (folder / "2026-12-02---rara.md").write_text(f"## Procedimiento\n### Rara\n{STEPS}\n")
    assert [(p.title, p.day.isoformat()) for p in procedures.read(tmp_path, TODAY)] == [("Factura", "2026-12-01")]
