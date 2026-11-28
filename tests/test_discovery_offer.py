"""The one-tap offer that turns a watch owner into a discovery subscriber."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from aiogram.types import User

import i18n
from config import Settings
from handlers import watches as watches_handler
from handlers.watches import _watches_view
from keyboards import watch_created_keyboard


class _FakeCallback:
    def __init__(self, user_id: int, data: str) -> None:
        self.data = data
        self.message = object()
        self.from_user = User(id=user_id, is_bot=False, first_name="Tester")


def _watch() -> dict:
    return {
        "id": 1,
        "branch_name": "Mall of Egypt",
        "date": "2026-12-16",
        "movie_name": "Dune: Part Three",
        "showtime": "19:30",
        "hall_type": "Standard",
        "last_status": "AVAILABLE",
        "last_seats": 42,
        "alert_mode": "all",
        "snoozed_until": None,
        "scope": "showtime",
        "provider": "vox",
        "required_seats": 1,
        "time_window": None,
    }


def _callbacks(markup) -> list[str]:
    return [
        button.callback_data
        for row in markup.inline_keyboard
        for button in row
        if button.callback_data
    ]


def test_watch_list_offers_discovery_only_when_asked():
    i18n.set_language("ar")

    text, markup = _watches_view([_watch()], Settings(), offer_discovery=True)
    assert "متابعة الأفلام الجديدة متوقفة" in text
    assert "ds:first" in _callbacks(markup)
    assert "ds:later" in _callbacks(markup)

    plain_text, plain_markup = _watches_view([_watch()], Settings())
    assert "متابعة الأفلام الجديدة متوقفة" not in plain_text
    assert "ds:first" not in _callbacks(plain_markup)


def test_new_watch_card_can_carry_the_offer():
    i18n.set_language("ar")

    offered = _callbacks(watch_created_keyboard(7, offer_discovery=True))
    assert "ds:first" in offered

    plain = _callbacks(watch_created_keyboard(7))
    assert "ds:first" not in plain


@pytest.mark.asyncio
async def test_one_tap_turns_the_offer_into_active_alerts(db, test_settings):
    i18n.set_language("ar")
    user = await db.get_or_create_user(971)
    edits: list[tuple[str, object]] = []
    answers: list[str] = []

    async def fake_edit(callback, text, keyboard=None, photo_url=None):
        edits.append((text, keyboard))

    async def fake_answer(callback, text="", alert=False):
        answers.append(text)

    with (
        patch.object(watches_handler, "edit", fake_edit),
        patch.object(watches_handler, "answer", fake_answer),
    ):
        await watches_handler.enable_discovery_from_offer(
            _FakeCallback(971, "ds:first"), db, test_settings
        )

    sub = await db.get_subscription(int(user["id"]))
    assert sub is not None and sub["active"] == 1
    assert "اتفعّلت تنبيهات الأفلام الجديدة" in edits[0][0]


@pytest.mark.asyncio
async def test_not_now_is_remembered_and_never_asked_again(db, test_settings):
    i18n.set_language("ar")
    user = await db.get_or_create_user(972)
    edits: list[tuple[str, object]] = []

    async def fake_edit(callback, text, keyboard=None, photo_url=None):
        edits.append((text, keyboard))

    async def fake_answer(callback, text="", alert=False):
        pass

    with (
        patch.object(watches_handler, "edit", fake_edit),
        patch.object(watches_handler, "answer", fake_answer),
    ):
        await watches_handler.decline_discovery_offer(
            _FakeCallback(972, "ds:later"), db, test_settings
        )

    sub = await db.get_subscription(int(user["id"]))
    assert sub is not None and sub["active"] == 0
    assert "ds:first" not in _callbacks(edits[0][1])
