"""Login de Codex por código de dispositivo, con un `codex` falso (nunca se lanza el real)."""
import json
import stat

import pytest

from cortex import paths
from cortex.agents import login

# Lo que escribe `codex login --device-auth` de verdad (visto en el contenedor), con colores.
ANSI_LOG = (
    "\x1b[1mWelcome to Codex\x1b[0m [v0.172.0]\n"
    "\x1b[2mOpenAI's command-line coding agent\x1b[0m\n\n"
    "Follow these steps to sign in with ChatGPT using device code authorization:\n\n"
    "1. Open this link in your browser and sign in to your account\n"
    "   \x1b[94mhttps://auth.openai.com/codex/device\x1b[0m\n\n"
    "2. Enter this one-time code \x1b[90m(expires in 15 minutes)\x1b[0m\n"
    "   \x1b[94mSMNS-LF9N3\x1b[0m\n\n"
    "\x1b[90mDevice codes are a common phishing target. Never share this code.\x1b[0m\n"
)
SECRET = "eyJhbGciOiJSUzI1NiJ9.super-secret-refresh-token-value-0123456789"


class FakeCodex:
    """Hace de proceso: escribe el log al lanzarse; la prueba decide cuándo y cómo termina."""

    def __init__(self, monkeypatch):
        self.calls = []
        self.alive = True
        self.now = 1_000_000.0
        self.killed = []
        monkeypatch.setattr(login, "_spawn", self.spawn)
        monkeypatch.setattr(login, "_alive", lambda pid: self.alive)
        monkeypatch.setattr(login, "_kill", self.kill)
        monkeypatch.setattr(login, "_clock", lambda: self.now)

    def spawn(self, cmd, env, log, rc_file):
        self.calls.append((cmd, env))
        self.rc_file = rc_file
        self.alive = True
        log.write_text(ANSI_LOG)
        return 4242

    def kill(self, pid):
        self.killed.append(pid)
        self.alive = False

    def finish(self, rc, extra="", session=True):
        if session:
            home = paths.codex_home()
            (home / "auth.json").write_text(json.dumps(
                {"tokens": {"access_token": SECRET, "refresh_token": SECRET}}))
        if extra:
            with login.log_file().open("a") as fh:
                fh.write(extra)
        self.rc_file.write_text(f"{rc}\n")
        self.alive = False


@pytest.fixture
def fake(data, monkeypatch):
    return FakeCodex(monkeypatch)


def test_parse_strips_ansi():
    assert login.parse(ANSI_LOG) == ("https://auth.openai.com/codex/device", "SMNS-LF9N3")
    assert login.parse("") == (None, None)


def test_idle_without_anything(fake):
    assert login.status().state == "idle"


def test_pending_then_connected(fake):
    state = login.start()
    assert state.state == "pending"
    assert (state.url, state.code) == ("https://auth.openai.com/codex/device", "SMNS-LF9N3")
    assert state.started_at
    cmd, env = fake.calls[0]
    assert cmd == ["codex", "login", "--device-auth"]
    assert env["CODEX_HOME"] == str(paths.codex_home())
    home = paths.codex_home()
    assert stat.S_IMODE(home.stat().st_mode) == 0o700
    assert 'cli_auth_credentials_store = "file"' in (home / "config.toml").read_text()
    assert json.loads(login.state_file().read_text()) == {"pid": 4242, "started": fake.now}
    assert login.log_file().parent == paths.state_dir() / "agents" / "codex"

    fake.now += 60
    fake.finish(0, "Successfully logged in\n")
    state = login.status()
    assert state.state == "connected"
    # pasado el plazo sigue conectado: el login ya había terminado bien
    fake.now += login.TIMEOUT
    assert login.status().state == "connected"


def test_single_running_login(fake):
    first = login.start()
    second = login.start()
    assert len(fake.calls) == 1 and second.started_at == first.started_at


def test_new_login_after_failure(fake):
    login.start()
    fake.finish(1, "Error: device code login is not enabled\n", session=False)
    assert login.status().state == "failed"
    assert login.start().state == "pending"
    assert len(fake.calls) == 2


def test_failed_reports_last_line_without_secrets(fake):
    login.start()
    fake.finish(1, f"Error: token exchange failed for {SECRET}\n", session=False)
    state = login.status()
    assert state.state == "failed"
    assert "token exchange failed" in state.detail
    assert SECRET not in json.dumps(state.to_dict())


def test_exit_zero_without_session_fails(fake):
    login.start()
    fake.finish(0, session=False)
    assert login.status().state == "failed"


def test_process_gone_without_exit_code(fake):
    login.start()
    fake.alive = False
    state = login.status()
    assert state.state == "failed" and "stopped" in state.detail


def test_expired_after_fifteen_minutes(fake):
    login.start()
    fake.now += login.TIMEOUT + 1
    state = login.status()
    assert state.state == "expired"
    assert fake.killed == [4242]
    # y un login nuevo vuelve a arrancar
    assert login.start().state == "pending" and len(fake.calls) == 2


def test_connected_never_returns_tokens(fake):
    login.start()
    fake.finish(0)
    dumped = json.dumps(login.status().to_dict())
    assert SECRET not in dumped and "refresh_token" not in dumped


def test_cancel(fake):
    login.start()
    state = login.cancel()
    assert state.state == "idle" and fake.killed == [4242]
    assert not login.state_file().exists() and not login.log_file().exists()


def test_logout_deletes_session(fake):
    login.start()
    fake.finish(0)
    assert login.status().state == "connected"
    assert login.logout().state == "idle"
    assert not (paths.codex_home() / "auth.json").exists()


def test_state_survives_another_worker(fake, monkeypatch):
    """Otro worker (sin el Popen en memoria) ve el mismo login por el JSON y el log."""
    login.start()
    login._children.clear()
    assert login.status().state == "pending"


def test_real_spawn_records_exit_code(data, tmp_path):
    """El envoltorio `sh` anota el código de salida aunque quien pregunte sea otro proceso."""
    log, rc = tmp_path / "x.log", tmp_path / "x.rc"
    pid = login._spawn(["sh", "-c", "echo hola; exit 3"], {"PATH": "/bin:/usr/bin"}, log, rc)
    login._children[pid].wait(timeout=10)
    assert rc.read_text().strip() == "3" and "hola" in log.read_text()
    assert login._alive(pid) is False
