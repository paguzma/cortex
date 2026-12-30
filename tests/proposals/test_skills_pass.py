import json

import pytest

from cortex import paths
from cortex.marketplace import Market
from cortex.proposals import procedures, skills_pass, store

from .conftest import TODAY, episode, skill


def month(ctx, title="Preparar la factura", slug="facturas"):
    for day in ("2026-10-30", "2026-11-30", "2026-12-29"):
        episode(ctx.vault, day, title=title, slug=slug)


def keys(ctx, title="Preparar la factura"):
    """Las que el paso le entregará al modelo: sin las que ya respaldan una propuesta."""
    used = {e["key"] for p in store.load() for e in p.get("evidence", [])}
    return [p.key for p in procedures.read(ctx.vault, TODAY, skip=used) if p.title == title]


def agent(ctx, *answers):
    calls, queue = [], list(answers)

    def fake(prompt, mode, timeout):
        calls.append((prompt, mode))
        return queue.pop(0)
    ctx.agent = fake
    return calls


def test_quiet_without_enough_repetitions(ctx):
    calls = agent(ctx)
    assert skills_pass.run(ctx, TODAY) == ("", "")
    episode(ctx.vault, "2026-12-01")
    episode(ctx.vault, "2026-12-02")
    assert skills_pass.run(ctx, TODAY) == ("", "") and calls == []


def test_proposes_and_does_not_install(ctx):
    month(ctx)
    calls = agent(ctx, (0, "Aquí va:\n" + json.dumps([{"skill_md": skill(), "evidence": keys(ctx)}])))
    summary, detail = skills_pass.run(ctx, TODAY)
    assert summary == "skills: 1 proposed" and "factura-mensual (3 days)" in detail
    [(prompt, mode)] = calls
    assert mode == "text" and "mem-close" in prompt and "Reunir las horas" in prompt
    assert [p["name"] for p in store.pending()] == ["factura-mensual"]
    names = [s["name"] for s in Market(paths.plugins_dir(), paths.plugins_public_dir()).list_skills()]
    assert "factura-mensual" not in names
    assert skills_pass.run(ctx, TODAY) == ("", "")     # su evidencia ya está usada


def test_nothing_new_does_not_call_the_model_again(ctx):
    month(ctx)
    calls = agent(ctx, (0, "[]"), (0, "[]"))
    assert skills_pass.run(ctx, TODAY)[0] == "skills: 0 proposed"
    assert skills_pass.run(ctx, TODAY) == ("", "") and len(calls) == 1
    episode(ctx.vault, "2026-12-30")
    skills_pass.run(ctx, TODAY)
    assert len(calls) == 2


@pytest.mark.parametrize("answer", [(1, "boom"), (0, "no puedo")])
def test_a_failed_model_is_retried_the_next_night(ctx, answer):
    month(ctx)
    calls = agent(ctx, answer, (0, "[]"))
    assert "the model failed" in skills_pass.run(ctx, TODAY)[0]
    skills_pass.run(ctx, TODAY)
    assert len(calls) == 2


def test_a_dismissed_one_does_not_come_back(ctx):
    month(ctx)
    agent(ctx, (0, json.dumps([{"skill_md": skill(), "evidence": keys(ctx)}])))
    skills_pass.run(ctx, TODAY)
    store.decide(store.pending()[0]["id"], store.DISMISSED)
    month(ctx, slug="otra")
    calls = agent(ctx, (0, json.dumps([{"skill_md": skill(), "evidence": keys(ctx)}])))
    summary, detail = skills_pass.run(ctx, TODAY)
    assert summary == "skills: 0 proposed" and "is taken" in detail
    assert '"factura-mensual"' in calls[0][0]


def test_two_per_night_and_five_waiting(ctx):
    for i in range(3):
        month(ctx, title=f"P{i}", slug=f"p{i}")
    drafts = [{"skill_md": skill(f"s{i}"), "evidence": keys(ctx, f"P{i}")} for i in range(3)]
    calls = agent(ctx, (0, json.dumps(drafts)), (0, "[]"))
    assert skills_pass.run(ctx, TODAY)[0] == "skills: 2 proposed"
    skills_pass.run(ctx, TODAY)                         # la que quedó afuera se vuelve a mirar
    assert len(calls) == 2
    store.add([{"id": str(i)} for i in range(3)])
    month(ctx, title="Nuevo", slug="nuevo")
    assert skills_pass.run(ctx, TODAY) == ("", "") and len(calls) == 2


def test_parse():
    assert skills_pass.parse('nota [1] y\n[{"a": [1]}] fin]') == [{"a": [1]}]
    assert skills_pass.parse("[]") == [] and skills_pass.parse("nada") is None


def test_a_model_that_obeys_the_limit_is_asked_again(ctx):
    for i in range(3):
        month(ctx, title=f"P{i}", slug=f"p{i}")
    calls = agent(ctx, (0, json.dumps([{"skill_md": skill(f"s{i}"), "evidence": keys(ctx, f"P{i}")}
                                       for i in range(2)])), (0, "[]"))
    assert skills_pass.run(ctx, TODAY)[0] == "skills: 2 proposed"
    skills_pass.run(ctx, TODAY)
    assert len(calls) == 2


def test_parse_does_not_mistake_a_broken_answer_for_an_empty_one():
    assert skills_pass.parse('[{"skill_md": "a\n- [ ] paso"}]') is None
    assert skills_pass.parse('Son [] o no: [{"a": 1}]') == [{"a": 1}]
    assert skills_pass.parse("```json\n[]\n```") == []


def test_a_failed_answer_with_a_secret_is_not_kept(ctx):
    month(ctx)
    agent(ctx, (0, "no puedo, password: Xy7!kQ2pLm9"))
    summary, detail = skills_pass.run(ctx, TODAY)
    assert "failed" in summary and "Xy7" not in detail


def test_the_prompt_asks_for_every_repetition(ctx):
    assert "TODAS las repeticiones" in skills_pass.prompt([], [], [], 2)
