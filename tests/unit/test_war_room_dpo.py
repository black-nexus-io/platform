from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from app.workspace_routes import _save_war_room_dpo


def _access() -> SimpleNamespace:
    return SimpleNamespace(tenant_id=uuid4(), user_id=uuid4())


def test_dpo_pair_is_saved_only_after_opted_in_revision() -> None:
    db = MagicMock()
    db.execute.return_value.scalar_one_or_none.return_value = True

    saved = _save_war_room_dpo(
        db,
        _access(),
        "Prepare a vendor risk brief",
        "Rejected first draft",
        "Critic-corrected final brief",
        1,
    )

    assert saved is True
    assert db.execute.call_count == 2
    statement = str(db.execute.call_args_list[1].args[0])
    params = db.execute.call_args_list[1].args[1]
    assert params["prompt"] == "Prepare a vendor risk brief"
    assert params["rejected"] == "Rejected first draft"
    assert params["chosen"] == "Critic-corrected final brief"
    assert "war_room_self_correction" in statement
    db.commit.assert_called_once()


def test_dpo_pair_is_not_saved_without_opt_in() -> None:
    db = MagicMock()
    db.execute.return_value.scalar_one_or_none.return_value = False

    saved = _save_war_room_dpo(db, _access(), "task", "rejected", "chosen", 1)

    assert saved is False
    db.execute.assert_called_once()
    db.commit.assert_not_called()


def test_dpo_pair_is_not_saved_without_a_critique_revision() -> None:
    db = MagicMock()

    saved = _save_war_room_dpo(db, _access(), "task", "rejected", "chosen", 0)

    assert saved is False
    db.execute.assert_not_called()
    db.commit.assert_not_called()
