"""Showtime picker, movie info and watch creation confirmation."""

from __future__ import annotations

from typing import Any

from aiogram import F
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

import strings
from config import Settings
from db import Database, DuplicateWatch, WatchLimitReached
from handlers.utils import answer, edit, int_part, split_cb
from keyboards import (
    movie_info_keyboard,
    showtime_keyboard,
    watch_created_keyboard,
)
from models import Movie, Showtime, TargetKey, format_key
from providers.base import provider_supports_seats
from scheduler import Scheduler, expected_opening_for
from timeutil import today_iso

from .base import AddWatch, _ack, _selected_provider, _show_watch_limit, _watch_expiry, router
from .catalog import _imax_extra, _imax_status
from .lookup import _localized_movie
from .payloads import (
    CurrentAvailability,
    _availability_block,
    _format_counts,
    _show_confirm,
    _visible_showtimes,
)


@router.callback_query(AddWatch.showtime, F.data.startswith("fm:"))
async def showtime_format(callback: CallbackQuery, state: FSMContext) -> None:
    value = split_cb(callback.data, 2)[1]
    data = await state.get_data()
    showtimes = [Showtime.from_dict(s) for s in data.get("showtimes", [])]
    counts = _format_counts(showtimes)
    selected = None if value == "all" else value
    if selected is not None and selected not in counts:
        await answer(callback, strings.format_not_found(), alert=True)
        return
    await state.update_data(format=selected)
    movie = data.get("movie", {})
    date = data.get("date", "")
    visible = [s for s in showtimes if selected is None or format_key(s.hall_type) == selected]
    await edit(
        callback,
        strings.choose_showtime(movie.get("name", ""), date, extra=_imax_extra(movie)),
        showtime_keyboard(
            visible,
            formats=counts,
            current_format=selected,
            date_count=len(data.get("dates", [])),
        ),
    )
    await answer(
        callback,
        strings.format_filtered(strings.format_label(selected))
        if selected
        else strings.format_filtered(None),
    )


@router.callback_query(AddWatch.showtime, F.data == "mv:info")
async def show_movie_info(
    callback: CallbackQuery,
    state: FSMContext,
    provider: Any,
    db: Database,
    imax: Any = None,
    providers: Any = None,
    metadata: Any = None,
) -> None:
    await _ack(callback)
    data = await state.get_data()
    provider = _selected_provider(providers, provider, data)
    provider_name = getattr(provider, "name", None) or "vox"
    movie_data = data.get("movie", {})
    movie = Movie(**{name: movie_data.get(name) for name in Movie.__dataclass_fields__})
    details = movie
    if hasattr(provider, "get_movie_details"):
        try:
            details = await provider.get_movie_details(movie)
        except Exception:
            details = movie
    name = details.name
    synopsis = details.synopsis
    localized = await _localized_movie(metadata, name)
    if localized is not None:
        name = localized.title or name
        synopsis = localized.overview or synopsis
    facts = strings.movie_facts(details.duration_minutes, details.rating, details.language)
    showtimes = [Showtime.from_dict(item) for item in data.get("showtimes", [])]
    status = movie_data.get("imax_status")
    if not status and provider_name == "vox":
        status = await _imax_status(db, imax, movie_data, showtimes)
    text = strings.movie_info(
        name,
        synopsis,
        facts,
        extra=strings.imax_line(status),
    )
    photo_url = details.poster_url or movie_data.get("poster_url")
    await edit(
        callback,
        strings.truncate(text, 1000) if photo_url else text,
        movie_info_keyboard(details.trailer_url),
        photo_url=photo_url,
    )


@router.callback_query(AddWatch.showtime, F.data == "info:back")
async def movie_info_back(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    all_showtimes = [Showtime.from_dict(s) for s in data.get("showtimes", [])]
    visible = _visible_showtimes(data)
    movie = data.get("movie", {})
    date = data.get("date", "")
    await edit(
        callback,
        strings.choose_showtime(movie.get("name", ""), date, extra=_imax_extra(movie)),
        showtime_keyboard(
            visible,
            formats=_format_counts(all_showtimes),
            current_format=data.get("format"),
            date_count=len(data.get("dates", [])),
        ),
    )
    await answer(callback)


@router.callback_query(AddWatch.showtime, F.data.startswith("st_p:"))
async def showtimes_page(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    all_showtimes = [Showtime.from_dict(s) for s in data.get("showtimes", [])]
    visible = _visible_showtimes(data)
    movie = data.get("movie", {})
    date = data.get("date", "")
    page = int_part(callback.data, 1, 2) or 0
    await edit(
        callback,
        strings.choose_showtime(movie.get("name", ""), date, extra=_imax_extra(movie)),
        showtime_keyboard(
            visible,
            page,
            formats=_format_counts(all_showtimes),
            current_format=data.get("format"),
            date_count=len(data.get("dates", [])),
        ),
    )
    await answer(callback)


@router.callback_query(AddWatch.showtime, F.data.regexp(r"^st:\d+$"))
async def showtime_chosen(
    callback: CallbackQuery, state: FSMContext, settings: Settings
) -> None:
    data = await state.get_data()
    showtimes = _visible_showtimes(data)
    index = int_part(callback.data, 1, 2) or 0
    if not (0 <= index < len(showtimes)):
        await answer(callback, strings.error_expired(), alert=True)
        return
    showtime = showtimes[index].to_dict()
    if not data.get("supports_seats", True):
        # Scene has no seat state, and a single listed session has nothing left
        # to watch.  A day-wide movie watch is the useful unit there: it catches
        # every new session the cinema adds.
        await state.update_data(
            showtime=showtime,
            scope="movie",
            showtime_count=len(showtimes),
        )
    else:
        await state.update_data(showtime=showtime, scope="showtime")
    await _show_confirm(callback, state, settings)
    await answer(callback)


@router.callback_query(AddWatch.showtime, F.data == "st:all")
async def showtime_all_chosen(
    callback: CallbackQuery, state: FSMContext, settings: Settings
) -> None:
    data = await state.get_data()
    showtimes = _visible_showtimes(data)
    if not showtimes:
        await answer(callback, strings.error_generic(), alert=True)
        return
    first = sorted(showtimes, key=lambda s: (s.time, s.hall_type))[0]
    await state.update_data(scope="movie", showtime=first.to_dict(), showtime_count=len(showtimes))
    await _show_confirm(callback, state, settings)
    await answer(callback)


@router.callback_query(AddWatch.showtime, F.data == "st:alldays")
async def showtime_all_dates(
    callback: CallbackQuery, state: FSMContext, settings: Settings
) -> None:
    data = await state.get_data()
    dates = sorted(
        value for value in data.get("dates", []) if value >= today_iso(settings.timezone)
    )[: settings.all_dates_max]
    if not dates:
        await answer(callback, strings.all_dates_unavailable(), alert=True)
        return
    await state.update_data(scope="movie_all_dates", date_count=len(dates))
    await _show_confirm(callback, state, settings)
    await answer(callback)


@router.callback_query(
    F.data.startswith("add:seats")
    | F.data.startswith("w:seats:")
    | F.data.startswith("ws:")
)
async def seat_option_removed(callback: CallbackQuery) -> None:
    """Explain old seat-threshold buttons still present in chat history."""

    await answer(callback, strings.seat_option_removed())


async def _convert_existing_to_new_day(
    db: Database,
    user_id: int,
    provider_name: str,
    branch: dict[str, Any],
    movie: dict[str, Any],
    watch_limit: int | None = None,
) -> dict[str, Any] | None:
    """Turn the matching every-date watch into a new-day watch, if it exists.

    The match ignores the stored format: an every-date watch created for IMAX
    is still the same movie watch.  Reactivating an inactive row consumes an
    active slot, so it must respect the limit just like a new watch would.
    """

    existing = await db.find_watch_by_key(
        user_id=user_id,
        provider=provider_name,
        branch_id=branch.get("id", ""),
        date="*",
        movie_id=movie.get("id", ""),
        showtime="*",
        hall_type=None,
    )
    if existing is None:
        return None
    if (
        not bool(existing.get("active"))
        and watch_limit is not None
        and await db.count_active_watches(user_id) >= watch_limit
    ):
        raise WatchLimitReached
    converted = await db.convert_to_new_day(
        int(existing["id"]),
        user_id,
        1,
        reset_baseline=not bool(existing.get("active")),
    )
    return existing if converted else None


@router.callback_query(AddWatch.showtime, F.data == "add:confirm")
async def confirm_add(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
    scheduler: Scheduler,
    provider: Any,
    providers: Any = None,
    imax: Any = None,
) -> None:
    await _ack(callback)
    data = await state.get_data()
    # The injected provider is only the default cinema.  A user who picked
    # Premiere or Renaissance must keep that choice all the way into the
    # database, otherwise the watcher asks VOX about foreign branch ids.
    selected = _selected_provider(providers, provider, data)
    provider_name = getattr(selected, "name", None) or settings.provider
    branch = data.get("branch", {})
    movie = data.get("movie", {})
    date = data.get("date", "")
    showtime = data.get("showtime", {})
    scope = data.get("scope", "showtime")
    movie_scope = scope in {"movie", "movie_all_dates"}
    all_dates = scope == "movie_all_dates"
    new_day = bool(data.get("new_day"))
    selected_format = data.get("format")
    user = await db.get_or_create_user(callback.from_user.id, watch_limit=settings.free_watch_limit)
    if new_day:
        # Conversion must run before add_watch: its limit check would otherwise
        # reject a user who already owns this every-date watch.
        try:
            converted = await _convert_existing_to_new_day(
                db,
                int(user["id"]),
                provider_name,
                branch,
                movie,
                watch_limit=int(user["watch_limit"]),
            )
        except WatchLimitReached:
            await _show_watch_limit(callback, state, user, settings)
            return
        if converted is not None:
            await state.clear()
            await edit(
                callback,
                strings.watch_converted_new_day(branch.get("name", ""), movie.get("name", "")),
                watch_created_keyboard(int(converted["id"])),
            )
            return
    details = movie
    if hasattr(selected, "get_movie_details"):
        try:
            details = (await selected.get_movie_details(Movie(**movie))).__dict__
        except Exception:
            details = movie
    stored_showtimes = [Showtime.from_dict(item) for item in data.get("showtimes", [])]
    imax_status = movie.get("imax_status") or await _imax_status(db, imax, movie, stored_showtimes)
    expires_at = _watch_expiry(data, scope, showtime, settings)
    try:
        watch_id = await db.add_watch(
            user_id=int(user["id"]),
            provider=provider_name,
            branch_id=branch.get("id", ""),
            branch_name=branch.get("name", ""),
            date="*" if all_dates else date,
            movie_id=movie.get("id", ""),
            movie_name=movie.get("name", ""),
            showtime="*" if movie_scope else showtime.get("time", ""),
            hall_type=(selected_format or "*") if movie_scope else showtime.get("hall_type", ""),
            watch_limit=int(user["watch_limit"]),
            booking_url=None if all_dates else showtime.get("booking_url"),
            alert_mode="new_date" if new_day else "all",
            scope=scope,
            poster_url=details.get("poster_url"),
            duration_minutes=details.get("duration_minutes"),
            rating=details.get("rating"),
            language=details.get("language"),
            synopsis=details.get("synopsis"),
            trailer_url=details.get("trailer_url"),
            imax_status=imax_status or details.get("imax_status"),
            expires_at=expires_at,
        )
    except WatchLimitReached:
        await _show_watch_limit(callback, state, user, settings)
        return
    except DuplicateWatch:
        if new_day:
            try:
                converted = await _convert_existing_to_new_day(
                    db,
                    int(user["id"]),
                    provider_name,
                    branch,
                    movie,
                    watch_limit=int(user["watch_limit"]),
                )
            except WatchLimitReached:
                await _show_watch_limit(callback, state, user, settings)
                return
            if converted is not None:
                await state.clear()
                await edit(
                    callback,
                    strings.watch_converted_new_day(branch.get("name", ""), movie.get("name", "")),
                    watch_created_keyboard(int(converted["id"])),
                )
                return
        await edit(callback, strings.duplicate_watch())
        await state.clear()
        return

    target = TargetKey(
        provider=provider_name,
        branch_id=branch.get("id", ""),
        date=date,
        movie_id=movie.get("id", ""),
    )
    if not all_dates:
        scheduler.add(
            target, status=showtime.get("status"), expected_open_at=expected_opening_for(date, timezone=settings.timezone)
        )
    await state.clear()
    if all_dates and new_day:
        text = strings.watch_created_new_day(
            branch.get("name", ""),
            movie.get("name", ""),
        )
    elif all_dates:
        text = strings.watch_created_all_dates(
            branch.get("name", ""),
            movie.get("name", ""),
            int(data.get("date_count") or 0),
            strings.format_label(selected_format) if selected_format else None,
            supports_seats=provider_supports_seats(provider_name),
        )
    elif movie_scope:
        text = strings.watch_created_movie(
            branch.get("name", ""),
            date,
            movie.get("name", ""),
            int(data.get("showtime_count") or 0),
            strings.format_label(selected_format) if selected_format else None,
            supports_seats=provider_supports_seats(provider_name),
        )
    else:
        text = strings.watch_created(
            branch.get("name", ""),
            date,
            movie.get("name", ""),
            showtime.get("time", ""),
            showtime.get("hall_type", ""),
        )
    availability = CurrentAvailability("")
    if not new_day:
        availability = await _availability_block(selected, data)
        text = f"{text}\n\n{availability.text}"
    if details.get("poster_url"):
        text = strings.truncate(text, 1000)
    await edit(
        callback,
        text,
        watch_created_keyboard(
            watch_id,
            sessions=list(availability.sessions),
            link=availability.link,
            link_label=availability.link_label,
        ),
        photo_url=details.get("poster_url"),
    )
