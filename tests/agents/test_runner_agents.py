"""El runner con agentes: estado según el agente efectivo, ctx.agent ligado y credencial vencida."""
import json

from cortex import config, paths
from cortex.routines import report, runner
from cortex.routines.base import Result
from cortex.secrets import LocalBackend

from .conftest import Recorder


def codex_session():
    home = paths.codex_home()
    home.mkdir(parents=True, exist_ok=True)
    (home / "auth.json").write_text(json.dumps({"tokens": {"refresh_token": "r"}}))


def test_state_uses_the_effective_driver_of_each_routine(ready):
    cfg = config.load()
    claude_env = {"CLAUDE_CODE_OAUTH_TOKEN": "t"}
    assert runner.routine_state("consolidate", cfg, claude_env) == "ready"
    cfg["routines"]["consolidate"]["agent"] = "codex"
    assert runner.routine_state("consolidate", cfg, claude_env) == "no-credential"
    assert runner.routine_state("clean", cfg, claude_env) == "ready"
    assert runner.routine_state("consolidate", cfg, {"CODEX_API_KEY": "k"}) == "ready"
    codex_session()
    assert runner.routine_state("consolidate", cfg, {}) == "ready"
    assert runner.routine_state("clean", cfg, {}) == "no-credential"
    assert runner.routine_state("snapshot", cfg, {}) == "ready"     # no usa agente


def test_global_codex_agent(ready):
    cfg = config.load()
    cfg["agent"] = {"name": "codex", "models": {"codex": "gpt-x"}}
    assert runner.routine_state("clean", cfg, {"CLAUDE_CODE_OAUTH_TOKEN": "t"}) == "no-credential"
    assert runner.routine_state("clean", cfg, {"CODEX_API_KEY": "k"}) == "ready"


def test_spec_needs_agent_and_no_old_name():
    assert runner.ROUTINES["consolidate"].needs_agent is True
    assert runner.ROUTINES["snapshot"].needs_agent is False
    assert not hasattr(runner.ROUTINES["consolidate"], "needs_claude")


def test_no_needs_claude_left_in_the_code():
    from pathlib import Path
    import cortex
    root = Path(cortex.__file__).parent
    hits = [str(f.relative_to(root)) for f in root.rglob("*")
            if f.suffix in (".py", ".js", ".html") and "needs_claude" in f.read_text()]
    assert hits == []


def test_effective_model_compat(ready):
    cfg = config.load()
    cfg["routines"]["clean"]["model"] = "sonnet"
    assert runner.effective_model(cfg, "clean") == "sonnet"
    assert runner.effective_model(cfg, "consolidate") == "opus"


def test_ctx_agent_is_bound_to_driver_model_and_env(ready, monkeypatch):
    LocalBackend(paths.secrets_file()).set("CODEX_API_KEY", "k")
    cfg = config.load()
    cfg["routines"]["consolidate"]["agent"] = "codex"
    cfg["routines"]["consolidate"]["model"] = "gpt-y"
    config.save(cfg)
    seen = {}

    def fake(ctx):
        seen["label"] = ctx.agent_label
        seen["answer"] = ctx.agent("hola", "mcp", 60)
        return Result("ok", "done")
    monkeypatch.setitem(runner.ROUTINES, "consolidate", runner.Spec(fake, True))
    run = Recorder(stdout="respuesta")
    written = runner.run_routine("consolidate", run=run)
    assert written["status"] == "ok"
    assert seen == {"label": "Codex · gpt-y", "answer": (0, "respuesta")}
    cmd, kwargs = run.calls[0]
    assert cmd[:2] == ["codex", "exec"] and cmd[cmd.index("-m") + 1] == "gpt-y"
    assert cmd[-2:] == ["-c", "mcp_servers.cortex.enabled=true"]
    assert kwargs["env"]["CODEX_API_KEY"] == "k" and kwargs["timeout"] == 60
    assert kwargs["input"] == "hola"


def failing_routine(ctx):
    rc, _ = ctx.agent("hola", "text", 60)
    return Result("fail", f"the agent failed (exit {rc})")


def test_expired_codex_session_is_named_in_the_summary(ready, monkeypatch):
    codex_session()
    cfg = config.load()
    cfg["agent"] = {"name": "codex"}
    config.save(cfg)
    monkeypatch.setitem(runner.ROUTINES, "clean", runner.Spec(failing_routine, True))
    run = Recorder(rc=1, stdout="", stderr="Your refresh token has expired. Please log out and sign in again.")
    written = runner.run_routine("clean", run=run)
    assert written["status"] == "fail"
    assert written["summary"].startswith("Codex session expired: sign in again · the agent failed")


def test_invalid_claude_token_is_named_in_the_summary(ready, monkeypatch):
    LocalBackend(paths.secrets_file()).set("CLAUDE_CODE_OAUTH_TOKEN", "t")
    monkeypatch.setitem(runner.ROUTINES, "clean", runner.Spec(failing_routine, True))
    run = Recorder(rc=1, stdout="Invalid API key · Please run /login")
    written = runner.run_routine("clean", run=run)
    assert written["summary"].startswith("Claude token invalid · the agent failed (exit 1)")
    assert report.read_report("clean")["status"] == "fail"


def test_broken_codex_sandbox_is_named_in_the_summary(ready, monkeypatch):
    LocalBackend(paths.secrets_file()).set("CODEX_API_KEY", "k")
    cfg = config.load()
    cfg["agent"] = {"name": "codex"}
    config.save(cfg)
    monkeypatch.setitem(runner.ROUTINES, "clean", runner.Spec(failing_routine, True))
    run = Recorder(rc=1, stderr="bwrap: No permissions to create new namespace")
    written = runner.run_routine("clean", run=run)
    assert written["summary"].startswith("Codex sandbox unavailable on this host · ")


def test_other_failures_keep_their_summary(ready, monkeypatch):
    LocalBackend(paths.secrets_file()).set("CLAUDE_CODE_OAUTH_TOKEN", "t")
    monkeypatch.setitem(runner.ROUTINES, "clean", runner.Spec(failing_routine, True))
    written = runner.run_routine("clean", run=Recorder(rc=2, stdout="boom"))
    assert written["summary"].startswith("the agent failed (exit 2)")
