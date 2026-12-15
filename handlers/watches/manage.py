"""Watch list, watch detail, alert-mode management and deep links."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from aiogram import F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import strings
from cache import dates_key
from config import Settings
from db import Database
from handlers.utils import answer, edit, int_part, send, split_cb
from keyboards import (
    WATCH_PAGE_SIZE,
    back_home_keyboard,
    date_keyboard,
    watch_delete_confirm_keyboard,
    watch_detail_keyboard,
    watch_modes_keyboard,
    watches_clear_confirm_keyboard,
    watches_keyboard,
)
from providers.base import provider_supports_seats
from timeutil import resolve_timezone, today_iso
from ui.theme import DIVIDER
from watcher import MODE_NEW_DATE, VALID_MODES

from .base import AddWatch, _ack, _branches, _cached, _selected_provider, router
from .catalog import _parse_branch_suffix
from .lookup import _localized_movie
from .payloads import CurrentAvailability, _follow_availability, _watch_availability


def _collapse_follows(watches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per all-cinemas follow instead of one row per branch."""

    counts: dict[str, int] = {}
    for watch in watches:
        group_id = watch.get("group_id")
        if watch.get("follow_all") and group_id:
            counts[str(group_id)] = counts.get(str(group_id), 0) + 1
    collapsed: list[dict[str, Any]] = []
    seen: set[str] = set()
    for watch in watches:
        group_id = watch.get("group_id")
        if watch.get("follow_all") and group_id:
            key = str(group_id)
            if key in seen:
                continue
            seen.add(key)
            watch = dict(watch)
            watch["branch_name"] = (
                strings.branch_scope_label("cairo")
                if (watch.get("group_scope") or "all") == "cairo"
                else strings.follow_branch_label(counts[key])
            )
            watch["provider"] = "all"
            watch["time_window"] = None
        collapsed.append(watch)
    return collapsed


def _watches_view(
    watches: list[dict[str, Any]],
    settings: Settings,
    page: int = 0,
) -> tuple[str, Any]:
    watches = _collapse_follows(watches)
    pages = max(1, (len(watches) + WATCH_PAGE_SIZE - 1) // WATCH_PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    if not watches:
        return strings.no_watches(), watches_keyboard([])
    start = page * WATCH_PAGE_SIZE
    visible = watches[start : start + WATCH_PAGE_SIZE]
    lines = [strings.watches_page_title(len(watches)), DIVIDER]
    current_group = None
    for index, watch in enumerate(visible):
        group = strings.watches_group(str(watch.get("date") or ""))
        if group != current_group:
            lines.append("")
            lines.append(group)
            current_group = group
        elif index:
            lines.append("")
        branch_label = watch["branch_name"]
        if watch.get("time_window"):
            branch_label += (
                f" · {strings.window_label(watch['time_window'], settings.morning_end_hour)}"
            )
        lines.append(
            strings.watch_row(
                branch_label,
                watch["date"],
                watch["movie_name"],
                watch["showtime"],
                watch["hall_type"],
                watch.get("last_status") or "UNKNOWN",
                watch.get("last_seats"),
                watch.get("alert_mode"),
                watch.get("snoozed_until"),
                watch.get("scope"),
                watch.get("provider"),
            )
        )
    lines += ["", strings.watches_retention_note(settings.watch_retention_days)]
    return "\n".join(lines), watches_keyboard(watches, page)


async def _render_watches(
    callback: CallbackQuery,
    db: Database,
    user: dict[str, Any],
    settings: Settings,
    page: int = 0,
) -> None:
    watches = await db.list_watches(int(user["id"]))
    text, keyboard = _watches_view(watches, settings, page)
    await edit(callback, text, keyboard)


@router.callback_query(F.data == "menu:watches")
async def my_watches(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    await answer(callback)
    user = await db.get_or_create_user(callback.from_user.id, watch_limit=settings.free_watch_limit)
    await _render_watches(callback, db, user, settings)


@router.callback_query(F.data.startswith("wp:"))
async def watches_page(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    await answer(callback)
    page = int_part(callback.data, 1, 2) or 0
    user = await db.get_or_create_user(callback.from_user.id, watch_limit=settings.free_watch_limit)
    await _render_watches(callback, db, user, settings, page)


@router.message(Command("watches"))
async def watches_cmd(message: Message, db: Database, settings: Settings) -> None:
    user = await db.get_or_create_user(message.from_user.id, watch_limit=settings.free_watch_limit)
    watches = await db.list_watches(int(user["id"]))
    text, keyboard = _watches_view(watches, settings)
    await send(message, text, keyboard)


async def _owned_watch(
    callback: CallbackQuery, db: Database, settings: Settings, watch_id: int
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    user = await db.get_or_create_user(callback.from_user.id, watch_limit=settings.free_watch_limit)
    watch = await db.get_watch(watch_id)
    if not watch or int(watch["user_id"]) != int(user["id"]) or not watch.get("active"):
        return None, user
    return watch, user


async def _follow_rows(db: Database, watch: dict[str, Any]) -> list[dict[str, Any]]:
    """Every active branch row when this is an all-cinemas follow."""

    if not watch.get("follow_all") or not watch.get("group_id"):
        return [watch]
    rows = await db.group_watches(str(watch["group_id"]), int(watch["user_id"]))
    return rows or [watch]


def _snooze_clock(value: str | None, settings: Settings) -> str | None:
    if not value:
        return None
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return value
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    local = moment.astimezone(resolve_timezone(settings.timezone))
    return strings.format_time(local.strftime("%H:%M"))


async def _watch_detail_payload(
    watch: dict[str, Any],
    settings: Settings,
    metadata: Any = None,
    db: Database | None = None,
    providers: Any = None,
    provider: Any = None,
    *,
    with_availability: bool = False,
) -> tuple[str, Any]:
    title = watch["movie_name"]
    localized = await _localized_movie(metadata, title)
    if localized is not None:
        title = localized.title or title
    follow_rows: list[dict[str, Any]] = []
    if watch.get("follow_all") and watch.get("group_id") and db is not None:
        follow_rows = await db.group_watches(
            str(watch["group_id"]), int(watch["user_id"])
        )
    if follow_rows:
        branch = strings.follow_branch_label(len(follow_rows))
        provider = "all"
        date = "*"
        showtime = "*"
        hall = "*"
        scope = "movie_all_dates"
    else:
        branch = watch["branch_name"]
        provider = watch.get("provider")
        date = watch["date"]
        showtime = watch["showtime"]
        hall = watch["hall_type"]
        scope = watch.get("scope")
    availability: CurrentAvailability | None = None
    if with_availability:
        if follow_rows:
            availability = await _follow_availability(
                follow_rows,
                providers,
                day=today_iso(settings.timezone),
            )
        else:
            availability = await _watch_availability(
                watch, providers, settings, provider=provider
            )
    text = strings.watch_detail(
        branch,
        date,
        title,
        showtime,
        hall,
        watch.get("alert_mode"),
        _snooze_clock(watch.get("snoozed_until"), settings),
        scope,
        provider,
    )
    if availability is not None:
        text = f"{availability.text}\n\n{text}"
    return (
        text,
        watch_detail_keyboard(
            watch,
            sessions=list(availability.sessions) if availability else None,
            link=availability.link if availability else None,
            link_label=availability.link_label if availability else None,
        ),
    )


async def _render_watch_detail(
    callback: CallbackQuery,
    watch: dict[str, Any],
    settings: Settings,
    metadata: Any = None,
    db: Database | None = None,
) -> None:
    text, keyboard = await _watch_detail_payload(watch, settings, metadata, db)
    await edit(callback, text, keyboard)


@router.callback_query(F.data.startswith("w:cfg:"))
async def watch_settings(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
    metadata: Any = None,
    provider: Any = None,
    providers: Any = None,
) -> None:
    watch_id = int_part(callback.data, 2, 3)
    if watch_id is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    await state.clear()
    watch, user = await _owned_watch(callback, db, settings, watch_id)
    if watch is None:
        await _render_watches(callback, db, user, settings)
        await answer(callback, strings.error_generic(), alert=True)
        return
    await _ack(callback)
    text, keyboard = await _watch_detail_payload(
        watch,
        settings,
        metadata,
        db,
        providers=providers,
        provider=provider,
        with_availability=True,
    )
    await edit(callback, text, keyboard)


@router.callback_query(F.data.startswith("w:modes:"))
async def watch_alert_modes(
    callback: CallbackQuery, db: Database, settings: Settings, metadata: Any = None
) -> None:
    watch_id = int_part(callback.data, 2, 3)
    if watch_id is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    watch, _ = await _owned_watch(callback, db, settings, watch_id)
    if watch is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    title = watch["movie_name"]
    localized = await _localized_movie(metadata, title)
    if localized is not None:
        title = localized.title or title
    rows = await _follow_rows(db, watch)
    follow = bool(watch.get("follow_all"))
    supports_seats = any(provider_supports_seats(row.get("provider")) for row in rows)
    provider = "all" if follow else watch.get("provider")
    await edit(
        callback,
        strings.watch_modes(
            title,
            strings.follow_branch_label(len(rows)) if follow else watch["branch_name"],
            "*" if follow else watch["date"],
            "movie_all_dates" if follow else watch.get("scope"),
            supports_seats=supports_seats,
            seat_note=strings.seat_data_note(provider),
        ),
        watch_modes_keyboard(watch, supports_seats=supports_seats),
    )
    await answer(callback)


@router.callback_query(F.data.startswith("w:mode:"))
async def watch_alert_mode(
    callback: CallbackQuery, db: Database, settings: Settings, metadata: Any = None
) -> None:
    watch_id = int_part(callback.data, 2, 4)
    if watch_id is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    mode = split_cb(callback.data, 4)[3]
    if mode not in VALID_MODES:
        await answer(callback, strings.error_generic(), alert=True)
        return
    watch, user = await _owned_watch(callback, db, settings, watch_id)
    if watch is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    scope = "movie_all_dates" if watch.get("follow_all") else (watch.get("scope") or "showtime")
    rows = await _follow_rows(db, watch)
    if mode == "seats" and not any(
        provider_supports_seats(row.get("provider")) for row in rows
    ):
        # No cinema in this watch reports seat state; do not switch it into a
        # mode that cannot produce a single alert.
        await answer(callback, strings.error_expired(), alert=True)
        return
    if mode == MODE_NEW_DATE and scope != "movie_all_dates":
        # A showtime or single-day watch can never produce a new-date event, so
        # this mode would silently switch all its alerts off.
        await answer(callback, strings.error_generic(), alert=True)
        return
    if watch.get("follow_all") and watch.get("group_id"):
        await db.set_group_alert_mode(
            str(watch["group_id"]), int(user["id"]), mode
        )
        if mode == MODE_NEW_DATE:
            await db.clear_group_expiry(str(watch["group_id"]), int(user["id"]))
            await db.clear_group_snooze(str(watch["group_id"]), int(user["id"]))
    else:
        await db.set_watch_alert_mode(watch_id, int(user["id"]), mode)
        if mode == MODE_NEW_DATE:
            # A new-day watch must outlive the last date currently on sale, and
            # a snooze left over from the old alert type would hide the first
            # alert.
            await db.set_watch_expires_at(watch_id, None)
            await db.clear_watch_snooze(watch_id)
    watch = await db.get_watch(watch_id)
    if watch is not None:
        await _render_watch_detail(callback, watch, settings, metadata, db)
    await answer(callback, strings.watch_mode_set(mode))


@router.callback_query(F.data.startswith("w:snz:"))
async def watch_snooze(
    callback: CallbackQuery, db: Database, settings: Settings, metadata: Any = None
) -> None:
    watch_id = int_part(callback.data, 2, 3)
    if watch_id is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    watch, user = await _owned_watch(callback, db, settings, watch_id)
    if watch is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    until = datetime.now(UTC) + timedelta(hours=1)
    if watch.get("follow_all") and watch.get("group_id"):
        await db.snooze_group(
            str(watch["group_id"]), int(user["id"]), until.isoformat(timespec="seconds")
        )
    else:
        await db.snooze_watch(watch_id, int(user["id"]), until.isoformat(timespec="seconds"))
    watch = await db.get_watch(watch_id)
    if watch is not None:
        await _render_watch_detail(callback, watch, settings, metadata, db)
    await answer(
        callback,
        strings.watch_snoozed(_snooze_clock(until.isoformat(), settings) or ""),
    )


@router.callback_query(F.data.startswith("w:snz0:"))
async def watch_unsnooze(
    callback: CallbackQuery, db: Database, settings: Settings, metadata: Any = None
) -> None:
    watch_id = int_part(callback.data, 2, 3)
    if watch_id is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    watch, _ = await _owned_watch(callback, db, settings, watch_id)
    if watch is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    if watch.get("follow_all") and watch.get("group_id"):
        await db.clear_group_snooze(str(watch["group_id"]), int(watch["user_id"]))
    else:
        await db.clear_watch_snooze(watch_id)
    watch = await db.get_watch(watch_id)
    if watch is not None:
        await _render_watch_detail(callback, watch, settings, metadata, db)
    await answer(callback, strings.watch_unsnoozed())


@router.callback_query(F.data.startswith("wa:snz:"))
async def alert_snooze(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    watch_id = int_part(callback.data, 2, 3)
    if watch_id is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    watch, user = await _owned_watch(callback, db, settings, watch_id)
    if watch is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    until = datetime.now(UTC) + timedelta(hours=1)
    if watch.get("follow_all") and watch.get("group_id"):
        await db.snooze_group(
            str(watch["group_id"]), int(user["id"]), until.isoformat(timespec="seconds")
        )
    else:
        await db.snooze_watch(watch_id, int(user["id"]), until.isoformat(timespec="seconds"))
    await answer(
        callback,
        strings.watch_snoozed(_snooze_clock(until.isoformat(), settings) or ""),
    )


@router.callback_query(F.data.startswith("wa:del:"))
async def alert_remove_watch(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    watch_id = int_part(callback.data, 2, 3)
    if watch_id is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    watch, user = await _owned_watch(callback, db, settings, watch_id)
    if watch is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    if watch.get("follow_all") and watch.get("group_id"):
        await db.deactivate_group(str(watch["group_id"]), int(user["id"]))
    else:
        await db.deactivate_watch(watch_id, user_id=int(user["id"]))
    await edit(callback, strings.watch_removed_from_alert())
    await answer(callback, strings.watch_removed())


@router.callback_query(F.data.startswith("w:del:"))
async def delete_watch(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    watch_id = int_part(callback.data, 2, 3)
    if watch_id is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    watch, _ = await _owned_watch(callback, db, settings, watch_id)
    if watch is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    when = strings.relative_date(watch["date"])
    if watch.get("follow_all"):
        rows = await _follow_rows(db, watch)
        when = strings.follow_scope_label(len(rows))
    elif watch.get("scope") not in {"movie", "movie_all_dates"} and watch.get("showtime") not in {
        "",
        "*",
    }:
        when = f"{when} — {strings.format_time(watch['showtime'])}"
    await edit(
        callback,
        strings.confirm_remove_watch(watch["movie_name"], when),
        watch_delete_confirm_keyboard(watch_id),
    )
    await answer(callback)


@router.callback_query(F.data.startswith("w:dely:"))
async def confirm_delete_watch(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    watch_id = int_part(callback.data, 2, 3)
    if watch_id is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    watch, user = await _owned_watch(callback, db, settings, watch_id)
    if watch is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    if watch.get("follow_all") and watch.get("group_id"):
        await db.deactivate_group(str(watch["group_id"]), int(user["id"]))
    else:
        await db.deactivate_watch(watch_id, user_id=int(user["id"]))
    await _render_watches(callback, db, user, settings)
    await answer(callback, strings.watch_removed())


@router.callback_query(F.data == "w:all")
async def delete_all_watches(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    user = await db.get_or_create_user(callback.from_user.id, watch_limit=settings.free_watch_limit)
    watches = await db.list_watches(int(user["id"]))
    if not watches:
        await _render_watches(callback, db, user, settings)
        await answer(callback)
        return
    await edit(
        callback,
        strings.confirm_delete_all(len(_collapse_follows(watches))),
        watches_clear_confirm_keyboard(),
    )
    await answer(callback)


@router.callback_query(F.data == "w:ally")
async def confirm_delete_all_watches(
    callback: CallbackQuery, db: Database, settings: Settings
) -> None:
    user = await db.get_or_create_user(callback.from_user.id, watch_limit=settings.free_watch_limit)
    await db.deactivate_all_watches(int(user["id"]))
    await _render_watches(callback, db, user, settings)
    await answer(callback, strings.all_watches_removed())


# -------------------------------------------------------------------- deep links
async def send_watch_detail_message(
    message: Message,
    db: Database,
    settings: Settings,
    watch_id: int,
    telegram_id: int | None = None,
    metadata: Any = None,
    provider: Any = None,
    providers: Any = None,
) -> None:
    """Open one watch from ``t.me/<bot>?start=w<id>`` after checking ownership."""

    tid = telegram_id or message.from_user.id
    user = await db.get_or_create_user(tid, watch_limit=settings.free_watch_limit)
    watch = await db.get_watch(watch_id)
    if not watch or int(watch["user_id"]) != int(user["id"]) or not watch.get("active"):
        await send(message, strings.error_expired(), back_home_keyboard())
        return
    text, keyboard = await _watch_detail_payload(
        watch,
        settings,
        metadata,
        db,
        providers=providers,
        provider=provider,
        with_availability=True,
    )
    await send(message, text, keyboard)


async def start_branch_deeplink(
    message: Message,
    state: FSMContext,
    cache: Any,
    settings: Settings,
    provider: Any,
    suffix: str,
    telegram_id: int | None = None,
    providers: Any = None,
) -> bool:
    """Jump straight to the date step of ``?start=b<provider>_<branch>``.

    Legacy links carry a bare ``?start=b<branch>`` and default to VOX.
    """

    provider_name, branch_id = _parse_branch_suffix(suffix, providers, provider, settings)
    selected = _selected_provider(providers, provider, {"provider_name": provider_name})
    branches = await _branches(cache, settings, selected)
    branch = next((item for item in branches if str(item.get("id")) == branch_id), None)
    if branch is None:
        return False
    dates = await selected.get_dates(branch["id"])
    if not dates:
        dates = await _cached(
            cache, dates_key(provider_name, branch["id"]), settings.cache_listings_ttl
        )
    if not dates:
        await state.clear()
        await send(message, strings.no_dates(), back_home_keyboard())
        return True
    await state.update_data(
        branch=branch,
        dates=dates,
        provider_name=provider_name,
        supports_seats=provider_supports_seats(provider_name),
    )
    await state.set_state(AddWatch.date)
    await send(
        message,
        strings.choose_date(branch.get("name", "")),
        date_keyboard(dates),
    )
    return True
