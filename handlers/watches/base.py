"""Shared states, router and small helpers for the watch flows."""

from __future__ import annotations

import re
from typing import Any

from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery

import strings
from cache import branches_key
from config import Settings
from handlers.utils import answer, edit, loading
from keyboards import (
    back_home_keyboard,
    support_keyboard,
)
from models import Showtime, format_key
from timeutil import day_end_iso, expiry_iso, today_iso

router = Router(name="watches")


class AddWatch(StatesGroup):
    cinema = State()
    branch = State()
    date = State()
    movie = State()
    search = State()
    showtime = State()
    window_movie = State()
    window = State()


#: TMDB is only consulted when the query actually contains Arabic letters.
_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")


async def _cached(cache: Any, key: str, ttl: float) -> Any:
    return await cache.get_json(key, ttl=ttl)


async def _ack(callback: CallbackQuery) -> None:
    """Acknowledge the tap immediately, then show a typing indicator."""

    await answer(callback)
    await loading(callback)


async def _branches(cache: Any, settings: Settings, provider: Any) -> list[dict[str, Any]]:
    # Read through the provider: it serves the cache first and only fetches
    # when the cache is empty/stale, so the menu still opens after a restart.
    provider_name = getattr(provider, "name", None) or settings.provider
    branches = [b.__dict__ for b in await provider.get_branches()]
    if not branches:
        branches = await _cached(cache, branches_key(provider_name), settings.cache_static_ttl)
    return branches


def _provider_names(providers: Any, provider: Any) -> list[str]:
    if providers is not None and hasattr(providers, "names"):
        return list(providers.names())
    return [getattr(provider, "name", None) or "vox"]


def _multi_provider(providers: Any, provider: Any) -> bool:
    """True only when the user must pick a cinema before picking a branch."""

    return len(_provider_names(providers, provider)) > 1


def _show_branch_groups(provider: Any) -> bool:
    """The Cairo/all shortcuts only make sense for VOX branches."""

    return (getattr(provider, "name", None) or "vox").lower() == "vox"


def _selected_provider(providers: Any, provider: Any, data: dict[str, Any]) -> Any:
    name = data.get("provider_name")
    if name and providers is not None and hasattr(providers, "get"):
        try:
            return providers.get(name)
        except Exception:
            pass
    return provider


def _window_match(showtime: Showtime, window: str, morning_end_hour: int) -> bool:
    try:
        hour = int((showtime.time or "").split(":", 1)[0])
    except (ValueError, IndexError):
        return False
    return hour < morning_end_hour if window == "morning" else hour >= morning_end_hour


def _watch_expiry(
    data: dict[str, Any], scope: str, showtime: dict[str, Any], settings: Settings
) -> str | None:
    """When should this watch stop mattering?"""

    date = data.get("date", "")
    if scope == "movie_all_dates":
        if data.get("new_day"):
            # The whole point is to outlive the last date currently on sale.
            return None
        dates = sorted(
            value for value in data.get("dates", []) if value >= today_iso(settings.timezone)
        )[: settings.all_dates_max]
        return day_end_iso(dates[-1], settings.timezone) if dates else None
    if scope == "movie":
        showtimes = [Showtime.from_dict(item) for item in data.get("showtimes", [])]
        selected = data.get("format")
        if selected:
            showtimes = [item for item in showtimes if format_key(item.hall_type) == selected]
        latest = max(
            (item.time for item in showtimes if item.time),
            default=showtime.get("time", ""),
        )
        if not latest:
            return day_end_iso(date, settings.timezone)
        return expiry_iso(date, latest, settings.timezone)
    return expiry_iso(date, showtime.get("time", ""), settings.timezone)


async def _begin_add(
    state: FSMContext,
    cache: Any,
    settings: Settings,
    provider: Any,
    search_first: bool = False,
) -> list[dict[str, Any]]:
    await state.clear()
    branches = await _branches(cache, settings, provider)
    if not branches:
        return []
    await state.set_state(AddWatch.branch)
    await state.update_data(
        branches=branches,
        provider_name=getattr(provider, "name", None) or settings.provider,
        branch_groups=_show_branch_groups(provider),
        search_first=search_first,
        supports_seats=getattr(provider, "supports_seats", True),
    )
    return branches


async def _show_watch_limit(
    callback: CallbackQuery,
    state: FSMContext,
    user: dict[str, Any],
    settings: Settings,
) -> None:
    await edit(
        callback,
        strings.watch_limit_reached(
            int(user["watch_limit"]),
            settings.supporter_watch_limit,
            settings.donation_min_amount,
            bool(user.get("is_supporter")),
        ),
        support_keyboard() if not bool(user.get("is_supporter")) else back_home_keyboard(),
    )
    await state.clear()
