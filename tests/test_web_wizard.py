import pytest
import json

from cortex import config, paths
from cortex.agents import DRIVERS
from cortex.secrets import LocalBackend


def test_step_instance(admin):
    r = admin.post("/setup/wizard/1", data={"name": "casa", "timezone": "America/Santiago",
                                             "base_url": "http://10.0.0.5:8700/"})
    assert r.headers["location"] == "/setup/wizard/2"
    cfg = config.load()
    assert cfg["instance"] == {"name": "casa", "timezone": "America/Santiago",
                               "base_url": "http://10.0.0.5:8700"}
    mcp = json.loads((paths.plugins_dir() / "plugins" / "cortex" / ".mcp.json").read_text())
    assert mcp["mcpServers"]["cortex"]["url"] == "http://10.0.0.5:8700/mcp"


def test_step_instance_validates(admin):
    r = admin.post("/setup/wizard/1", data={"timezone": "Marte/Base", "base_url": "http://x"})
    assert r.status_code == 400 and "time zone" in r.text
    r = admin.post("/setup/wizard/1", data={"timezone": "UTC", "base_url": "ftp://x"})
    assert r.status_code == 400


def test_step_secrets_infisical_keeps_creds_local(admin):
    r = admin.post("/setup/wizard/2", data={
        "backend": "infisical", "url": "https://inf.example/", "project_id": "p",
        "environment": "", "client_id": "cid", "client_secret": "csec", "action": "save"})
    assert r.headers["location"] == "/setup/wizard/3"
    cfg = config.load()
    assert cfg["secrets_backend"] == "infisical"
    assert cfg["infisical"] == {"url": "https://inf.example", "project_id": "p",
                                "environment": "prod"}
    assert LocalBackend(paths.secrets_file()).get_all()["INFISICAL_CLIENT_SECRET"] == "csec"
    # dejar vacío el secreto no lo borra
    admin.post("/setup/wizard/2", data={"backend": "infisical", "url": "https://inf.example",
                                        "project_id": "p", "client_secret": ""})
    assert LocalBackend(paths.secrets_file()).get_all()["INFISICAL_CLIENT_SECRET"] == "csec"


def test_step_claude_saves_token_and_date(admin):
    r = admin.post("/setup/wizard/3", data={"claude_model": "", "kind": "oauth", "value": "tok"})
    assert r.headers["location"] == "/setup/wizard/4"
    cfg = config.load()
    assert cfg["agent"]["models"]["claude"] == "opus" and cfg["agent"]["claude_token_loaded_at"]
    assert "claude" not in cfg
    secrets = LocalBackend(paths.secrets_file()).get_all()
    assert secrets["CLAUDE_CODE_OAUTH_TOKEN"] == "tok"
    admin.post("/setup/wizard/3", data={"claude_model": "claude-opus-5-5", "kind": "api",
                                        "value": "key"})
    secrets = LocalBackend(paths.secrets_file()).get_all()
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in secrets and secrets["ANTHROPIC_API_KEY"] == "key"
    assert config.load()["agent"]["claude_token_loaded_at"] is None
    page = admin.get("/setup/wizard/3").text
    assert 'value="key"' not in page


def test_step_claude_test_button(admin, monkeypatch):
    seen = {}

    def fake(env, model):
        seen.update(env=env, model=model)
        return True, "Claude answered using model opus"
    monkeypatch.setattr(DRIVERS["claude"], "check", fake)
    r = admin.post("/setup/wizard/3", data={"agent": "claude", "claude_model": "opus",
                                             "kind": "oauth", "value": "tok", "action": "test"})
    assert r.status_code == 200 and "Claude answered" in r.text
    assert seen["env"]["CLAUDE_CODE_OAUTH_TOKEN"] == "tok"
    assert "CORTEX_MCP_TOKEN" not in seen["env"]


def test_step_claude_skip(admin):
    r = admin.post("/setup/wizard/3", data={"action": "skip", "value": "ignorado"})
    assert r.headers["location"] == "/setup/wizard/4"
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in LocalBackend(paths.secrets_file()).get_all()


def test_step_backup(admin):
    r = admin.post("/setup/wizard/4", data={"remote_url": "git@example.com:a/b.git", "action": "key"})
    assert r.status_code == 200 and "ssh-ed25519" in r.text
    r = admin.post("/setup/wizard/4", data={"remote_url": "", "action": "finish"})
    assert r.headers["location"] == "/setup/connect"
    assert config.load()["setup_complete"] is True
    assert admin.get("/setup").status_code == 200


# --- paso 3 «Agent»: Claude y Codex ---------------------------------------------------------

def test_step_agent_page_has_both_agents(admin):
    page = admin.get("/setup/wizard/3").text
    assert "3. Agent" in page
    assert 'name="agent" value="claude"' in page and 'name="agent" value="codex"' in page
    assert 'value="opus"' in page and 'value="gpt-6.2-astra"' in page
    assert "Sign in with ChatGPT" in page and "device code login" in page
    assert "Plus or higher, or an API key" in page
    assert "CODEX_API_KEY" in page


def test_step_agent_selects_codex_and_saves_models(admin):
    r = admin.post("/setup/wizard/3", data={"agent": "codex", "claude_model": "",
                                             "codex_model": "gpt-7", "codex_api_key": "sk-x"})
    assert r.headers["location"] == "/setup/wizard/4"
    cfg = config.load()
    assert cfg["agent"]["name"] == "codex"
    assert cfg["agent"]["models"] == {"claude": "opus", "codex": "gpt-7"}
    assert LocalBackend(paths.secrets_file()).get_all()["CODEX_API_KEY"] == "sk-x"
    page = admin.get("/setup/wizard/3").text
    assert 'value="codex" style="width:auto" checked' in page
    assert "sk-x" not in page and "an API key is saved" in page
    # un nombre desconocido no pisa el guardado; el modelo vacío vuelve al default
    admin.post("/setup/wizard/3", data={"agent": "gemini", "codex_model": ""})
    cfg = config.load()
    assert cfg["agent"]["name"] == "codex" and cfg["agent"]["models"]["codex"] == "gpt-6.2-astra"


def test_step_agent_infisical_says_where_to_create_key(admin):
    cfg = config.load()
    cfg["secrets_backend"] = "infisical"
    config.save(cfg)
    page = admin.get("/setup/wizard/3").text
    assert 'name="codex_api_key"' not in page
    assert "create <code>CODEX_API_KEY</code> in your project" in page


def test_step_agent_test_uses_selected_agent(admin, monkeypatch):
    seen = {}

    def fake(env, model):
        seen.update(model=model)
        return False, "Codex sandbox unavailable on this host"
    monkeypatch.setattr(DRIVERS["codex"], "check", fake)
    r = admin.post("/setup/wizard/3", data={"agent": "codex", "codex_model": "gpt-x",
                                             "action": "test"})
    assert r.status_code == 200 and "Codex sandbox unavailable on this host" in r.text
    assert seen["model"] == "gpt-x"


@pytest.fixture
def fake_login(monkeypatch):
    from cortex.agents import login
    calls = []
    states = {"now": login.LoginState("idle")}

    def start():
        calls.append("start")
        states["now"] = login.LoginState("pending", "https://auth.openai.com/codex/device",
                                         "SMNS-LF9N3", "2026-12-09T10:00:00-03:00")
        return states["now"]

    def cancel():
        calls.append("cancel")
        states["now"] = login.LoginState("idle")
        return states["now"]

    def logout():
        calls.append("logout")
        states["now"] = login.LoginState("idle")
        return states["now"]
    monkeypatch.setattr(login, "start", start)
    monkeypatch.setattr(login, "cancel", cancel)
    monkeypatch.setattr(login, "logout", logout)
    monkeypatch.setattr(login, "status", lambda: states["now"])
    return calls, states


def test_codex_login_flow(admin, fake_login):
    calls, states = fake_login
    r = admin.post("/setup/wizard/3", data={"action": "codex_login"})
    assert r.headers["location"] == "/setup/wizard/3" and calls == ["start"]
    page = admin.get("/setup/wizard/3").text
    assert "https://auth.openai.com/codex/device" in page and "SMNS-LF9N3" in page
    assert "/setup/agents/codex/login" in page and 'value="codex_cancel"' in page
    status = admin.get("/setup/agents/codex/login")
    assert status.json()["state"] == "pending" and status.json()["code"] == "SMNS-LF9N3"
    from cortex.agents import login
    states["now"] = login.LoginState("connected", detail="signed in with ChatGPT")
    assert admin.get("/setup/agents/codex/login").json()["state"] == "connected"
    page = admin.get("/setup/wizard/3").text
    assert "Signed in with ChatGPT" in page and 'value="codex_logout"' in page
    assert "confirm(" in page
    r = admin.post("/setup/wizard/3", data={"action": "codex_logout"})
    assert r.status_code == 200 and "Signed out" in r.text and calls[-1] == "logout"


def test_codex_login_failed_and_cancel(admin, fake_login):
    calls, states = fake_login
    from cortex.agents import login
    states["now"] = login.LoginState("expired", detail="the code expired: sign in again")
    page = admin.get("/setup/wizard/3").text
    assert "Sign-in expired" in page and "Sign in with ChatGPT" in page
    admin.post("/setup/wizard/3", data={"action": "codex_cancel"})
    assert calls == ["cancel"]


def test_codex_login_buttons_do_not_touch_settings(admin, fake_login):
    cfg = config.load()
    cfg["agent"]["name"] = "codex"
    cfg["agent"]["models"]["codex"] = "gpt-7"
    config.save(cfg)
    admin.post("/setup/wizard/3", data={"action": "codex_login"})
    cfg = config.load()
    assert cfg["agent"]["name"] == "codex" and cfg["agent"]["models"]["codex"] == "gpt-7"


def test_codex_login_status_needs_admin(client):
    r = client.get("/setup/agents/codex/login")
    assert r.status_code == 303
