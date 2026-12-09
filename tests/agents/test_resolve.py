import pytest

from cortex.agents import DRIVERS, model_for, resolve


def cfg(agent=None, routine=None, legacy=None):
    out = {"routines": {"consolidate": {"enabled": True, "model": ""}}}
    if agent is not None:
        out["agent"] = agent
    if routine is not None:
        out["routines"]["consolidate"].update(routine)
    if legacy is not None:
        out["claude"] = legacy
    return out


def names(pair):
    driver, model = pair
    return driver.name, model


def test_empty_config_is_claude_with_its_default():
    assert names(resolve({}, None)) == ("claude", "opus")
    assert names(resolve(cfg(), "consolidate")) == ("claude", "opus")


def test_global_agent_and_models():
    c = cfg(agent={"name": "codex", "models": {"claude": "sonnet", "codex": "gpt-x"}})
    assert names(resolve(c, None)) == ("codex", "gpt-x")
    assert names(resolve(c, "consolidate")) == ("codex", "gpt-x")
    c = cfg(agent={"name": "codex"})
    assert names(resolve(c, "consolidate")) == ("codex", "gpt-6.2-astra")


def test_routine_overrides_agent_and_model():
    c = cfg(agent={"name": "claude", "models": {"claude": "sonnet", "codex": "gpt-x"}},
            routine={"agent": "codex"})
    assert names(resolve(c, "consolidate")) == ("codex", "gpt-x")   # modelo del agente efectivo
    c["routines"]["consolidate"]["model"] = "gpt-y"
    assert names(resolve(c, "consolidate")) == ("codex", "gpt-y")
    assert names(resolve(c, None)) == ("claude", "sonnet")


def test_empty_routine_values_inherit():
    c = cfg(agent={"name": "codex", "models": {"codex": "gpt-x"}},
            routine={"agent": "", "model": ""})
    assert names(resolve(c, "consolidate")) == ("codex", "gpt-x")


def test_legacy_claude_model_is_used_without_agent_section():
    c = cfg(legacy={"model": "claude-opus-5-5", "token_loaded_at": None})
    assert names(resolve(c, "consolidate")) == ("claude", "claude-opus-5-5")
    c["routines"]["consolidate"]["model"] = "sonnet"
    assert names(resolve(c, "consolidate")) == ("claude", "sonnet")
    # con sección «agent», el formato viejo ya no cuenta
    c = cfg(agent={"name": "claude"}, legacy={"model": "viejo"})
    assert names(resolve(c, "consolidate")) == ("claude", "opus")


def test_legacy_model_never_leaks_into_codex():
    c = cfg(routine={"agent": "codex"}, legacy={"model": "claude-opus-5-5"})
    assert names(resolve(c, "consolidate")) == ("codex", "gpt-6.2-astra")


@pytest.mark.parametrize("weird", [
    {"agent": {"name": "gemini"}},
    {"agent": None, "routines": None},
    {"agent": {"name": "claude", "models": None}},
])
def test_unknown_or_broken_values_fall_back_to_claude(weird):
    assert names(resolve(weird, "consolidate")) == ("claude", "opus")


def test_unknown_routine_agent_inherits_the_global():
    c = cfg(agent={"name": "codex"}, routine={"agent": "gemini"})
    assert names(resolve(c, "consolidate")) == ("codex", "gpt-6.2-astra")


def test_missing_routine_inherits():
    assert names(resolve(cfg(agent={"name": "codex"}), "otra")) == ("codex", "gpt-6.2-astra")


def test_model_for():
    c = {"agent": {"name": "claude", "models": {"codex": "gpt-x"}}}
    assert model_for(c, DRIVERS["codex"]) == "gpt-x"
    assert model_for(c, DRIVERS["claude"]) == "opus"
