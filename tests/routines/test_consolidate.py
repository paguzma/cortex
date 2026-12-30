from cortex.routines import consolidate
from cortex.seed import seed_vault


def fake_agent(rc=0, output="Fusioné 0 notas.", effect=None):
    calls = []

    def agent(prompt, mode, timeout):
        calls.append((prompt, mode, timeout))
        if effect:
            effect()
        return rc, output
    return agent, calls


def seeded(ctx):
    import shutil
    shutil.rmtree(ctx.vault)
    seed_vault(ctx.vault, "2026-10-08")
    return ctx


def test_prompt_carries_validator_output(ctx):
    seeded(ctx)
    text = consolidate.prompt(ctx)
    assert "STRUCTURE OK" in text and "{{STRUCTURE}}" not in text


def test_agent_failure_is_fail(ctx):
    seeded(ctx)
    ctx.agent, _ = fake_agent(rc=1, output="boom")
    result = consolidate.run(ctx)
    assert result.status == "fail" and "exit 1" in result.summary


def test_empty_output_is_fail(ctx):
    seeded(ctx)
    ctx.agent, _ = fake_agent(output="  ")
    assert consolidate.run(ctx).status == "fail"


def test_healthy_vault_is_ok_and_uses_only_the_mcp(ctx):
    seeded(ctx)
    ctx.agent, calls = fake_agent()
    result = consolidate.run(ctx)
    assert result.status == "ok" and result.summary.startswith("vault healthy · 0 notes")
    [(_, mode, timeout)] = calls
    assert mode == "mcp" and timeout == consolidate.TIMEOUT


def test_prompt_says_the_vault_is_only_reachable_through_the_mcp(ctx):
    seeded(ctx)
    text = consolidate.prompt(ctx)
    assert "solo por las tools del MCP `cortex`" in text
    assert "no\ntienes shell ni herramientas de archivos" in text
    for tool in ("read_note", "search_notes", "list_directory", "build_context",
                 "write_note", "edit_note", "move_note"):
        assert f"`{tool}`" in text
    assert "Válvula de seguridad" in text and "## Validador" in text


def test_agent_that_breaks_the_vault_is_fail(ctx):
    seeded(ctx)
    def damage():
        (ctx.vault / "INDEX.md").unlink()
    ctx.agent, _ = fake_agent(output="Todo perfecto.", effect=damage)
    result = consolidate.run(ctx)
    assert result.status == "fail" and result.summary.startswith("REVIEW: STRUCTURE")
    assert "INDEX.md" in result.detail


def test_prompt_caps_the_violation_list(ctx):
    seeded(ctx)
    for i in range(consolidate.MAX_VIOLATIONS + 50):
        (ctx.vault / "feedback" / f"suelta-{i}.md").write_text("sin frontmatter\n")
    text = consolidate.prompt(ctx)
    assert text.count("suelta-") <= consolidate.MAX_VIOLATIONS
    assert "more violations not shown" in text
    assert len(text.encode()) < 128 * 1024


def test_skills_pass_failure_does_not_change_the_result(ctx, monkeypatch):
    seeded(ctx)
    ctx.agent, _ = fake_agent()

    def broken(_ctx):
        raise RuntimeError("x")
    monkeypatch.setattr(consolidate.skills_pass, "run", broken)
    result = consolidate.run(ctx)
    assert result.status == "ok" and "skills failed: RuntimeError" in result.summary


def test_skills_pass_is_silent_when_there_is_nothing(ctx):
    seeded(ctx)
    ctx.agent, _ = fake_agent()
    result = consolidate.run(ctx)
    assert "skills" not in result.summary and "--- skills ---\nnothing new" in result.detail
