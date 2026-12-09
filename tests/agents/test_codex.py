import json
import subprocess
import tomllib

import pytest

from cortex import paths
from cortex.agents import DRIVERS, MCP_WHITELIST
from cortex.agents.codex import FEATURES_OFF, CodexDriver

from .conftest import Recorder

BASE = ["codex", "exec", "-", "--ephemeral", "--skip-git-repo-check", "-s", "read-only",
        "-m", "gpt-6.2-astra",
        "-c", 'approval_policy="never"',
        "-c", "features.shell_tool=false",
        "-c", 'web_search="disabled"',
        "-c", "features.view_image=false",
        "-c", "features.apps=false",
        "-c", "features.browser_use=false",
        "-c", "features.computer_use=false"]


def session(refresh="r-token"):
    home = paths.codex_home()
    home.mkdir(parents=True, exist_ok=True)
    (home / "auth.json").write_text(json.dumps(
        {"tokens": {"access_token": "a", "refresh_token": refresh}}))


def test_registered_with_its_defaults():
    driver = DRIVERS["codex"]
    assert isinstance(driver, CodexDriver)
    assert (driver.name, driver.label, driver.default_model) == ("codex", "Codex", "gpt-6.2-astra")


def test_paths(data):
    assert paths.codex_home() == data / "config" / "codex"
    assert paths.agent_cwd("codex") == data / "state" / "agents" / "codex" / "cwd"


def test_features_off_tuple():
    assert FEATURES_OFF == ("features.apps=false", "features.browser_use=false",
                            "features.computer_use=false")


def test_text_mode_argv(data, recorder):
    assert CodexDriver().run("hola", mode="text", model="gpt-6.2-astra", env={},
                             run=recorder) == (0, "salida")
    assert recorder.cmd == BASE                          # el MCP queda apagado


def test_mcp_mode_argv_only_turns_the_mcp_on(data, recorder):
    CodexDriver().run("hola", mode="mcp", model="gpt-6.2-astra", env={}, run=recorder)
    assert recorder.cmd == BASE + ["-c", "mcp_servers.cortex.enabled=true"]


def test_no_shell_or_dangerous_flags_in_any_mode(data, recorder):
    for mode in ("text", "mcp"):
        CodexDriver().run("x", mode=mode, model="m", env={}, run=recorder)
        joined = " ".join(recorder.cmd)
        assert "features.shell_tool=false" in joined
        for bad in ("--dangerously", "danger-full-access", "workspace-write", "--full-auto",
                    "shell_tool=true", "--yolo"):
            assert bad not in joined


def test_unknown_mode_is_refused(data, recorder):
    with pytest.raises(ValueError):
        CodexDriver().run("x", mode="shell", model="m", env={}, run=recorder)
    assert recorder.calls == []


def test_config_toml_is_written_before_each_run(data, recorder):
    home = paths.codex_home()
    home.mkdir(parents=True)
    (home / "config.toml").write_text('model = "otro"\n[mcp_servers.ajeno]\nurl = "http://x"\n')
    CodexDriver().run("x", mode="mcp", model="m", env={}, run=recorder)
    config = tomllib.loads((home / "config.toml").read_text())
    assert config == {
        "cli_auth_credentials_store": "file",
        "check_for_update_on_startup": False,
        "history": {"persistence": "none"},
        "analytics": {"enabled": False},
        "mcp_servers": {"cortex": {
            "url": "http://127.0.0.1:8766/mcp",
            "enabled": False,
            "enabled_tools": list(MCP_WHITELIST),
            "default_tools_approval_mode": "approve",
        }},
    }


def test_env_points_codex_home_to_cortex(data, recorder, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", "/otro/lado")
    CodexDriver().run("x", mode="text", model="m", env={"CODEX_HOME": "/tampoco"}, run=recorder)
    assert recorder.kwargs["env"]["CODEX_HOME"] == str(paths.codex_home())


def test_session_wins_over_api_key(data, recorder):
    driver = CodexDriver()
    driver.run("x", mode="text", model="m", env={"CODEX_API_KEY": "k"}, run=recorder)
    assert recorder.kwargs["env"]["CODEX_API_KEY"] == "k"     # sin sesión, la key sirve
    session()
    driver.run("x", mode="text", model="m", env={"CODEX_API_KEY": "k"}, run=recorder)
    assert "CODEX_API_KEY" not in recorder.kwargs["env"]


def test_credential(data):
    driver = CodexDriver()
    assert driver.credential({}) is None
    assert driver.credential({"CODEX_API_KEY": "k"}) == "CODEX_API_KEY"
    assert driver.credential({"ANTHROPIC_API_KEY": "k"}) is None
    session()
    assert driver.credential({}) == "chatgpt-session"
    assert driver.credential({"CODEX_API_KEY": "k"}) == "chatgpt-session"


@pytest.mark.parametrize("content", [
    "no es json", "[]", '{"tokens": null}', '{"tokens": {"access_token": "a"}}',
    '{"tokens": {"refresh_token": ""}}', '{"OPENAI_API_KEY": null}',
])
def test_auth_json_without_refresh_token_is_no_session(data, content):
    home = paths.codex_home()
    home.mkdir(parents=True)
    (home / "auth.json").write_text(content)
    assert CodexDriver().credential({}) is None


def test_runs_in_an_empty_cwd_and_prompt_via_stdin(data, recorder):
    cwd = paths.agent_cwd("codex")
    cwd.mkdir(parents=True)
    (cwd / "AGENTS.md").write_text("instrucciones colgadas")
    big = "x" * 300_000
    CodexDriver().run(big, mode="text", model="m", env={}, run=recorder)
    assert recorder.kwargs["cwd"] == str(cwd) and list(cwd.iterdir()) == []
    assert big not in recorder.cmd and recorder.kwargs["input"] == big


def test_output_is_only_stdout_on_success(data):
    run = Recorder(stdout="respuesta", stderr="traza con el prompt")
    assert CodexDriver().run("x", mode="text", model="m", env={}, run=run) == (0, "respuesta")
    run = Recorder(rc=1, stdout="", stderr="error: boom")
    assert CodexDriver().run("x", mode="text", model="m", env={}, run=run) == (1, "error: boom")


def test_missing_cli_and_timeout(data):
    missing = Recorder(exc=FileNotFoundError())
    slow = Recorder(exc=subprocess.TimeoutExpired("codex", 1))
    assert CodexDriver().run("x", mode="text", model="m", env={}, run=missing) \
        == (127, "the Codex CLI is not installed")
    assert CodexDriver().run("x", mode="text", model="m", env={}, run=slow)[0] == 124


@pytest.mark.parametrize("output", [
    "ERROR: unexpected status 401 Unauthorized: token expired",
    "Your access token could not be refreshed because your refresh token has expired. "
    "Please log out and sign in again.",
    "Your refresh token was already used. Please log out and sign in again.",
    "Not logged in. Please run `codex login`.",
    "please run codex login",
])
def test_expired_recognizes_auth_failures(output):
    assert CodexDriver().expired(output)


@pytest.mark.parametrize("output", [
    "", "boom", "Codex did not finish within 3600 s",
    "La nota dice que el puerto 401 está cerrado",
    "stream error: 500 Internal Server Error",
    "No permissions to create new namespace",
])
def test_expired_is_conservative(output):
    assert not CodexDriver().expired(output)


def test_sandbox_unavailable():
    driver = CodexDriver()
    assert driver.sandbox_unavailable(
        "bwrap: No permissions to create new namespace, likely because the kernel does not allow")
    assert not driver.sandbox_unavailable("")
    assert not driver.sandbox_unavailable("refresh token has expired")


def test_check(data):
    driver = CodexDriver()
    ok, detail = driver.check({}, "gpt-6.2-astra", run=Recorder())
    assert not ok and detail == "no Codex credential configured"
    run = Recorder(stdout="ok")
    ok, detail = driver.check({"CODEX_API_KEY": "k"}, "gpt-6.2-astra", run=run)
    assert ok and detail == "Codex answered using model gpt-6.2-astra"
    assert run.kwargs["input"] == "Reply with exactly one word: ok"
    assert "mcp_servers.cortex.enabled=true" not in run.cmd    # la prueba es en modo text
    ok, detail = driver.check({"CODEX_API_KEY": "k"}, "m",
                              run=Recorder(rc=1, stderr="Not logged in. Please run `codex login`"))
    assert not ok and detail == "Codex session expired: sign in again"
    ok, detail = driver.check({"CODEX_API_KEY": "k"}, "m",
                              run=Recorder(rc=1, stderr="bwrap: No permissions to create new namespace"))
    assert not ok and detail == "Codex sandbox unavailable on this host"
    ok, detail = driver.check({"CODEX_API_KEY": "k"}, "m", run=Recorder(rc=1, stdout="", stderr="boom"))
    assert not ok and detail == "Codex failed (exit 1): boom"


def test_never_prints_credentials(data):
    session(refresh="SECRETO-REFRESH")
    run = Recorder(stdout="ok")
    ok, detail = CodexDriver().check({"CODEX_API_KEY": "SECRETO-KEY"}, "m", run=run)
    assert "SECRETO" not in detail
    assert "SECRETO" not in (paths.codex_home() / "config.toml").read_text()
