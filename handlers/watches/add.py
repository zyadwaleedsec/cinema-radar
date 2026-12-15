"""First half of the add-watch flow: cinema, window, Cairo and follow picks."""

from __future__ import annotations

import secrets
from typing import Any

from aiogram import F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import search
import strings
from config import Settings
from db import Database, DuplicateWatch, WatchLimitReached
from handlers.utils import answer, edit, int_part, send, split_cb
from keyboards import (
    back_home_keyboard,
    branch_keyboard,
    cairo_movie_keyboard,
    cinema_keyboard,
    date_keyboard,
    retry_keyboard,
    support_keyboard,
    watch_created_keyboard,
)
from models import Movie
from timeutil import day_end_iso

from .base import (
    AddWatch,
    _ack,
    _begin_add,
    _branches,
    _multi_provider,
    _provider_names,
    _selected_provider,
    _show_branch_groups,
    _show_watch_limit,
    _window_match,
    router,
)
from .catalog import _all_cinemas_dates, _cairo_movie_catalog, _cairo_note, _dates_from_release
from .payloads import _grouped_snapshot_availability, _show_confirm


@router.callback_query(F.data == "menu:add")
async def add_start(
    callback: CallbackQuery,
    state: FSMContext,
    cache: Any,
    settings: Settings,
    provider: Any,
    providers: Any = None,
) -> None:
    await _ack(callback)
    if len(_provider_names(providers, provider)) <= 1:
        await edit(callback, strings.loading_branches(), back_home_keyboard())
        branches = await _begin_add(state, cache, settings, provider)
        if not branches:
            await edit(callback, strings.no_data(), retry_keyboard("menu:add"))
            return
        await edit(callback, strings.choose_branch(), branch_keyboard(
            branches, show_groups=_show_branch_groups(provider)
        ))
        return
    await state.clear()
    await state.set_state(AddWatch.cinema)
    await state.update_data(search_first=False, pending_query="")
    await edit(
        callback, strings.choose_cinema(), cinema_keyboard(_provider_names(providers, provider))
    )


@router.message(Command("search"))
async def search_cmd(
    message: Message,
    state: FSMContext,
    cache: Any,
    settings: Settings,
    provider: Any,
    providers: Any = None,
) -> None:
    parts = (message.text or "").split(maxsplit=1)
    query = search.clean_query(parts[1]) if len(parts) > 1 else ""
    if len(_provider_names(providers, provider)) <= 1:
        branches = await _begin_add(state, cache, settings, provider, search_first=True)
        if not branches:
            await message.answer(strings.no_data(), reply_markup=retry_keyboard("menu:search"))
            return
        if query:
            await state.update_data(pending_query=query)
        await message.answer(
            strings.search_choose_branch(query),
            reply_markup=branch_keyboard(
                branches, show_groups=_show_branch_groups(provider)
            ),
        )
        return
    await state.clear()
    await state.set_state(AddWatch.cinema)
    await state.update_data(search_first=True, pending_query=query)
    await message.answer(
        strings.choose_cinema(), reply_markup=cinema_keyboard(_provider_names(providers, provider))
    )


@router.message(Command("add"))
async def add_cmd(
    message: Message,
    state: FSMContext,
    cache: Any,
    settings: Settings,
    provider: Any,
    providers: Any = None,
) -> None:
    if len(_provider_names(providers, provider)) <= 1:
        branches = await _begin_add(state, cache, settings, provider)
        if not branches:
            await send(message, strings.no_data(), retry_keyboard("menu:add"))
            return
        await send(
            message,
            strings.choose_branch(),
            branch_keyboard(branches, show_groups=_show_branch_groups(provider)),
        )
        return
    await state.clear()
    await state.set_state(AddWatch.cinema)
    await state.update_data(search_first=False, pending_query="")
    await send(
        message, strings.choose_cinema(), cinema_keyboard(_provider_names(providers, provider))
    )


@router.callback_query(F.data == "menu:search")
async def search_menu(
    callback: CallbackQuery,
    state: FSMContext,
    cache: Any,
    settings: Settings,
    provider: Any,
    providers: Any = None,
) -> None:
    await _ack(callback)
    if len(_provider_names(providers, provider)) <= 1:
        await edit(callback, strings.loading_branches(), back_home_keyboard())
        branches = await _begin_add(state, cache, settings, provider, search_first=True)
        if not branches:
            await edit(callback, strings.no_data(), retry_keyboard("menu:search"))
            return
        await edit(
            callback,
            strings.search_choose_branch(),
            branch_keyboard(branches, show_groups=_show_branch_groups(provider)),
        )
        return
    await state.clear()
    await state.set_state(AddWatch.cinema)
    await state.update_data(search_first=True, pending_query="")
    await edit(
        callback, strings.choose_cinema(), cinema_keyboard(_provider_names(providers, provider))
    )


@router.callback_query(AddWatch.cinema, F.data.startswith("pr:"))
async def cinema_chosen(
    callback: CallbackQuery,
    state: FSMContext,
    cache: Any,
    settings: Settings,
    provider: Any,
    providers: Any = None,
    metadata: Any = None,
) -> None:
    name = split_cb(callback.data, 2)[1]
    if name in {"all", "cairo"}:
        await _all_cinemas_chosen(
            callback,
            state,
            settings,
            provider,
            providers,
            metadata,
            scope="cairo" if name == "cairo" else "all",
        )
        return
    if name not in _provider_names(providers, provider):
        await answer(callback, strings.error_expired(), alert=True)
        return
    selected = _selected_provider(providers, provider, {"provider_name": name})
    await _ack(callback)
    await edit(callback, strings.loading_branches(), back_home_keyboard())
    data = await state.get_data()
    search_first = data.get("search_first", False)
    pending_query = data.get("pending_query", "")
    branches = await _branches(cache, settings, selected)
    if not branches:
        await edit(callback, strings.no_data(), retry_keyboard("menu:add"))
        return
    await state.update_data(
        provider_name=name,
        branches=branches,
        branch_groups=_show_branch_groups(selected),
        all_cinemas=False,
        branch_scope=None,
        supports_seats=getattr(selected, "supports_seats", True),
    )
    await state.set_state(AddWatch.branch)
    text = strings.search_choose_branch(pending_query) if search_first else strings.choose_branch()
    await edit(
        callback,
        text,
        branch_keyboard(branches, back_cb="ab:cinema", show_groups=_show_branch_groups(selected)),
    )


async def _show_cairo_movie_list(
    callback: CallbackQuery,
    state: FSMContext,
    provider: Any,
    providers: Any,
    data: dict[str, Any] | None = None,
    page: int = 0,
) -> None:
    """The Cairo shortcut opens a real movie list instead of a search prompt."""

    await edit(callback, strings.loading_branches(), back_home_keyboard())
    data = data if data is not None else await state.get_data()
    back_cb = data.get("all_cinemas_back") or (
        "ab:cinema" if _multi_provider(providers, provider) else "ab:branch"
    )
    movies, unreachable, complete = await _cairo_movie_catalog(providers, provider)
    await state.set_state(AddWatch.window_movie)
    if not movies:
        await state.update_data(cairo_movies=[], cairo_unreachable=unreachable)
        await edit(
            callback,
            strings.cairo_movies_unavailable(unreachable),
            retry_keyboard("wm_refresh", back_cb),
        )
        return
    await state.update_data(
        cairo_movies=movies,
        cairo_unreachable=unreachable,
        cairo_complete=complete,
        cairo_movies_back=back_cb,
        cairo_page=page,
        window_movie=None,
        window_movie_branches={},
        cairo_note="",
    )
    await edit(
        callback,
        strings.cairo_movie_list(unreachable),
        cairo_movie_keyboard(movies, page, back_cb),
    )


async def _all_cinemas_chosen(
    callback: CallbackQuery,
    state: FSMContext,
    settings: Settings,
    provider: Any,
    providers: Any,
    metadata: Any = None,
    scope: str = "all",
) -> None:
    await _ack(callback)
    data = await state.get_data()
    query = search.clean_query(data.get("pending_query") or "")
    back_cb = "ab:cinema" if _multi_provider(providers, provider) else "ab:branch"
    await state.update_data(all_cinemas=True, branch_scope=scope, all_cinemas_back=back_cb)
    if len(search.normalize(query)) >= 2:
        await _all_cinemas_show_date(callback, state, provider, providers, metadata, scope)
        return
    if scope == "cairo":
        await _show_cairo_movie_list(callback, state, provider, providers, data)
        return
    await state.set_state(AddWatch.window_movie)
    await edit(
        callback, strings.window_movie_prompt(scope), back_home_keyboard()
    )


async def _all_cinemas_show_date(
    callback: CallbackQuery,
    state: FSMContext,
    provider: Any,
    providers: Any,
    metadata: Any = None,
    scope: str = "all",
) -> None:
    await edit(callback, strings.loading_branches(), back_home_keyboard())
    data = await state.get_data()
    cairo = scope == "cairo"
    query = search.clean_query(data.get("pending_query") or "")
    dates = await _all_cinemas_dates(providers, provider, scope)
    dates = await _dates_from_release(dates, query, providers, provider, metadata)
    if not dates:
        await edit(callback, strings.no_dates(), retry_keyboard("menu:add"))
        return
    movie = data.get("window_movie") or {}
    back_cb = data.get("all_cinemas_back", "ab:cinema")
    if cairo and data.get("cairo_movies"):
        back_cb = "wm_back"
    await state.update_data(dates=dates, cairo_dates_back=back_cb)
    await state.set_state(AddWatch.date)
    text = (
        strings.choose_date_cairo_movie(movie.get("name", ""), data.get("cairo_note", ""))
        if movie
        else strings.choose_date_all_cinemas(scope)
    )
    await edit(
        callback,
        text,
        date_keyboard(
            dates,
            back_cb=back_cb,
            show_new_day=cairo,
            new_day_cb="nd:cairo",
        ),
    )


@router.message(AddWatch.window_movie)
async def window_movie_query(
    message: Message, state: FSMContext, provider: Any, providers: Any = None, metadata: Any = None
) -> None:
    title = search.clean_query(message.text or "")
    if len(search.normalize(title)) < 2:
        await send(message, strings.search_too_short(), back_home_keyboard())
        return
    await state.update_data(
        pending_query=title,
        window_movie=None,
        window_movie_branches={},
        cairo_note="",
    )
    data = await state.get_data()
    scope = data.get("branch_scope") or "all"
    cairo = scope == "cairo"
    dates = await _all_cinemas_dates(providers, provider, scope)
    dates = await _dates_from_release(dates, title, providers, provider, metadata)
    if not dates:
        await send(message, strings.no_dates(), retry_keyboard("menu:add"))
        return
    back_cb = (
        "wm_back"
        if cairo and data.get("cairo_movies")
        else data.get("all_cinemas_back", "ab:cinema")
    )
    await state.update_data(dates=dates, cairo_dates_back=back_cb)
    await state.set_state(AddWatch.date)
    await send(
        message,
        strings.choose_date_all_cinemas(scope),
        date_keyboard(
            dates,
            back_cb=back_cb,
            show_new_day=cairo,
            new_day_cb="nd:cairo",
        ),
    )


@router.callback_query(AddWatch.window_movie, F.data.startswith("wm_p:"))
async def cairo_movies_page(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    movies = data.get("cairo_movies") or []
    page = int_part(callback.data, 1, 2) or 0
    await edit(
        callback,
        strings.cairo_movie_list(data.get("cairo_unreachable") or []),
        cairo_movie_keyboard(
            movies, page, data.get("cairo_movies_back", "ab:branch")
        ),
    )
    await answer(callback)


@router.callback_query(AddWatch.window_movie, F.data == "wm_refresh")
async def cairo_movies_refresh(
    callback: CallbackQuery,
    state: FSMContext,
    provider: Any,
    providers: Any = None,
) -> None:
    await answer(callback)
    await _show_cairo_movie_list(callback, state, provider, providers)


@router.callback_query(AddWatch.window_movie, F.data.startswith("wm:"))
async def cairo_movie_chosen(
    callback: CallbackQuery,
    state: FSMContext,
    provider: Any,
    providers: Any = None,
    metadata: Any = None,
) -> None:
    await _ack(callback)
    data = await state.get_data()
    movies = data.get("cairo_movies") or []
    index = int_part(callback.data, 1, 2) or 0
    if not (0 <= index < len(movies)):
        await answer(callback, strings.error_expired(), alert=True)
        return
    item = movies[index]
    movie = dict(item.get("movie") or {})
    if not movie:
        await answer(callback, strings.error_expired(), alert=True)
        return
    await state.update_data(
        window_movie=movie,
        window_movie_branches=item.get("by_branch") or {},
        movie_name=movie.get("name", ""),
        pending_query=movie.get("name", ""),
        cairo_note=_cairo_note(
            item,
            data.get("cairo_unreachable") or [],
            bool(data.get("cairo_complete", True)),
        ),
    )
    await _all_cinemas_show_date(
        callback, state, provider, providers, metadata, "cairo"
    )


@router.callback_query(AddWatch.date, F.data == "wm_back")
@router.callback_query(AddWatch.window_movie, F.data == "wm_back")
async def cairo_movies_back(
    callback: CallbackQuery,
    state: FSMContext,
    provider: Any,
    providers: Any = None,
) -> None:
    await answer(callback)
    data = await state.get_data()
    movies = data.get("cairo_movies") or []
    if not movies:
        await _show_cairo_movie_list(callback, state, provider, providers, data)
        return
    page = int(data.get("cairo_page") or 0)
    await state.set_state(AddWatch.window_movie)
    await edit(
        callback,
        strings.cairo_movie_list(data.get("cairo_unreachable") or []),
        cairo_movie_keyboard(
            movies, page, data.get("cairo_movies_back", "ab:branch")
        ),
    )


@router.callback_query(AddWatch.window, F.data.in_({"win:morning", "win:evening"}))
async def window_chosen(
    callback: CallbackQuery, state: FSMContext, settings: Settings
) -> None:
    window = split_cb(callback.data, 2)[1]
    if window not in {"morning", "evening"}:
        await answer(callback, strings.error_expired(), alert=True)
        return
    await state.update_data(window=window, follow_all=False)
    await _show_confirm(callback, state, settings)
    await answer(callback)


@router.callback_query(AddWatch.window, F.data == "win:follow")
async def follow_chosen(callback: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    """Watch every show of this movie in every cinema, on every date."""

    await _ack(callback)
    await state.update_data(window=None, follow_all=True)
    await _show_confirm(callback, state, settings)
    await answer(callback)


@router.callback_query(AddWatch.window, F.data == "add:confirm_window")
async def confirm_window_watch(
    callback: CallbackQuery, state: FSMContext, db: Database, settings: Settings
) -> None:
    await _ack(callback)
    data = await state.get_data()
    window = data.get("window")
    date = data.get("date", "")
    movie_name = data.get("movie_name", data.get("pending_query", ""))
    user = await db.get_or_create_user(callback.from_user.id, watch_limit=settings.free_watch_limit)
    group_id = secrets.token_urlsafe(16)
    entries: list[dict[str, Any]] = []
    for br in data.get("window_branches", []):
        shows = [s for s in br["showtimes"] if _window_match(s, window, settings.morning_end_hour)]
        if not shows:
            continue
        entries.append(
            {
                "provider": br["provider"],
                "branch_id": br["branch_id"],
                "branch_name": br["branch_name"],
                "date": date,
                "movie_id": br["movie_id"],
                "movie_name": br["movie_name"],
                # A sentinel that keeps morning/evening distinct in the UNIQUE
                # index (showtime is ignored by the movie-scope renderer).
                "showtime": window,
                "hall_type": "*",
                "scope": "movie",
                "group_id": group_id,
                "group_scope": data.get("branch_scope") or "all",
                "time_window": window,
                "expires_at": day_end_iso(date, settings.timezone),
            }
        )
    if not entries:
        await edit(callback, strings.no_showtimes_window(movie_name, date), back_home_keyboard())
        await state.clear()
        return
    try:
        ids = await db.add_watch_group(int(user["id"]), int(user["watch_limit"]), entries)
    except WatchLimitReached:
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
        return
    except DuplicateWatch:
        await edit(callback, strings.duplicate_watch())
        await state.clear()
        return
    await state.clear()
    text = strings.watch_created_window(
        movie_name,
        date,
        window,
        len(entries),
        settings.morning_end_hour,
        data.get("branch_scope"),
    )
    if data.get("cairo_note"):
        text = f"{text}\n\n{data['cairo_note']}"
    availability = _grouped_snapshot_availability(
        data.get("window_branches", []),
        scope="movie",
        date=date,
        settings=settings,
        window=str(window or "evening"),
        selected_format=data.get("format"),
    )
    text = f"{text}\n\n{availability.text}"
    await edit(
        callback,
        text,
        watch_created_keyboard(
            ids[0],
            sessions=list(availability.sessions),
            link=availability.link,
            link_label=availability.link_label,
        ),
    )


@router.callback_query(AddWatch.window, F.data == "add:confirm_follow")
async def confirm_follow_watch(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
    provider: Any,
    providers: Any = None,
) -> None:
    """Create one all-dates watch per branch, sharing a single group."""

    await _ack(callback)
    data = await state.get_data()
    branches = data.get("window_branches", [])
    movie_name = data.get("movie_name", data.get("pending_query", ""))
    if not branches:
        await edit(callback, strings.no_data(), back_home_keyboard())
        await state.clear()
        return
    user = await db.get_or_create_user(
        callback.from_user.id, watch_limit=settings.free_watch_limit
    )
    details: dict[str, Any] = {}
    first = branches[0]
    selected = _selected_provider(
        providers, provider, {"provider_name": first.get("provider")}
    )
    if hasattr(selected, "get_movie_details"):
        try:
            base = Movie(
                id=str(first.get("movie_id") or ""),
                name=str(first.get("movie_name") or movie_name),
                slug=str(first.get("movie_id") or ""),
                provider=str(first.get("provider") or ""),
            )
            details = (await selected.get_movie_details(base)).__dict__
        except Exception:
            details = {}
    group_id = secrets.token_urlsafe(16)
    entries: list[dict[str, Any]] = [
        {
            "provider": br["provider"],
            "branch_id": br["branch_id"],
            "branch_name": br["branch_name"],
            "date": "*",
            "movie_id": br["movie_id"],
            "movie_name": br["movie_name"],
            "showtime": "*",
            "hall_type": "*",
            "scope": "movie_all_dates",
            "alert_mode": "all",
            "group_id": group_id,
            "group_scope": data.get("branch_scope") or "all",
            "follow_all": 1,
            "poster_url": details.get("poster_url"),
            "duration_minutes": details.get("duration_minutes"),
            "rating": details.get("rating"),
            "language": details.get("language"),
            "synopsis": details.get("synopsis"),
            "trailer_url": details.get("trailer_url"),
            "imax_status": details.get("imax_status"),
        }
        for br in branches
    ]
    try:
        ids = await db.add_watch_group(
            int(user["id"]), int(user["watch_limit"]), entries
        )
    except WatchLimitReached:
        await _show_watch_limit(callback, state, user, settings)
        return
    except DuplicateWatch:
        await edit(callback, strings.duplicate_watch())
        await state.clear()
        return
    await state.clear()
    cinemas = len({br.get("provider") for br in branches})
    text = strings.watch_created_follow(
        movie_name, len(entries), cinemas, data.get("branch_scope")
    )
    if data.get("cairo_note"):
        text = f"{text}\n\n{data['cairo_note']}"
    availability = _grouped_snapshot_availability(
        data.get("window_branches", []),
        scope="movie_all_dates",
        date=data.get("date", ""),
        settings=settings,
        selected_format=data.get("format"),
    )
    text = f"{text}\n\n{availability.text}"
    await edit(
        callback,
        text,
        watch_created_keyboard(
            ids[0],
            sessions=list(availability.sessions),
            link=availability.link,
            link_label=availability.link_label,
        ),
    )
