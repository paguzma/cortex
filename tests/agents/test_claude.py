import json
import subprocess

import pytest

from cortex import paths
from cortex.agents import DRIVERS, MCP_WHITELIST
from cortex.agents.claude import ClaudeDriver

from .conftest import Recorder

BASE = ["claude", "-p", "--model", "opus", "--no-session-persistence",
        "--setting-sources", "user", "--tools", ""]


def test_registered_with_its_defaults():
    driver = DRIVERS["claude"]
    assert isinstance(driver, ClaudeDriver)
    assert (driver.name, driver.label, driver.default_model) == ("claude", "Claude", "opus")


def test_text_mode_has_no_tools_at_all(data, recorder):
    assert ClaudeDriver().run("hola", mode="text", model="opus", env={}, run=recorder) == (0, "salida")
    assert recorder.cmd == BASE
    assert "--bare" not in recorder.cmd


def test_mcp_mode_has_only_the_whitelist(data, recorder):
    ClaudeDriver().run("hola", mode="mcp", model="opus", env={}, run=recorder)
    cmd = recorder.cmd
    assert cmd[:len(BASE)] == BASE                      # sin built-ins: ni shell ni archivos
    rest = cmd[len(BASE):]
    config = rest[rest.index("--mcp-config") + 1]
    assert "--strict-mcp-config" in rest
    allowed = rest[rest.index("--allowedTools") + 1:]
    assert allowed == [f"mcp__cortex__{t}" for t in MCP_WHITELIST]
    assert not any(t in " ".join(cmd) for t in ("delete_note", "Bash", "Read", "Edit", "Write"))
    assert json.loads(open(config).read()) == {
        "mcpServers": {"cortex": {"type": "http", "url": "http://127.0.0.1:8766/mcp"}}}
    assert "--bare" not in cmd


def test_whitelist_is_exact():
    assert MCP_WHITELIST == ("read_note", "read_content", "view_note", "search_notes",
                             "build_context", "list_directory", "recent_activity",
                             "write_note", "edit_note", "move_note")


def test_unknown_mode_is_refused(data, recorder):
    with pytest.raises(ValueError):
        ClaudeDriver().run("x", mode="shell", model="opus", env={}, run=recorder)
    assert recorder.calls == []


def test_runs_in_an_empty_cwd_outside_the_vault(data, recorder):
    cwd = paths.agent_cwd("claude")
    cwd.mkdir(parents=True)
    (cwd / "resto.md").write_text("de otra corrida")
    (cwd / "sub").mkdir()
    (cwd / "sub" / "x").write_text("x")
    ClaudeDriver().run("hola", mode="text", model="opus", env={}, run=recorder)
    assert recorder.kwargs["cwd"] == str(cwd)
    assert list(cwd.iterdir()) == []
    assert paths.vault_dir() not in cwd.parents


def test_prompt_goes_through_stdin_not_argv(data, recorder):
    # Por argv, un prompt de más de 128 KiB hace fallar exec con E2BIG.
    big = "x" * 300_000
    ClaudeDriver().run(big, mode="text", model="opus", env={}, run=recorder)
    assert big not in recorder.cmd
    assert recorder.kwargs["input"] == big and "stdin" not in recorder.kwargs


def test_subscription_token_wins_over_api_key(data, recorder):
    driver = ClaudeDriver()
    driver.run("x", mode="text", model="opus", run=recorder,
               env={"CLAUDE_CODE_OAUTH_TOKEN": "t", "ANTHROPIC_API_KEY": "k"})
    env = recorder.kwargs["env"]
    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "t" and "ANTHROPIC_API_KEY" not in env
    assert driver.child_env({"ANTHROPIC_API_KEY": "k"})["ANTHROPIC_API_KEY"] == "k"


def test_credential():
    driver = ClaudeDriver()
    assert driver.credential({}) is None
    assert driver.credential({"ANTHROPIC_API_KEY": "k"}) == "ANTHROPIC_API_KEY"
    assert driver.credential({"CLAUDE_CODE_OAUTH_TOKEN": "t", "ANTHROPIC_API_KEY": "k"}) \
        == "CLAUDE_CODE_OAUTH_TOKEN"
    assert driver.credential({"CLAUDE_CODE_OAUTH_TOKEN": ""}) is None


def test_output_joins_stdout_and_stderr(data):
    run = Recorder(rc=1, stdout="a", stderr="b")
    assert ClaudeDriver().run("x", mode="text", model="m", env={}, run=run) == (1, "ab")


def test_missing_cli_and_timeout(data):
    missing = Recorder(exc=FileNotFoundError())
    slow = Recorder(exc=subprocess.TimeoutExpired("claude", 1))
    assert ClaudeDriver().run("x", mode="text", model="m", env={}, run=missing)[0] == 127
    assert ClaudeDriver().run("x", mode="text", model="m", env={}, run=slow)[0] == 124


@pytest.mark.parametrize("output", [
    "Invalid API key · Please run /login",
    "OAuth token has expired. Please obtain a new token",
    '{"type":"error","error":{"type":"authentication_error","message":"x"}}',
    "API Error: 401 Unauthorized",
])
def test_expired_recognizes_auth_failures(output):
    assert ClaudeDriver().expired(output)


@pytest.mark.parametrize("output", [
    "", "boom", "Claude did not finish within 3600 s",
    "La nota dice que el puerto 401 está cerrado",
    "API Error: 529 Overloaded",
])
def test_expired_is_conservative(output):
    assert not ClaudeDriver().expired(output)


def test_expired_only_reads_the_tail():
    assert not ClaudeDriver().expired("Invalid API key\n" + "x" * 10_000)


def test_check(data):
    driver = ClaudeDriver()
    ok, detail = driver.check({}, "opus", run=Recorder())
    assert not ok and detail == "no Claude credential configured"
    ok, detail = driver.check({"ANTHROPIC_API_KEY": "k"}, "opus", run=Recorder())
    assert ok and detail == "Claude answered using model opus"
    ok, detail = driver.check({"ANTHROPIC_API_KEY": "k"}, "opus",
                              run=Recorder(rc=1, stdout="Invalid API key · Please run /login"))
    assert not ok and detail == "Claude token invalid"
    ok, detail = driver.check({"ANTHROPIC_API_KEY": "k"}, "opus", run=Recorder(rc=2, stdout="", stderr="boom"))
    assert not ok and detail == "Claude failed (exit 2): boom"
    ok, detail = driver.check({"ANTHROPIC_API_KEY": "k"}, "opus",
                              run=Recorder(exc=FileNotFoundError()))
    assert not ok and detail == "the Claude CLI is not installed"
