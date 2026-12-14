"""Movie/showtime discovery alerts were removed; old buttons must still answer."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import i18n
import strings
from handlers import settings as settings_handler
from handlers.settings import LEGACY_CALLBACK_PATTERN
from keyboards import settings_keyboard, watch_created_keyboard, watches_keyboard


def _callbacks(markup) -> set[str]:
    return {
        button.callback_data
        for row in markup.inline_keyboard
        for button in row
        if button.callback_data
    }


def test_discovery_modules_are_gone():
    root = Path(__file__).resolve().parent.parent
    assert not (root / "discovery.py").exists()
    assert not (root / "broadcaster.py").exists()
    assert not (root / "handlers" / "discovery.py").exists()


def test_settings_screen_is_language_delete_and_home_only():
    callbacks = _callbacks(settings_keyboard())
    assert callbacks == {"set:lang", "del:ask", "menu:home"}
    i18n.set_language("en")
    try:
        english = strings.settings_text("en")
    finally:
        i18n.set_language("ar")
    assert "Movie and showtime alerts" not in english
    assert "Advanced" not in english
    assert "تنبيهات الأفلام والمواعيد" not in strings.settings_text("ar")


def test_no_discovery_offer_on_watch_screens():
    assert not any(
        callback.startswith(("ds:", "dwm:"))
        for callback in _callbacks(watches_keyboard([]))
    )
    assert not any(
        callback.startswith(("ds:", "dwm:"))
        for callback in _callbacks(watch_created_keyboard(9))
    )


@pytest.mark.parametrize(
    "data",
    [
        "set:disc",
        "set:advanced",
        "set:delivery",
        "set:branches",
        "fb:all",
        "dl:instant",
        "ds:first",
        "dw:token",
        "dwm:token:0",
    ],
)
def test_legacy_callback_filter_matches_old_buttons(data):
    assert re.match(LEGACY_CALLBACK_PATTERN, data)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "data",
    ["set:disc", "set:advanced", "set:delivery", "set:branches", "fb:all", "dl:instant", "ds:first", "dwm:token:0"],
)
async def test_legacy_discovery_callbacks_answer_with_a_short_explanation(data):
    class FakeCallback:
        def __init__(self, value: str) -> None:
            self.data = value

    answers: list[tuple[str | None, bool]] = []

    async def fake_answer(callback, text=None, alert=False):
        answers.append((text, alert))

    original = settings_handler.answer
    settings_handler.answer = fake_answer
    try:
        await settings_handler.removed_feature(FakeCallback(data))
    finally:
        settings_handler.answer = original

    assert answers
    text, alert = answers[0]
    assert alert is True
    assert text == strings.feature_removed()
