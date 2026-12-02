"""Notification preferences: branches, event types and halls."""

from __future__ import annotations

import contextlib
import re
from typing import Any

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

import i18n
import strings
from cache import branches_key
from config import Settings
from db import Database
from handlers.utils import answer, edit, int_part, json_list, send, split_cb
from keyboards import (
    branches_filter_keyboard,
    delivery_keyboard,
    event_types_keyboard,
    settings_keyboard,
)

router = Router(name="settings")

ALL_EVENT_TYPES = [
    "NEW_MOVIE",
    "NEW_DATE_OPENED",
    "NEW_SHOWTIMES",
    "NEW_FORMAT_OPENED",
    "UPCOMING_MOVIE",
]

_EVENT_TYPE_CALLBACK = re.compile(
    rf"^ft:({'|'.join(re.escape(event) for event in ALL_EVENT_TYPES)})$"
)


class SettingsFlow(StatesGroup):
    filters = State()


async def _user_and_sub(
    db: Database, telegram_id: int, settings: Settings
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    user = await db.get_or_create_user(telegram_id, watch_limit=settings.free_watch_limit)
    sub = await db.get_subscription(int(user["id"]))
    return user, sub


def _subscription_values(sub: dict[str, Any] | None, **overrides: Any) -> dict[str, Any]:
    """Reuse the existing subscription, applying only the changed fields.

    ``active`` is deliberately inherited: editing a filter must never opt a
    user into alerts they had switched off.  Only ``set:disc`` turns it on.
    """

    values = {
        "branch_ids": json_list(sub.get("branch_ids")) if sub else [],
        "event_types": (json_list(sub.get("event_types")) if sub else list(ALL_EVENT_TYPES)),
        # Hall types are no longer a filter: every alert reaches every format,
        # and saving any preference clears a value left by an older version.
        "hall_type": None,
        "active": bool(sub.get("active")) if sub else False,
        "delivery": (sub or {}).get("delivery") or "hourly",
    }
    values.update(overrides)
    return values


async def _render(
    callback: CallbackQuery, user: dict[str, Any], sub: dict[str, Any] | None, settings: Settings
) -> None:
    text, keyboard = _settings_view(user, sub, settings)
    await edit(callback, text, keyboard)


def _settings_view(
    user: dict[str, Any], sub: dict[str, Any] | None, settings: Settings
) -> tuple[str, Any]:
    branches = json_list(sub.get("branch_ids")) if sub else []
    types = json_list(sub.get("event_types")) if sub else ALL_EVENT_TYPES
    text = strings.settings_text(
        bool(user.get("notify_cancellations", 1)),
        bool(sub and sub.get("active")),
        len(branches),
        types or ALL_EVENT_TYPES,
        i18n.get_language(),
        (sub or {}).get("delivery") or "hourly",
    )
    return text, settings_keyboard(user, sub)


@router.message(Command("settings"))
async def settings_cmd(
    message: Message, db: Database, settings: Settings, state: FSMContext
) -> None:
    await state.clear()
    user, sub = await _user_and_sub(db, message.from_user.id, settings)
    text, keyboard = _settings_view(user, sub, settings)
    await send(message, text, keyboard)


@router.callback_query(F.data == "menu:settings")
async def open_settings(
    callback: CallbackQuery, db: Database, settings: Settings, state: FSMContext
) -> None:
    await answer(callback)
    await state.clear()
    user, sub = await _user_and_sub(db, callback.from_user.id, settings)
    await _render(callback, user, sub, settings)


@router.callback_query(F.data == "set:cancel")
async def toggle_cancel(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    user, sub = await _user_and_sub(db, callback.from_user.id, settings)
    await db.update_user_settings(
        int(user["id"]), notify_cancellations=0 if user.get("notify_cancellations") else 1
    )
    user, sub = await _user_and_sub(db, callback.from_user.id, settings)
    await _render(callback, user, sub, settings)
    await answer(callback, strings.setting_saved())


@router.callback_query(F.data == "set:disc")
async def toggle_discovery(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    user, sub = await _user_and_sub(db, callback.from_user.id, settings)
    if sub and sub.get("active"):
        await db.set_subscription_active(int(user["id"]), False)
    else:
        # The only place that opts a user in.  Filters chosen while the feature
        # was off are kept and take effect now.
        await db.upsert_subscription(int(user["id"]), **_subscription_values(sub, active=True))
    user, sub = await _user_and_sub(db, callback.from_user.id, settings)
    await _render(callback, user, sub, settings)
    await answer(callback, strings.setting_saved())


@router.callback_query(F.data == "set:delivery")
async def delivery_menu(
    callback: CallbackQuery, db: Database, settings: Settings
) -> None:
    _, sub = await _user_and_sub(db, callback.from_user.id, settings)
    await edit(
        callback,
        strings.delivery_text(
            (sub or {}).get("delivery") or "hourly", settings.discovery_digest_hour
        ),
        delivery_keyboard((sub or {}).get("delivery")),
    )
    await answer(callback)


@router.callback_query(F.data.regexp(r"^dl:(instant|hourly|daily)$"))
async def set_delivery(
    callback: CallbackQuery, db: Database, settings: Settings
) -> None:
    value = split_cb(callback.data, 2)[1]
    user, sub = await _user_and_sub(db, callback.from_user.id, settings)
    if sub is None:
        # Keep the alert switch untouched: opening Settings must not opt a
        # user into alerts.
        await db.upsert_subscription(
            int(user["id"]),
            **_subscription_values(None, delivery=value),
        )
    else:
        await db.set_subscription_delivery(int(user["id"]), value)
    user, sub = await _user_and_sub(db, callback.from_user.id, settings)
    await _render(callback, user, sub, settings)
    await answer(callback, strings.setting_saved())


@router.callback_query(F.data == "set:branches")
async def branches_menu(
    callback: CallbackQuery,
    db: Database,
    settings: Settings,
    cache: Any,
    state: FSMContext,
    provider: Any,
    providers: Any = None,
) -> None:
    names = (
        list(providers.names())
        if providers is not None and hasattr(providers, "names")
        else [getattr(provider, "name", None) or settings.provider]
    )
    branches: list[dict[str, Any]] = []
    for name in names:
        provider_obj = (
            providers.get(name) if providers is not None and hasattr(providers, "get") else provider
        )
        items = await cache.get_json(branches_key(name), ttl=settings.cache_static_ttl)
        if not items:
            with contextlib.suppress(Exception):
                items = [b.__dict__ for b in await provider_obj.get_branches()]
        for item in items or []:
            item = dict(item)
            item.setdefault("provider", name)
            branches.append(item)
    if not branches:
        await edit(callback, strings.no_data())
        await answer(callback)
        return
    _, sub = await _user_and_sub(db, callback.from_user.id, settings)
    selected = json_list(sub.get("branch_ids")) if sub else []
    await state.set_state(SettingsFlow.filters)
    await state.update_data(
        branches=branches, selected_branches=selected, selected_types=[], mode="branches"
    )
    await edit(
        callback,
        strings.choose_branches_text(),
        branches_filter_keyboard(branches, selected),
    )
    await answer(callback)


@router.callback_query(SettingsFlow.filters, F.data.startswith("fb_p:"))
async def branches_page(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    page = int_part(callback.data, 1, 2) or 0
    await edit(
        callback,
        strings.choose_branches_text(),
        branches_filter_keyboard(data.get("branches", []), data.get("selected_branches", []), page),
    )
    await answer(callback)


@router.callback_query(SettingsFlow.filters, F.data.regexp(r"^fb:\d+$"))
async def toggle_branch(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    branches = data.get("branches", [])
    selected = list(data.get("selected_branches", []))
    index = int_part(callback.data, 1, 2)
    if index is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    if not (0 <= index < len(branches)):
        await answer(callback, strings.error_generic(), alert=True)
        return
    branch = branches[index]
    branch_id = branch["id"]
    provider = branch.get("provider") or "vox"
    key = f"{provider}:{branch_id}"
    if key in selected:
        selected.remove(key)
    else:
        selected.append(key)
    await state.update_data(selected_branches=selected)
    await edit(
        callback,
        strings.choose_branches_text(),
        branches_filter_keyboard(branches, selected),
    )
    await answer(callback)


@router.callback_query(F.data == "fb:done")
async def save_branches(
    callback: CallbackQuery, db: Database, settings: Settings, state: FSMContext
) -> None:
    data = await state.get_data()
    selected = list(data.get("selected_branches", []))
    user, sub = await _user_and_sub(db, callback.from_user.id, settings)
    await db.upsert_subscription(
        int(user["id"]),
        **_subscription_values(sub, branch_ids=selected),
    )
    await state.clear()
    user, sub = await _user_and_sub(db, callback.from_user.id, settings)
    await _render(callback, user, sub, settings)
    await answer(callback, strings.setting_saved())


@router.callback_query(F.data == "set:types")
async def types_menu(
    callback: CallbackQuery, db: Database, settings: Settings, state: FSMContext
) -> None:
    _, sub = await _user_and_sub(db, callback.from_user.id, settings)
    selected = json_list(sub.get("event_types")) if sub else ALL_EVENT_TYPES
    await state.set_state(SettingsFlow.filters)
    await state.update_data(selected_types=selected, mode="types")
    await edit(callback, strings.choose_event_types_text(), event_types_keyboard(selected))
    await answer(callback)


@router.callback_query(
    SettingsFlow.filters,
    F.data.regexp(_EVENT_TYPE_CALLBACK),
)
async def toggle_type(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    selected = list(data.get("selected_types", []))
    value = split_cb(callback.data, 2)[1]
    if value in ALL_EVENT_TYPES:
        if value in selected:
            selected.remove(value)
        else:
            selected.append(value)
        await state.update_data(selected_types=selected)
    await edit(callback, strings.choose_event_types_text(), event_types_keyboard(selected))
    await answer(callback)


@router.callback_query(F.data == "ft:done")
async def save_types(
    callback: CallbackQuery, db: Database, settings: Settings, state: FSMContext
) -> None:
    data = await state.get_data()
    selected = list(data.get("selected_types", ALL_EVENT_TYPES)) or ALL_EVENT_TYPES
    user, sub = await _user_and_sub(db, callback.from_user.id, settings)
    await db.upsert_subscription(int(user["id"]), **_subscription_values(sub, event_types=selected))
    await state.clear()
    user, sub = await _user_and_sub(db, callback.from_user.id, settings)
    await _render(callback, user, sub, settings)
    await answer(callback, strings.setting_saved())


