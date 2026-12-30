import pytest

from cortex.proposals import store


def test_add_decide_and_remember(data):
    assert store.load() == []
    assert store.add([{"id": "a", "name": "x"}]) == 1
    assert store.add([{"id": "a", "name": "x"}]) == 0
    assert store.decide("a", store.DISMISSED) is True
    assert store.decide("a", store.APPROVED) is False      # ya decidida
    assert store.decide("nope", store.APPROVED) is False
    assert store.pending() == [] and store.get("a")["status"] == "dismissed"


@pytest.mark.parametrize("content", ["{roto", "{}", '["a"]'])
def test_a_damaged_file_is_an_error_and_is_not_overwritten(data, content):
    target = store.proposals_file()
    target.parent.mkdir(parents=True)
    target.write_text(content)
    with pytest.raises(store.StoreError):
        store.load()
    with pytest.raises(store.StoreError):
        store.add([{"id": "a"}])
    assert target.read_text() == content
