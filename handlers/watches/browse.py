"""Branch, date, movie and navigation steps of the add-watch flow."""

from __future__ import annotations

import secrets
from typing import Any

from aiogram import F
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

import search
import strings
from cache import dates_key, movies_key
from config import Settings
from db import Database, DuplicateWatch, WatchLimitReached
from handlers.utils import answer, edit, int_part, split_cb
from keyboards import (
    back_home_keyboard,
    branch_keyboard,
    cinema_keyboard,
    confirm_cairo_new_day_keyboard,
    date_keyboard,
    movie_keyboard,
    retry_keyboard,
    search_keyboard,
    search_results_keyboard,
    showtime_keyboard,
    watch_created_keyboard,
    window_keyboard,
)
from models import Showtime
from providers.base import provider_supports_seats
from timeutil import today_iso

from .add import _all_cinemas_chosen
from .base import (
    AddWatch,
    _ack,
    _cached,
    _multi_provider,
    _provider_names,
    _selected_provider,
    _show_watch_limit,
    _window_match,
    router,
)
from .catalog import (
    _collect_movie_showtimes,
    _collect_window_showtimes,
    _dates_from_release,
    _imax_extra,
    _resolve_cairo_movie,
    _scoped_branch_entries,
)
from .lookup import _search_movies
from .payloads import _format_counts, _visible_showtimes


@router.callback_query(AddWatch.branch, F.data.startswith("br_p:"))
async def branches_page(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    branches = data.get("branches", [])
    page = int_part(callback.data, 1, 2) or 0
    text = (
        strings.search_choose_branch(data.get("pending_query", ""))
        if data.get("search_first")
        else strings.choose_branch()
    )
    await edit(
        callback,
        text,
        branch_keyboard(branches, page, show_groups=data.get("branch_groups", False)),
    )
    await answer(callback)


@router.callback_query(AddWatch.branch, F.data.startswith("br:"))
async def branch_chosen(
    callback: CallbackQuery,
    state: FSMContext,
    cache: Any,
    settings: Settings,
    provider: Any,
    providers: Any = None,
    metadata: Any = None,
) -> None:
    await _ack(callback)
    data = await state.get_data()
    provider = _selected_provider(providers, provider, data)
    branches = data.get("branches", [])
    index = int_part(callback.data, 1, 2) or 0
    if not (0 <= index < len(branches)):
        await answer(callback, strings.error_expired(), alert=True)
        return
    branch = branches[index]
    provider_name = getattr(provider, "name", None) or settings.provider
    dates = await provider.get_dates(branch["id"])
    if not dates:
        dates = await _cached(
            cache, dates_key(provider_name, branch["id"]), settings.cache_listings_ttl
        )
    # A searched coming-soon title has no sessions before its first screening
    # day, so the date picker must start there instead of at "today".
    if data.get("search_first"):
        dates = await _dates_from_release(
            dates, data.get("pending_query") or "", providers, provider, metadata
        )
    if not dates:
        await edit(callback, strings.no_dates(), retry_keyboard(f"br:{index}"))
        return
    await state.update_data(branch=branch, dates=dates, new_day=False)
    await state.set_state(AddWatch.date)
    await edit(callback, strings.choose_date(branch["name"]), date_keyboard(dates))


@router.callback_query(AddWatch.branch, F.data.startswith("bg:"))
async def branch_group_chosen(
    callback: CallbackQuery,
    state: FSMContext,
    settings: Settings,
    provider: Any,
    providers: Any = None,
    metadata: Any = None,
) -> None:
    """One-tap Cairo / all-branches watch from the branch picker."""

    group = split_cb(callback.data, 2)[1]
    data = await state.get_data()
    if group not in {"all", "cairo"} or not data.get("branch_groups"):
        await answer(callback, strings.error_expired(), alert=True)
        return
    await _all_cinemas_chosen(
        callback, state, settings, provider, providers, metadata, scope=group
    )


@router.callback_query(AddWatch.date, F.data.startswith("dt_p:"))
async def dates_page(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    dates = data.get("dates", [])
    branch = data.get("branch", {})
    page = int_part(callback.data, 1, 2) or 0
    if data.get("all_cinemas"):
        scope = data.get("branch_scope")
        cairo = scope == "cairo"
        movie = data.get("window_movie") or {}
        text = (
            strings.choose_date_cairo_movie(
                movie.get("name", ""), data.get("cairo_note", "")
            )
            if movie
            else strings.choose_date_all_cinemas(scope)
        )
        await edit(
            callback,
            text,
            date_keyboard(
                dates,
                page,
                back_cb=data.get("cairo_dates_back")
                or data.get("all_cinemas_back", "ab:cinema"),
                show_new_day=cairo,
                new_day_cb="nd:cairo",
            ),
        )
    else:
        await edit(
            callback,
            strings.choose_date(branch.get("name", "")),
            date_keyboard(dates, page),
        )
    await answer(callback)


@router.callback_query(AddWatch.date, F.data == "nd:start")
async def new_day_start(
    callback: CallbackQuery,
    state: FSMContext,
    cache: Any,
    settings: Settings,
    provider: Any,
    providers: Any = None,
) -> None:
    """Start a watch that only alerts when a new day becomes bookable."""

    await _ack(callback)
    data = await state.get_data()
    if data.get("all_cinemas"):
        await answer(callback, strings.error_expired(), alert=True)
        return
    provider = _selected_provider(providers, provider, data)
    branch = data.get("branch", {})
    dates = [value for value in data.get("dates", []) if value >= today_iso(settings.timezone)]
    if not dates:
        await edit(callback, strings.all_dates_unavailable(), back_home_keyboard())
        return
    first_date = min(dates)
    provider_name = getattr(provider, "name", None) or settings.provider
    branch_id = branch.get("id", "")
    branch_movies = getattr(provider, "get_branch_movies", None)
    movies = [m.__dict__ for m in await branch_movies(branch_id)] if callable(branch_movies) else []
    if not movies:
        # Older/fake providers only know the per-day list.
        movies = [m.__dict__ for m in await provider.get_movies(branch_id, first_date)]
    if not movies:
        movies = await _cached(
            cache,
            movies_key(provider_name, branch_id, first_date),
            settings.cache_listings_ttl,
        )
    if not movies:
        await edit(
            callback,
            strings.no_movies(),
            retry_keyboard("nd:start", "ab:date"),
        )
        return
    await state.update_data(
        new_day=True,
        date=first_date,
        movies=movies,
        movie_view=None,
        search_query="",
        movies_total=len(movies),
        date_count=len(dates),
    )
    await state.set_state(AddWatch.movie)
    await edit(
        callback,
        strings.choose_movie_new_day(branch.get("name", "")),
        movie_keyboard(movies),
    )


@router.callback_query(AddWatch.date, F.data == "nd:cairo")
async def cairo_new_day_start(
    callback: CallbackQuery,
    state: FSMContext,
    provider: Any,
    providers: Any = None,
) -> None:
    """Confirm a grouped new-day watch for the two Cairo branches."""

    await _ack(callback)
    data = await state.get_data()
    if data.get("branch_scope") != "cairo" or not data.get("all_cinemas"):
        await answer(callback, strings.error_expired(), alert=True)
        return
    movie = data.get("window_movie") or {}
    note = data.get("cairo_note") or ""
    if not movie:
        resolved = await _resolve_cairo_movie(providers, provider, data)
        if resolved is None:
            await edit(
                callback,
                strings.cairo_movie_not_found(
                    data.get("pending_query") or data.get("movie_name") or ""
                ),
                retry_keyboard("nd:cairo", "ab:date"),
            )
            return
        movie, note = resolved
        await state.update_data(window_movie=movie, movie_name=movie.get("name", ""))
    await state.update_data(cairo_note=note)
    await edit(
        callback,
        strings.confirm_new_day_cairo(movie.get("name", ""), note),
        confirm_cairo_new_day_keyboard(),
    )


async def _merge_cairo_group(
    db: Database,
    user_id: int,
    watch_limit: int,
    entries: list[dict[str, Any]],
    group_id: str,
) -> list[int]:
    """Fold any existing all-dates rows into the Cairo new-day group."""

    ids: list[int] = []
    for entry in entries:
        existing = await db.find_watch_by_key(
            user_id=user_id,
            provider=entry["provider"],
            branch_id=entry["branch_id"],
            date="*",
            movie_id=entry["movie_id"],
            showtime="*",
            hall_type=None,
        )
        if existing is None:
            new_id = await db.add_follow_watch(
                user_id=user_id,
                group_id=group_id,
                provider=entry["provider"],
                branch_id=entry["branch_id"],
                branch_name=entry["branch_name"],
                movie_id=entry["movie_id"],
                movie_name=entry["movie_name"],
                alert_mode="new_date",
                group_scope="cairo",
            )
            if new_id is not None:
                ids.append(new_id)
            continue
        if not bool(existing.get("active")) and (
            await db.count_active_watches(user_id) >= watch_limit
        ):
            raise WatchLimitReached
        await db.attach_to_group(
            int(existing["id"]),
            user_id,
            group_id,
            alert_mode="new_date",
            group_scope="cairo",
            reset_baseline=not bool(existing.get("active")),
        )
        ids.append(int(existing["id"]))
    if not ids:
        raise DuplicateWatch
    return ids


@router.callback_query(AddWatch.date, F.data == "add:confirm_cairo")
async def confirm_cairo_new_day(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
    provider: Any,
    providers: Any = None,
) -> None:
    await _ack(callback)
    data = await state.get_data()
    movie = data.get("window_movie") or {}
    if not movie or data.get("branch_scope") != "cairo":
        await edit(callback, strings.error_expired(), back_home_keyboard())
        await state.clear()
        return
    entries_branches = await _scoped_branch_entries(providers, provider, "cairo")
    if not entries_branches:
        await edit(callback, strings.cairo_movies_unavailable([]), back_home_keyboard())
        await state.clear()
        return
    user = await db.get_or_create_user(
        callback.from_user.id, watch_limit=settings.free_watch_limit
    )
    group_id = secrets.token_urlsafe(16)
    by_branch = data.get("window_movie_branches") or {}
    entries: list[dict[str, Any]] = []
    for name, _selected, branch in entries_branches:
        provider_name = getattr(branch, "provider", None) or name
        branch_key = f"{provider_name}:{branch.id}"
        local = by_branch.get(branch_key) or movie
        entries.append(
            {
                "provider": provider_name,
                "branch_id": branch.id,
                "branch_name": strings.branch_name(
                    provider_name,
                    branch.id,
                    str(getattr(branch, "name", "") or branch.id),
                ),
                "date": "*",
                "movie_id": local.get("id") or movie.get("id", ""),
                "movie_name": local.get("name") or movie.get("name", ""),
                "showtime": "*",
                "hall_type": "*",
                "scope": "movie_all_dates",
                "alert_mode": "new_date",
                "group_id": group_id,
                "group_scope": "cairo",
                "follow_all": 1,
            }
        )
    try:
        ids = await db.add_watch_group(
            int(user["id"]), int(user["watch_limit"]), entries
        )
    except WatchLimitReached:
        await _show_watch_limit(callback, state, user, settings)
        return
    except DuplicateWatch:
        try:
            ids = await _merge_cairo_group(
                db, int(user["id"]), int(user["watch_limit"]), entries, group_id
            )
        except WatchLimitReached:
            await _show_watch_limit(callback, state, user, settings)
            return
        except DuplicateWatch:
            await edit(callback, strings.duplicate_watch())
            await state.clear()
            return
    await state.clear()
    await edit(
        callback,
        strings.watch_created_new_day_cairo(
            movie.get("name", ""), data.get("cairo_note", "")
        ),
        watch_created_keyboard(ids[0]),
    )


async def _all_cinemas_date_chosen(
    callback: CallbackQuery,
    state: FSMContext,
    settings: Settings,
    provider: Any,
    providers: Any,
    data: dict[str, Any],
) -> None:
    dates = data.get("dates", [])
    index = int_part(callback.data, 1, 2) or 0
    if not (0 <= index < len(dates)):
        await answer(callback, strings.error_expired(), alert=True)
        return
    chosen = dates[index]
    query = search.clean_query(data.get("pending_query") or "")
    scope = data.get("branch_scope") or "all"
    movie = data.get("window_movie") or {}
    await edit(callback, strings.loading_showtimes(), back_home_keyboard())
    if movie:
        grouped = await _collect_movie_showtimes(
            providers, provider, chosen, movie, scope
        )
    else:
        grouped = await _collect_window_showtimes(
            providers, provider, chosen, query, scope
        )
    if not grouped:
        await edit(
            callback,
            strings.no_showtimes_window(
                movie.get("name") or query, chosen, scope
            ),
            retry_keyboard(f"dt:{index}"),
        )
        return
    movie_name = grouped[0]["movie_name"]
    note = data.get("cairo_note") or ""
    if scope == "cairo" and not note and len(grouped) == 1:
        # A typed search never went through the Cairo list; be explicit that
        # the chosen day only has the movie at one of the two branches.
        note = strings.cairo_single_branch_notice(grouped[0]["branch_name"])
    morning = sum(
        1
        for br in grouped
        for s in br["showtimes"]
        if _window_match(s, "morning", settings.morning_end_hour)
    )
    evening = sum(
        1
        for br in grouped
        for s in br["showtimes"]
        if _window_match(s, "evening", settings.morning_end_hour)
    )
    supports_seats = any(
        provider_supports_seats(br["provider"]) for br in grouped
    )
    await state.update_data(
        date=chosen,
        movie_name=movie_name,
        window_branches=grouped,
        new_day=False,
        follow_all=False,
        supports_seats=supports_seats,
        cairo_note=note,
    )
    await state.set_state(AddWatch.window)
    await edit(
        callback,
        strings.choose_window(movie_name, chosen, settings.morning_end_hour),
        window_keyboard(morning, evening, len(grouped), scope),
    )


@router.callback_query(AddWatch.date, F.data.startswith("dt:"))
async def date_chosen(
    callback: CallbackQuery,
    state: FSMContext,
    cache: Any,
    settings: Settings,
    provider: Any,
    providers: Any = None,
    metadata: Any = None,
) -> None:
    await _ack(callback)
    data = await state.get_data()
    if data.get("all_cinemas"):
        await _all_cinemas_date_chosen(callback, state, settings, provider, providers, data)
        return
    provider = _selected_provider(providers, provider, data)
    dates = data.get("dates", [])
    branch = data.get("branch", {})
    index = int_part(callback.data, 1, 2) or 0
    if not (0 <= index < len(dates)):
        await answer(callback, strings.error_expired(), alert=True)
        return
    chosen = dates[index]
    provider_name = getattr(provider, "name", None) or settings.provider
    # The day the user picked may not be in the cache yet.  Fetch it once, on
    # demand, through the shared rate-limited client, then cache it like any
    # other page.
    movies = [m.__dict__ for m in await provider.get_movies(branch["id"], chosen)]
    if not movies:
        movies = await _cached(
            cache,
            movies_key(provider_name, branch["id"], chosen),
            settings.cache_listings_ttl,
        )
    if not movies:
        await edit(callback, strings.no_movies(), retry_keyboard(f"dt:{index}", "dt_p:0"))
        return
    await state.update_data(
        date=chosen,
        movies=movies,
        movie_view=None,
        search_query="",
        movies_total=len(movies),
        new_day=False,
    )
    if data.get("search_first"):
        await state.set_state(AddWatch.search)
        pending = (data.get("pending_query") or "").strip()
        if pending:
            text, keyboard = await _search_movies(pending, state, metadata)
            await edit(callback, text, keyboard)
        else:
            await edit(
                callback,
                strings.search_prompt(branch.get("name", ""), chosen),
                search_keyboard(),
            )
    else:
        await state.set_state(AddWatch.movie)
        await edit(
            callback,
            strings.choose_movie(branch.get("name", ""), chosen),
            movie_keyboard(movies),
        )


@router.callback_query(AddWatch.movie, F.data.startswith("mv_p:"))
async def movies_page(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    view = data.get("movie_view")
    movies = view if view is not None else data.get("movies", [])
    branch = data.get("branch", {})
    date = data.get("date", "")
    page = int_part(callback.data, 1, 2) or 0
    keyboard = (
        search_results_keyboard(movies, page) if view is not None else movie_keyboard(movies, page)
    )
    text = (
        strings.search_results(
            data.get("search_query", ""),
            len(movies),
            data.get("movies_total", len(movies)),
        )
        if view is not None
        else strings.choose_movie(branch.get("name", ""), date)
    )
    await edit(callback, text, keyboard)
    await answer(callback)


@router.callback_query(AddWatch.movie, F.data == "mv_search")
@router.callback_query(AddWatch.search, F.data == "mv_search")
async def movie_search_prompt(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    branch = data.get("branch", {})
    date = data.get("date", "")
    await state.set_state(AddWatch.search)
    await edit(
        callback,
        strings.search_prompt(branch.get("name", ""), date),
        search_keyboard(),
    )
    await answer(callback)


@router.callback_query(AddWatch.movie, F.data == "mv_all")
@router.callback_query(AddWatch.search, F.data == "mv_all")
async def show_all_movies(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    movies = data.get("movies", [])
    branch = data.get("branch", {})
    date = data.get("date", "")
    await state.set_state(AddWatch.movie)
    await state.update_data(movie_view=None, search_query="", movies_total=len(movies))
    await edit(
        callback,
        strings.choose_movie(branch.get("name", ""), date),
        movie_keyboard(movies),
    )
    await answer(callback)


@router.callback_query(F.data.startswith("ab:"))
async def add_back(
    callback: CallbackQuery,
    state: FSMContext,
    provider: Any = None,
    providers: Any = None,
) -> None:
    """Move one step back without making a new upstream request."""

    await answer(callback)
    target = split_cb(callback.data, 2)[1]
    data = await state.get_data()
    branches = data.get("branches", [])
    branch = data.get("branch", {})
    date = data.get("date", "")
    dates = data.get("dates", [])
    movies = data.get("movies", [])
    movie = data.get("movie", {})
    if target == "cinema":
        if not _multi_provider(providers, provider) and branches:
            # VOX-only mode has no cinema step: Back goes straight to the
            # branch picker with the three names and the two shortcuts.
            await state.set_state(AddWatch.branch)
            text = (
                strings.search_choose_branch(data.get("pending_query", ""))
                if data.get("search_first")
                else strings.choose_branch()
            )
            await edit(
                callback,
                text,
                branch_keyboard(
                    branches, show_groups=data.get("branch_groups", False)
                ),
            )
            return
        await state.set_state(AddWatch.cinema)
        await edit(
            callback,
            strings.choose_cinema(),
            cinema_keyboard(_provider_names(providers, provider)),
        )
        return
    if target == "branch" and branches:
        await state.set_state(AddWatch.branch)
        text = (
            strings.search_choose_branch(data.get("pending_query", ""))
            if data.get("search_first")
            else strings.choose_branch()
        )
        back_cb = (
            "ab:cinema"
            if _multi_provider(providers, provider) and data.get("provider_name")
            else None
        )
        await edit(
            callback,
            text,
            branch_keyboard(
                branches, back_cb=back_cb, show_groups=data.get("branch_groups", False)
            ),
        )
        return
    if target == "date" and dates and (branch or data.get("all_cinemas")):
        await state.set_state(AddWatch.date)
        if data.get("all_cinemas"):
            scope = data.get("branch_scope")
            cairo = scope == "cairo"
            movie = data.get("window_movie") or {}
            text = (
                strings.choose_date_cairo_movie(
                    movie.get("name", ""), data.get("cairo_note", "")
                )
                if movie
                else strings.choose_date_all_cinemas(scope)
            )
            await edit(
                callback,
                text,
                date_keyboard(
                    dates,
                    back_cb=data.get("cairo_dates_back")
                    or data.get("all_cinemas_back", "ab:cinema"),
                    show_new_day=cairo,
                    new_day_cb="nd:cairo",
                ),
            )
        else:
            await edit(
                callback,
                strings.choose_date(branch.get("name", "")),
                date_keyboard(dates),
            )
        return
    if target == "movie" and branch and movies:
        await state.set_state(AddWatch.movie)
        view = data.get("movie_view")
        if view is not None:
            text = strings.search_results(
                data.get("search_query", ""),
                len(view),
                data.get("movies_total", len(movies)),
            )
            await edit(callback, text, search_results_keyboard(view))
        else:
            text = (
                strings.choose_movie_new_day(branch.get("name", ""))
                if data.get("new_day")
                else strings.choose_movie(branch.get("name", ""), date)
            )
            await edit(callback, text, movie_keyboard(movies))
        return
    if target == "search":
        await state.set_state(AddWatch.search)
        await edit(
            callback,
            strings.search_prompt(branch.get("name", ""), date),
            search_keyboard(),
        )
        return
    if target == "showtime" and movie:
        all_showtimes = [Showtime.from_dict(item) for item in data.get("showtimes", [])]
        visible = _visible_showtimes(data)
        if not visible:
            await edit(callback, strings.error_expired(), back_home_keyboard())
            return
        await state.set_state(AddWatch.showtime)
        await edit(
            callback,
            strings.choose_showtime(movie.get("name", ""), date, extra=_imax_extra(movie)),
            showtime_keyboard(
                visible,
                formats=_format_counts(all_showtimes),
                current_format=data.get("format"),
                date_count=len(dates),
            ),
        )
        return
    await edit(callback, strings.error_expired(), back_home_keyboard())
