"""The chat forgives spelling mistakes, understands Banglish, and remembers the last plan."""

import uuid

from app import db
from app.core.chat import canonical, is_bangla, understand_by_rules

ROADS = [{"id": "R1", "name": "Station Road"}, {"id": "R2", "name": "College Road"}]


def test_misspelt_banglish_is_understood():
    q = understand_by_rules("raod 2 te utsob er bhiiir, dubble hobe, 30 mint", ROADS)
    assert q["intent"] == "plan" and q["road_id"] == "R2" and q["growth"] == 1.0 and q["minutes"] == 30
    assert is_bangla("raod 2 te utsob er bhiiir")


def test_misspelt_road_name_and_english():
    assert understand_by_rules("colege road e mela", ROADS)["road_id"] == "R2"
    q = understand_by_rules("festval rush on road 1 for 2 hours", ROADS)
    assert q["intent"] == "plan" and q["road_id"] == "R1" and q["minutes"] == 120


def test_typo_matching_is_not_too_loose():
    assert canonical("utsob") == "rush" and canonical("brishtii") == "rain"
    assert canonical("table") is None  # a normal word is not forced into traffic vocabulary
    assert understand_by_rules("ki obostha ekhon", ROADS)["intent"] == "status"


def test_follow_up_uses_the_last_plan():
    last = {"changes": {"R2": 1.0}, "minutes": 20}
    q = understand_by_rules("ar 45 minute barao", ROADS, last)
    assert q["intent"] == "plan" and q["road_ids"] == ["R2"] and q["minutes"] == 45 and q["from_memory"]
    assert q["growth"] == 1.0


def test_falling_crowd_greeting_and_thanks():
    assert understand_by_rules("rasta 1 faka hoye jabe", ROADS)["growth"] == -0.5
    assert understand_by_rules("assalamualaikum", ROADS)["intent"] == "greet"
    assert understand_by_rules("dhonnobad", ROADS)["intent"] == "thanks"


def test_chat_is_saved_and_cleared():
    jid = "test-" + uuid.uuid4().hex[:8]
    db.add_chat(jid, "user", "রোড ২-এ ভিড়")
    db.add_chat(jid, "assistant", "plan", {"changes": {"R2": 0.5}})
    saved = db.chat_history(jid)
    assert [m["role"] for m in saved] == ["user", "assistant"] and saved[1]["meta"]["changes"] == {"R2": 0.5}
    db.clear_chat(jid)
    assert db.chat_history(jid) == []
