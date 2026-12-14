"""Language, account actions and the remaining everyday settings."""

from __future__ import annotations

from typing import Any

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import i18n
import strings
from handlers.utils import answer, edit, send
from keyboards import settings_keyboard

router = Router(name="settings")


def _settings_view() -> tuple[str, Any]:
    return strings.settings_text(i18n.get_language()), settings_keyboard()


@router.message(Command("settings"))
async def settings_cmd(message: Message, state: FSMContext) -> None:
    await state.clear()
    text, keyboard = _settings_view()
    await send(message, text, keyboard)


@router.callback_query(F.data == "menu:settings")
async def open_settings(callback: CallbackQuery, state: FSMContext) -> None:
    await answer(callback)
    await state.clear()
    text, keyboard = _settings_view()
    await edit(callback, text, keyboard)


# Movie/showtime alerts were removed.  Old chats and alerts still carry
# buttons from that feature, so every legacy callback answers with one short
# explanation instead of failing silently.
LEGACY_CALLBACK_PATTERN = r"^(set:(?:disc|advanced|delivery|branches)|(?:fb|dl|ds|dwm?):)"


@router.callback_query(F.data.regexp(LEGACY_CALLBACK_PATTERN))
async def removed_feature(callback: CallbackQuery) -> None:
    await answer(callback, strings.feature_removed(), alert=True)
