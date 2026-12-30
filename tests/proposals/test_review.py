import pytest

from cortex.proposals import procedures, review

from .conftest import TODAY, episode, skill

DAYS = ("2026-10-30", "2026-11-30", "2026-12-29")


@pytest.fixture
def offered(tmp_path):
    for day in DAYS:
        episode(tmp_path, day)
    return {p.key: p for p in procedures.read(tmp_path, TODAY)}


def test_accepts_a_good_draft(offered):
    proposal, reason = review.draft({"skill_md": skill(), "evidence": list(offered)}, offered, set())
    assert reason == "" and proposal["name"] == "factura-mensual" and proposal["days"] == 3
    assert [e["date"] for e in proposal["evidence"]] == list(DAYS)


@pytest.mark.parametrize("text, reason", [
    ("sin frontmatter", "frontmatter"),
    (skill(name="Mal Nombre"), "name must use"),
    (skill(body="a" * 9000), "longer than"),
    (skill(body="password: Xy7!kQ2pLm9"), "secret on line 6"),
    (skill(name="ocupado"), "is taken"),
])
def test_rejects_a_bad_text(offered, text, reason):
    proposal, why = review.draft({"skill_md": text, "evidence": list(offered)}, offered, {"ocupado"})
    assert proposal is None and reason in why and "Xy7" not in why


def test_rejects_bad_evidence(offered):
    keys = list(offered)
    assert "not given" in review.draft({"skill_md": skill(), "evidence": [*keys, "zzz"]}, offered, set())[1]
    assert "only 2" in review.draft({"skill_md": skill(), "evidence": keys[:2]}, offered, set())[1]
    assert "missing" in review.draft({"skill_md": skill()}, offered, set())[1]
    assert "object" in review.draft("x", offered, set())[1]


def test_three_times_in_one_day_is_not_enough(tmp_path):
    for i in range(3):
        episode(tmp_path, "2026-12-01", slug=f"s{i}")
    same = {p.key: p for p in procedures.read(tmp_path, TODAY)}
    assert "only 1" in review.draft({"skill_md": skill(), "evidence": list(same)}, same, set())[1]


def test_todo_lines():
    assert review.todo_lines("a\nTODO: b\nc TODO: d") == [2, 3]


@pytest.mark.parametrize("text, reason", [
    ("---\nname: x\ndescription: 2026-13-45\n---\n", "invalid frontmatter"),
    (skill(body="\ud83d"), "invisible"),
    (skill(body="1. a\U000e0041"), "invisible characters on line 6"),
    (skill(body="1. a\u200bb"), "invisible"),
    (skill(body="1. !`ls`"), "runs a command"),
    ("---\nname: x\ndescription: d\nallowed-tools: Bash\n---\n1. a\n", "only name and description"),
    ("---\nname: x\ndescription:\n---\n1. a\n", "description is missing"),
])
def test_rejects_what_a_person_could_miss(offered, text, reason):
    proposal, why = review.draft({"skill_md": text, "evidence": list(offered)}, offered, set())
    assert proposal is None and reason in why


def test_the_reason_never_quotes_the_frontmatter():
    why = review.text_problem("---\nname: x\ndescription: a: b: Xy7!kQ2pLm9\n---\n")
    assert why == "invalid frontmatter"


def test_a_person_may_add_other_fields():
    assert review.text_problem("---\nname: x\ndescription: d\nallowed-tools: Read\n---\n1. ¡Ñandú! 🙂\n") is None
