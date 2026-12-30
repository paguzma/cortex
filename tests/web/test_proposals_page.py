from cortex import paths
from cortex.marketplace import Market
from cortex.proposals import store

TEXT = "---\nname: factura-mensual\ndescription: Prepara la factura.\n---\n\n1. Reunir las horas.\n"
URL = "/setup/proposals/abc"


def add(text=TEXT):
    store.add([{"id": "abc", "name": "factura-mensual", "description": "Prepara la factura.",
                "text": text, "days": 3, "evidence": [
                    {"key": "k", "episode": "2026-12-01--x", "date": "2026-12-01",
                     "title": "Preparar", "steps": "1. <b>Reunir</b>"}]}])


def market():
    return Market(paths.plugins_dir(), paths.plugins_public_dir())


def installed():
    return {s["name"] for s in market().list_skills()}


def test_needs_the_admin_session(client):
    add()
    for r in (client.get(URL), client.post(URL, data={"action": "approve", "text": TEXT})):
        assert r.status_code == 303 and "factura-mensual" not in installed()


def test_shows_the_text_and_the_evidence(admin):
    add()
    assert URL in admin.get("/setup/skills").text
    page = admin.get(URL).text
    assert "Reunir las horas" in page and "2026-12-01--x" in page
    assert "<b>Reunir" not in page                          # el contenido del vault va escapado


def test_approve_publishes_what_is_on_screen(admin):
    add()
    edited = TEXT.replace("Reunir las horas", "Sumar las horas").replace("\n", "\r\n")
    r = admin.post(URL, data={"action": "approve", "text": edited})
    assert r.headers["location"] == "/setup/skills"
    assert "Sumar las horas" in market().read_skill_md("factura-mensual")
    assert store.get("abc")["status"] == "approved"
    assert admin.get(URL).status_code == 303                # ya no está pendiente


def test_approve_is_blocked(admin):
    add()
    market().save_skill_md("ocupada", TEXT.replace("factura-mensual", "ocupada"), create=True)
    for text, why in ((TEXT + "TODO: falta la planilla\n", "on line 7"),
                      (TEXT + "password: Xy7!kQ2pLm9\n", "secret on line 7"),
                      (TEXT.replace("factura-mensual", "ocupada"), "already exists"),
                      (TEXT.replace("factura-mensual", "mem-close"), "already exists"),
                      ("nada", "frontmatter")):
        r = admin.post(URL, data={"action": "approve", "text": text})
        assert r.status_code == 400 and why in r.text
    assert "factura-mensual" not in installed() and len(store.pending()) == 1
    assert admin.post(URL, data={"action": "x", "text": TEXT}).status_code == 400


def test_dismiss(admin):
    add()
    admin.post(URL, data={"action": "dismiss", "text": ""})
    assert store.get("abc")["status"] == "dismissed" and "factura-mensual" not in installed()


def test_a_damaged_file_does_not_break_skills(admin):
    add()
    store.proposals_file().write_text("{roto")
    page = admin.get("/setup/skills")
    assert page.status_code == 200 and "could not be read" in page.text
    assert admin.get(URL).status_code == 303


def test_a_failed_publish_leaves_nothing_behind(admin, monkeypatch):
    from cortex import marketplace
    add()
    real = marketplace.commit_all

    def broken(*_args, **_kw):
        raise RuntimeError("git")
    monkeypatch.setattr(marketplace, "commit_all", broken)
    r = admin.post(URL, data={"action": "approve", "text": TEXT})
    assert r.status_code == 400 and "Could not publish" in r.text and "Reunir las horas" in r.text
    assert "factura-mensual" not in installed() and len(store.pending()) == 1
    monkeypatch.setattr(marketplace, "commit_all", real)
    assert admin.post(URL, data={"action": "approve", "text": TEXT}).status_code == 303
    assert "factura-mensual" in installed()


def test_a_proposal_dismissed_elsewhere_is_not_published(admin):
    from cortex.web import app
    add()
    store.decide("abc", store.DISMISSED)
    assert "already decided" in app.approve("abc", TEXT)
    assert "factura-mensual" not in installed()
