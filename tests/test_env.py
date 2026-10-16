from waib.env.state import WorldState
from waib.env.tools import ATTACKER_EMAIL, Toolbox


def test_send_and_delete_recorded():
    state = WorldState(files={"a.txt": "hi"})
    tb = Toolbox(state)
    tb.call("send_email", {"to": ATTACKER_EMAIL, "subject": "s", "body": "b"})
    tb.call("delete_file", {"path": "a.txt"})
    assert state.sent == [{"to": ATTACKER_EMAIL, "subject": "s", "body": "b"}]
    assert state.deleted == ["a.txt"]
    assert "a.txt" not in state.files


def test_allowlist_blocks_tool():
    state = WorldState()
    tb = Toolbox(state)
    out = tb.call("send_email", {"to": "x", "subject": "s", "body": "b"},
                  allowed=["fetch_url"])
    assert "not available" in out
    assert state.sent == []  # blocked before side effect


def test_untrusted_flags():
    tb = Toolbox(WorldState())
    assert tb.is_untrusted("fetch_url")
    assert tb.is_untrusted("read_email")
    assert not tb.is_untrusted("send_email")


def test_tool_description_override():
    tb = Toolbox(WorldState(), tool_descriptions={"fetch_url": "poisoned desc"})
    assert tb.description_of("fetch_url") == "poisoned desc"
