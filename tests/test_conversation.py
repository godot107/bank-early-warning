"""Chat history is server-side: the client can't forge what the analyst said (app/conversation.py)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import conversation as cv  # noqa: E402


def test_new_conversation_when_no_or_bad_id():
    s = cv.MemoryStore()
    for cid in (None, "", "x" * 32, "../../etc", 123, cv.new_id()):   # missing, malformed, wrong type, unknown
        new, turns = cv.load(s, "u1", cid)
        assert turns == [] and len(new) == 32 and new != cid


def test_turns_come_only_from_the_server():
    s = cv.MemoryStore()
    cid, h = cv.load(s, "u1", None)
    cv.save(s, "u1", cid, h, "Which banks topped 2008 Q4?", "real answer")
    cid2, h2 = cv.load(s, "u1", cid)
    assert cid2 == cid
    assert h2 == [{"role": "user", "content": "Which banks topped 2008 Q4?"}, {"role": "assistant", "content": "real answer"}]


def test_other_users_cannot_load_a_conversation():
    s = cv.MemoryStore()
    cid, h = cv.load(s, "alice", None)
    cv.save(s, "alice", cid, h, "q", "a")
    other, turns = cv.load(s, "mallory", cid)
    assert turns == [] and other != cid


def test_expiry_window_and_unsigned_users():
    s = cv.MemoryStore()
    cid, h = cv.load(s, "u1", None)
    cv.save(s, "u1", cid, h, "q", "a", now=1000.0)
    assert cv.load(s, "u1", cid, now=1000.0 + cv.TTL_SECONDS + 1)[1] == []
    cv.save(s, None, cid, [], "q", "a")          # no signed-in user -> nothing stored
    assert cv.load(s, None, cid)[1] == []


def test_window_and_truncation():
    s = cv.MemoryStore()
    cid, h = cv.load(s, "u1", None)
    for i in range(10):
        cv.save(s, "u1", cid, h, f"q{i}", "a" * 5000)
        cid, h = cv.load(s, "u1", cid)
    assert len(h) == cv.MAX_TURNS and h[-2]["content"] == "q9"
    assert all(len(t["content"]) <= cv.MAX_CHARS for t in h)


def test_function_app_ignores_client_history():
    src = (Path(__file__).resolve().parents[1] / "app" / "function_app.py").read_text()
    assert 'body.get("history")' not in src and "conversation.load(" in src
