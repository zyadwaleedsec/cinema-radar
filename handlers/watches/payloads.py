"""Pure payload builders and availability blocks for watch screens."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

import freshness
import i18n
import strings
from config import Settings
from handlers.utils import edit
from keyboards import (
    confirm_follow_keyboard,
    confirm_keyboard,
    confirm_new_day_keyboard,
    confirm_window_keyboard,
)
from links import branch_showtimes_url
from models import SOLD_OUT, Branch, Showtime, format_key
from providers.base import provider_supports_seats
from timeutil import today_iso

from .base import AddWatch, _window_match


def _format_counts(showtimes: list[Showtime]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for showtime in showtimes:
        key = format_key(showtime.hall_type)
        counts[key] = counts.get(key, 0) + 1
    return counts


def _visible_showtimes(data: dict[str, Any]) -> list[Showtime]:
    showtimes = [Showtime.from_dict(s) for s in data.get("showtimes", [])]
    selected = data.get("format")
    if not selected:
        return showtimes
    return [s for s in showtimes if format_key(s.hall_type) == selected]


def _confirm_payload(
    data: dict[str, Any], settings: Settings
) -> tuple[str, Any]:
    """Rebuild the confirmation screen from the stored flow data."""

    supports_seats = bool(data.get("supports_seats", True))
    branch = data.get("branch", {})
    movie = data.get("movie", {})
    date = data.get("date", "")
    showtime = data.get("showtime", {})
    scope = data.get("scope", "showtime")
    branch_scope = data.get("branch_scope")
    window = data.get("window")
    selected_format = data.get("format")
    if data.get("follow_all"):
        branches = data.get("window_branches", [])
        movie_name = data.get("movie_name", data.get("pending_query", ""))
        cinemas = len({br.get("provider") for br in branches})
        text = strings.confirm_follow_all(
            movie_name,
            len(branches),
            cinemas,
            supports_seats=supports_seats,
            scope=branch_scope,
        )
        note = data.get("cairo_note") or ""
        if note:
            text = f"{text}\n\n{note}"
        return text, confirm_follow_keyboard()
    if window:
        movie_name = data.get("movie_name", data.get("pending_query", ""))
        branch_count = sum(
            1
            for br in data.get("window_branches", [])
            if any(_window_match(s, window, settings.morning_end_hour) for s in br["showtimes"])
        )
        text = strings.confirm_window(
            movie_name,
            date,
            window,
            branch_count,
            settings.morning_end_hour,
            branch_scope,
        )
        note = data.get("cairo_note") or ""
        if note:
            text = f"{text}\n\n{note}"
        return text, confirm_window_keyboard()
    if data.get("new_day"):
        return (
            strings.confirm_new_day(
                branch.get("name", ""),
                movie.get("name", ""),
            ),
            confirm_new_day_keyboard(),
        )
    format_label = strings.format_label(selected_format) if selected_format else None
    if scope == "movie_all_dates":
        text = strings.confirm_all_dates(
            branch.get("name", ""),
            movie.get("name", ""),
            int(data.get("date_count") or 0),
            format_label,
            supports_seats=supports_seats,
        )
    elif scope == "movie":
        shows = _visible_showtimes(data)
        text = strings.confirm_movie_watch(
            branch.get("name", ""),
            date,
            movie.get("name", ""),
            int(data.get("showtime_count") or len(shows)),
            [s.status for s in shows],
            format_label,
            supports_seats=supports_seats,
        )
    else:
        text = strings.confirm_watch(
            branch.get("name", ""),
            date,
            movie.get("name", ""),
            showtime.get("time", ""),
            showtime.get("hall_type", ""),
            showtime.get("status", ""),
            supports_seats=supports_seats,
        )
    return text, confirm_keyboard()


def _confirm_poster(data: dict[str, Any]) -> str | None:
    return (data.get("movie") or {}).get("poster_url")


#: Telegram accepts more, but 48 booking buttons is already a wall of links.
#: Every named session still appears in the availability text.
MAX_AVAILABILITY_BUTTONS = 48


@dataclass(frozen=True)
class CurrentAvailability:
    """What is bookable right now, plus the matching inline buttons."""

    text: str
    sessions: tuple[tuple[str, str], ...] = ()
    link: str | None = None
    link_label: str | None = None


def _session_tuples(
    shows: list[Showtime],
) -> list[tuple[str, str, str, int | None]]:
    return [
        (show.time, show.hall_type, show.status, show.seats_available)
        for show in shows
    ]


def _usable_sessions(shows: list[Showtime]) -> list[Showtime]:
    """Sessions that can be opened right now.

    A sold-out show never gets a button.  A published count is shown in the
    card but never compared with a threshold: VOX does not publish counts, so
    a saved number would only hide a session that is actually bookable.
    """

    return [
        show for show in shows if show.status != SOLD_OUT and show.booking_url
    ]


def _movie_filter(
    shows: list[Showtime], movie_id: object, movie_name: object
) -> list[Showtime]:
    movie_id = str(movie_id or "")
    movie_name = str(movie_name or "")
    if not movie_id and not movie_name:
        return shows
    return [
        show
        for show in shows
        if (movie_id and str(show.movie_id) == movie_id)
        or (movie_name and show.movie_name == movie_name)
    ]


def _format_filter(shows: list[Showtime], hall_type: object) -> list[Showtime]:
    key = format_key(hall_type)
    if key == "*":
        return shows
    return [show for show in shows if format_key(show.hall_type) == key]


def _day_page(
    provider: str, branch_id: object, branch_name: object, date: str
) -> str | None:
    if not date or date == "*":
        return None
    return branch_showtimes_url(
        Branch(
            id=str(branch_id or ""),
            name=str(branch_name or branch_id or ""),
            provider=str(provider or ""),
        ),
        date,
        i18n.current_language(),
    )


def _stale_providers() -> set[str]:
    return {name for name, _age in freshness.stale()}


def _availability_payload(
    shows: list[Showtime],
    *,
    scope: str,
    supports_seats: bool,
    date: str = "",
    link: str | None = None,
    fallback_status: str = "",
    fallback_seats: int | None = None,
    allow_buttons: bool = True,
    branch: str | None = None,
) -> CurrentAvailability:
    """Build the text and one exact button per usable session."""

    text = strings.availability_now(
        _session_tuples(shows),
        status=fallback_status,
        seats=fallback_seats,
        scope=scope,
        supports_seats=supports_seats,
        date=date,
    )
    buttons: list[tuple[str, str]] = []
    if allow_buttons:
        for show in _usable_sessions(shows):
            label = (
                strings.branch_session_button_label(
                    branch or "", show.time, show.hall_type
                )
                if branch
                else strings.session_button_label(show.time, show.hall_type)
            )
            buttons.append((label, str(show.booking_url)))
    return CurrentAvailability(
        text=text,
        sessions=tuple(buttons[:MAX_AVAILABILITY_BUTTONS]),
        link=link,
        link_label=strings.BTN_ALL_SHOWTIMES_LINK if link else None,
    )


async def _availability_block(
    selected: Any, data: dict[str, Any]
) -> CurrentAvailability:
    """Show what is bookable right now and promise to keep watching.

    The flow already holds a snapshot of the day, but it can be minutes old by
    the time the user confirms.  A fresh read makes the "watch created" card
    accurate; if the cinema cannot be reached the stored snapshot is used but
    no booking button is offered, because its status may have changed.
    """

    branch = data.get("branch", {})
    movie = data.get("movie", {})
    date = data.get("date", "")
    scope = data.get("scope", "showtime")
    selected_format = data.get("format")
    stored = _visible_showtimes(data)
    fresh: list[Showtime] = []
    probed = False
    if date and hasattr(selected, "get_showtimes"):
        try:
            fresh = list(
                await selected.get_showtimes(
                    branch.get("id", ""),
                    date,
                    movie_id=movie.get("id", ""),
                    force_refresh=True,
                )
            )
            probed = True
        except Exception:
            fresh = []
    if fresh:
        movie_id = movie.get("id")
        movie_name = movie.get("name")
        if movie_id or movie_name:
            fresh = _movie_filter(fresh, movie_id, movie_name)
        if selected_format:
            fresh = [
                s for s in fresh if format_key(s.hall_type) == selected_format
            ]
        fresh.sort(key=lambda s: (s.time, s.hall_type))
    used_stored = False
    if not fresh and not probed:
        fresh = stored
        used_stored = True
    showtime = data.get("showtime") or {}
    link = _day_page(
        getattr(selected, "name", None) or "",
        branch.get("id"),
        branch.get("name"),
        date,
    )
    if scope == "showtime" and showtime:
        match = next(
            (
                s
                for s in fresh
                if s.time == showtime.get("time")
                and s.hall_type == showtime.get("hall_type")
            ),
            None,
        )
        if match is not None:
            fresh = [match]
        else:
            return CurrentAvailability(
                strings.availability_now(
                    [],
                    status=showtime.get("status", ""),
                    seats=showtime.get("seats_available"),
                    scope="showtime",
                    supports_seats=getattr(selected, "supports_seats", True),
                ),
                link=link,
                link_label=strings.BTN_ALL_SHOWTIMES_LINK if link else None,
            )
    if not fresh:
        return CurrentAvailability(
            strings.availability_empty(date)
            if probed
            else strings.availability_unavailable(date),
            link=link,
            link_label=strings.BTN_ALL_SHOWTIMES_LINK if link else None,
        )
    provider_name = getattr(selected, "name", None) or ""
    return _availability_payload(
        fresh,
        scope=scope,
        supports_seats=getattr(selected, "supports_seats", True),
        # An all-days card has no visible day anywhere else; name the day the
        # snapshot came from so "available right now" is not read as today.
        date=date if scope == "movie_all_dates" else "",
        link=link,
        allow_buttons=probed and not used_stored and provider_name not in _stale_providers(),
    )


def _snapshot_shows(value: Any) -> list[Showtime]:
    """Normalise the showtimes kept in the flow state (objects or JSON)."""

    shows: list[Showtime] = []
    for item in value or []:
        if isinstance(item, Showtime):
            shows.append(item)
        else:
            shows.append(Showtime.from_dict(item))
    return shows


def _grouped_snapshot_availability(
    branches: list[dict[str, Any]],
    *,
    scope: str,
    date: str,
    settings: Settings,
    window: str | None = None,
    selected_format: str | None = None,
) -> CurrentAvailability:
    """Availability for the watch that just covered several branches.

    The add flow already fetched the chosen day, so this reuses that snapshot
    instead of firing one request per branch at confirmation time.
    """

    groups: list[tuple[str, list[tuple[str, str, str, int | None]]]] = []
    buttons: list[tuple[str, str]] = []
    supports_seats = any(
        provider_supports_seats(branch.get("provider")) for branch in branches
    )
    for branch in branches:
        shows = _movie_filter(
            _snapshot_shows(branch.get("showtimes")),
            branch.get("movie_id"),
            branch.get("movie_name"),
        )
        if selected_format:
            shows = [
                show
                for show in shows
                if format_key(show.hall_type) == selected_format
            ]
        if window:
            shows = [
                show
                for show in shows
                if _window_match(show, window, settings.morning_end_hour)
            ]
        if not shows:
            continue
        shows.sort(key=lambda show: (show.time, show.hall_type))
        label = str(branch.get("branch_name") or branch.get("branch_id") or "")
        groups.append((label, _session_tuples(shows)))
        buttons.extend(
            (
                strings.branch_session_button_label(label, show.time, show.hall_type),
                str(show.booking_url),
            )
            for show in _usable_sessions(shows)
        )
    if not groups:
        return CurrentAvailability(strings.availability_empty(date))
    return CurrentAvailability(
        strings.availability_grouped(
            groups,
            date=date,
            scope=scope,
            supports_seats=supports_seats,
        ),
        sessions=tuple(buttons[:MAX_AVAILABILITY_BUTTONS]),
    )


def _watch_provider(
    providers: Any, provider: Any, name: str
) -> Any:
    """Resolve the provider that owns a stored watch row."""

    if providers is not None and hasattr(providers, "get"):
        try:
            return providers.get(name)
        except Exception:
            return None
    if provider is not None and getattr(provider, "name", None) == name:
        return provider
    return None


def _watch_shows(
    watch: dict[str, Any],
    shows: list[Showtime],
    *,
    morning_end_hour: int,
) -> list[Showtime]:
    scope = watch.get("scope") or "showtime"
    if scope == "showtime":
        return [
            show
            for show in shows
            if show.time == watch.get("showtime")
            and show.hall_type == watch.get("hall_type")
        ]
    filtered = _movie_filter(
        shows, watch.get("movie_id"), watch.get("movie_name")
    )
    filtered = _format_filter(filtered, watch.get("hall_type"))
    window = watch.get("time_window")
    if window:
        filtered = [
            show
            for show in filtered
            if _window_match(show, str(window), morning_end_hour)
        ]
    filtered.sort(key=lambda show: (show.time, show.hall_type))
    return filtered


def _watch_day(watch: dict[str, Any], settings: Settings) -> str:
    date = str(watch.get("date") or "")
    if date and date != "*":
        return date
    # All-days and all-cinemas watches have no single day; "right now" means
    # today, not a scan of every listed date.
    return today_iso(settings.timezone)


async def _watch_availability(
    watch: dict[str, Any],
    providers: Any,
    settings: Settings,
    *,
    provider: Any = None,
) -> CurrentAvailability | None:
    """Live availability for one branch watch, or ``None`` when not shown."""

    if (watch.get("alert_mode") or "all") == "new_date":
        return None
    provider_name = str(watch.get("provider") or "")
    selected = _watch_provider(providers, provider, provider_name)
    branch_id = str(watch.get("branch_id") or "")
    if selected is None or not branch_id:
        return None
    date = _watch_day(watch, settings)
    link = _day_page(provider_name, branch_id, watch.get("branch_name"), date)
    try:
        shows = list(
            await selected.get_showtimes(
                branch_id,
                date,
                movie_id=str(watch.get("movie_id") or "") or None,
            )
        )
    except Exception:
        return CurrentAvailability(
            strings.availability_unavailable(date),
            link=link,
            link_label=strings.BTN_ALL_SHOWTIMES_LINK if link else None,
        )
    filtered = _watch_shows(
        watch, shows, morning_end_hour=settings.morning_end_hour
    )
    if not filtered:
        return CurrentAvailability(
            strings.availability_empty(date),
            link=link,
            link_label=strings.BTN_ALL_SHOWTIMES_LINK if link else None,
        )
    return _availability_payload(
        filtered,
        scope=watch.get("scope") or "showtime",
        supports_seats=provider_supports_seats(provider_name),
        date=date,
        link=link,
        allow_buttons=provider_name not in _stale_providers(),
    )


async def _fetch_branch_day(
    selected: Any, row: dict[str, Any], day: str
) -> tuple[dict[str, Any], list[Showtime] | None]:
    try:
        shows = list(
            await selected.get_showtimes(
                str(row.get("branch_id") or ""),
                day,
                movie_id=str(row.get("movie_id") or "") or None,
            )
        )
    except Exception:
        return row, None
    return row, shows


async def _follow_availability(
    rows: list[dict[str, Any]],
    providers: Any,
    *,
    day: str,
) -> CurrentAvailability | None:
    """Today's availability for every branch of an all-cinemas follow."""

    tasks = []
    for row in rows:
        provider_name = str(row.get("provider") or "")
        selected = _watch_provider(providers, None, provider_name)
        if selected is None:
            continue
        tasks.append(_fetch_branch_day(selected, row, day))
    if not tasks:
        return None
    results = await asyncio.gather(*tasks)
    stale = _stale_providers()
    groups: list[tuple[str, list[tuple[str, str, str, int | None]]]] = []
    buttons: list[tuple[str, str]] = []
    reachable = 0
    supports_seats = False
    for row, shows in results:
        provider_name = str(row.get("provider") or "")
        supports_seats = supports_seats or provider_supports_seats(provider_name)
        if shows is None:
            continue
        reachable += 1
        filtered = _movie_filter(
            shows, row.get("movie_id"), row.get("movie_name")
        )
        filtered.sort(key=lambda show: (show.time, show.hall_type))
        if not filtered:
            continue
        label = strings.branch_short_name(
            provider_name,
            row.get("branch_id"),
            str(row.get("branch_name") or row.get("branch_id") or ""),
        )
        groups.append((label, _session_tuples(filtered)))
        if provider_name not in stale:
            buttons.extend(
                (
                    strings.branch_session_button_label(
                        label, show.time, show.hall_type
                    ),
                    str(show.booking_url),
                )
                for show in _usable_sessions(filtered)
            )
    if reachable == 0:
        return CurrentAvailability(strings.availability_unavailable(day))
    if not groups:
        return CurrentAvailability(strings.availability_empty(day))
    return CurrentAvailability(
        strings.availability_grouped(
            groups,
            date=day,
            scope="movie_all_dates",
            supports_seats=supports_seats,
        ),
        sessions=tuple(buttons[:MAX_AVAILABILITY_BUTTONS]),
    )


async def _show_confirm(callback: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    data = await state.get_data()
    await state.set_state(
        AddWatch.window
        if data.get("window") or data.get("follow_all")
        else AddWatch.showtime
    )
    text, keyboard = _confirm_payload(data, settings)
    poster = _confirm_poster(data)
    await edit(
        callback,
        strings.truncate(text, 1000) if poster else text,
        keyboard,
        photo_url=poster,
    )
