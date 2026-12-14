"""The guided add-watch flow plus watch list/detail management."""

from __future__ import annotations

import asyncio
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

import freshness
import i18n
import search
import strings
from branch_scopes import CAIRO_BRANCH_IDS, branch_in_scope
from cache import branches_key, dates_key, movies_key, showtimes_key
from config import Settings
from db import Database, DuplicateWatch, WatchLimitReached
from handlers.settings import ALL_EVENT_TYPES
from handlers.utils import answer, edit, int_part, loading, send, split_cb
from keyboards import (
    WATCH_PAGE_SIZE,
    back_home_keyboard,
    branch_keyboard,
    cairo_movie_keyboard,
    cinema_keyboard,
    confirm_cairo_new_day_keyboard,
    confirm_follow_keyboard,
    confirm_keyboard,
    confirm_new_day_keyboard,
    confirm_window_keyboard,
    date_keyboard,
    discovery_started_keyboard,
    movie_info_keyboard,
    movie_keyboard,
    retry_keyboard,
    search_keyboard,
    search_results_keyboard,
    seat_choice_keyboard,
    showtime_keyboard,
    suggestion_keyboard,
    support_keyboard,
    watch_created_keyboard,
    watch_delete_confirm_keyboard,
    watch_detail_keyboard,
    watch_modes_keyboard,
    watch_seat_choice_keyboard,
    watches_clear_confirm_keyboard,
    watches_keyboard,
    window_keyboard,
)
from links import branch_showtimes_url
from metadata import display_language
from models import SOLD_OUT, Branch, Movie, Showtime, TargetKey, format_key
from providers.base import provider_supports_seat_counts, provider_supports_seats
from scheduler import Scheduler, expected_opening_for
from timeutil import day_end_iso, expiry_iso, resolve_timezone, today_iso
from ui.theme import DIVIDER
from watcher import MODE_NEW_DATE, VALID_MODES

router = Router(name="watches")


class AddWatch(StatesGroup):
    cinema = State()
    branch = State()
    date = State()
    movie = State()
    search = State()
    showtime = State()
    seats = State()
    seats_custom = State()
    window_movie = State()
    window = State()


class EditSeats(StatesGroup):
    custom = State()


SEAT_MIN = 1
SEAT_MAX = 10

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


async def _all_cinemas_dates(
    providers: Any, provider: Any, scope: str | None = None
) -> list[str]:
    """Union of every in-scope branch's bookable dates."""

    dates: set[str] = set()
    for name in _provider_names(providers, provider):
        selected = _selected_provider(providers, provider, {"provider_name": name})
        try:
            branches = await selected.get_branches()
        except Exception:
            continue
        for branch in branches:
            if not branch_in_scope(getattr(branch, "provider", None) or name, branch.id, scope):
                continue
            try:
                dates.update(await selected.get_dates(branch.id))
            except Exception:
                continue
    return sorted(dates)


async def _coming_soon_release(
    query: str, providers: Any, provider: Any, metadata: Any = None
) -> str | None:
    """First screening day of the coming-soon title a search would match.

    The date strip starts at "today", but a title that is not out yet has no
    sessions before its release, so the picker must start there instead.  The
    matching is the same fuzzy rank the movie search uses, with the TMDB
    Arabic-title bridge on top, so ``dune`` and ``ديون`` both resolve.
    """

    query = search.clean_query(query)
    if not query or len(search.normalize(query)) < 2:
        return None
    releases: list[dict[str, Any]] = []
    for name in _provider_names(providers, provider):
        selected = _selected_provider(providers, provider, {"provider_name": name})
        try:
            movies = await selected.get_coming_soon()
        except Exception:
            continue
        for movie in movies:
            release = getattr(movie, "release_date", None)
            if not release or not movie.name:
                continue
            releases.append(
                {
                    "id": f"{name}:{movie.slug or movie.name}",
                    "name": movie.name,
                    "release_date": release,
                }
            )
    if not releases:
        return None
    key = lambda movie: movie["name"]  # noqa: E731 - tiny local helper
    matched = [hit.item for hit in search.rank(query, releases, key=key, limit=1)]
    if not matched and metadata is not None and _ARABIC_RE.search(query):
        matched = await _arabic_alias_matches(query, releases, metadata)
    if not matched:
        return None
    return str(matched[0].get("release_date") or "") or None


async def _dates_from_release(
    dates: list[str], query: str, providers: Any, provider: Any, metadata: Any = None
) -> list[str]:
    """Drop the days before a coming-soon title's first screening day."""

    release = await _coming_soon_release(query, providers, provider, metadata)
    if not release:
        return dates
    return [day for day in dates if day >= release]


async def _collect_window_showtimes(
    providers: Any, provider: Any, date: str, query: str, scope: str | None = None
) -> list[dict[str, Any]]:
    """Fetch the matching movie's showtimes on ``date`` across in-scope branches."""

    results: list[dict[str, Any]] = []
    for name in _provider_names(providers, provider):
        selected = _selected_provider(providers, provider, {"provider_name": name})
        try:
            branches = await selected.get_branches()
        except Exception:
            continue
        for branch in branches:
            if not branch_in_scope(getattr(branch, "provider", None) or name, branch.id, scope):
                continue
            try:
                movies = await selected.get_movies(branch.id, date)
            except Exception:
                continue
            if not movies:
                continue
            by_name = {movie.name: movie for movie in movies if movie.name}
            hits = search.rank(query, sorted(by_name))
            if not hits:
                continue
            best_name = hits[0].item
            movie = by_name[best_name]
            try:
                # Per-movie providers need the id; branch/day providers filter
                # by it too, so one shape works everywhere.
                shows = await selected.get_showtimes(branch.id, date, movie_id=movie.id)
            except Exception:
                continue
            movie_shows = [
                show for show in shows if show.movie_id == movie.id or show.movie_name == best_name
            ]
            if not movie_shows:
                continue
            results.append(
                {
                    "branch_id": branch.id,
                    "branch_name": branch.name,
                    "provider": name,
                    "movie_id": movie.id,
                    "movie_name": best_name,
                    "showtimes": movie_shows,
                }
            )
    return results


def _movie_payload(movie: Any) -> dict[str, Any]:
    """Normalise a provider movie to the dict shape stored in the FSM."""

    return dict(movie) if isinstance(movie, dict) else dict(movie.__dict__)


async def _scoped_branch_entries(
    providers: Any, provider: Any, scope: str
) -> list[tuple[str, Any, Any]]:
    """In-scope branches in a stable Cairo-first order."""

    entries: list[tuple[str, Any, Any]] = []
    for name in _provider_names(providers, provider):
        selected = _selected_provider(providers, provider, {"provider_name": name})
        try:
            branches = await selected.get_branches()
        except Exception:
            continue
        for branch in branches:
            provider_name = getattr(branch, "provider", None) or name
            if branch_in_scope(provider_name, branch.id, scope):
                entries.append((name, selected, branch))
    if scope == "cairo":
        order = {branch_id: index for index, branch_id in enumerate(CAIRO_BRANCH_IDS)}
        entries.sort(key=lambda item: order.get(item[2].id, len(order)))
    return entries


async def _cairo_movie_catalog(
    providers: Any, provider: Any
) -> tuple[list[dict[str, Any]], list[str], bool]:
    """Every movie listed in the Cairo pair, deduplicated across branches.

    Returns ``(movies, unreachable_labels, complete)``.  ``complete`` is false
    when at least one Cairo branch could not be read, so the UI never claims a
    film is "only in one branch" just because the other branch was down.
    """

    entries = await _scoped_branch_entries(providers, provider, "cairo")
    catalog: dict[str, dict[str, Any]] = {}
    unreachable: list[str] = []
    reachable = 0
    for name, selected, branch in entries:
        provider_name = getattr(branch, "provider", None) or name
        label = strings.branch_short_name(
            provider_name, branch.id, str(getattr(branch, "name", "") or branch.id)
        )
        try:
            dates = await selected.get_dates(branch.id)
        except Exception:
            dates = []
        if not dates:
            unreachable.append(label)
            continue
        try:
            movies = await selected.get_branch_movies(branch.id)
        except Exception:
            unreachable.append(label)
            continue
        reachable += 1
        branch_key = f"{provider_name}:{branch.id}"
        for movie in movies or []:
            payload = _movie_payload(movie)
            title = str(payload.get("name") or "")
            key = search.normalize(title) or str(payload.get("id") or "")
            if not key:
                continue
            item = catalog.setdefault(
                key,
                {
                    "movie": payload,
                    "branch_keys": [],
                    "branch_names": [],
                    "by_branch": {},
                },
            )
            if branch_key in item["by_branch"]:
                continue
            item["branch_keys"].append(branch_key)
            item["branch_names"].append(label)
            item["by_branch"][branch_key] = payload
    complete = bool(entries) and reachable == len(entries) and not unreachable
    movies = sorted(
        catalog.values(), key=lambda item: search.normalize(str(item["movie"].get("name") or ""))
    )
    for item in movies:
        tag = strings.cairo_movie_tag(item["branch_names"], complete)
        name = str(item["movie"].get("name") or "")
        label = f"{name} · {tag}" if tag else name
        # Telegram rejects button labels over 64 characters.
        item["button_label"] = label if len(label) <= 60 else label[:59] + "…"
    return movies, unreachable, complete


async def _collect_movie_showtimes(
    providers: Any,
    provider: Any,
    date: str,
    movie: dict[str, Any],
    scope: str | None = None,
) -> list[dict[str, Any]]:
    """Exact-movie showtimes across the scoped branches (no fuzzy search)."""

    movie_id = str(movie.get("id") or "")
    movie_name = search.normalize(str(movie.get("name") or ""))
    results: list[dict[str, Any]] = []
    for name, selected, branch in await _scoped_branch_entries(providers, provider, scope or "all"):
        try:
            movies = await selected.get_movies(branch.id, date)
        except Exception:
            continue
        local = next(
            (
                candidate
                for candidate in movies or []
                if (movie_id and str(candidate.id) == movie_id)
                or (
                    movie_name
                    and search.normalize(str(candidate.name or "")) == movie_name
                )
            ),
            None,
        )
        if local is None:
            continue
        try:
            shows = await selected.get_showtimes(branch.id, date, movie_id=local.id)
        except Exception:
            continue
        movie_shows = [
            show
            for show in shows
            if show.movie_id == local.id or show.movie_name == local.name
        ]
        if not movie_shows:
            continue
        results.append(
            {
                "branch_id": branch.id,
                "branch_name": strings.branch_name(
                    getattr(branch, "provider", None) or name,
                    branch.id,
                    str(getattr(branch, "name", "") or branch.id),
                ),
                "provider": name,
                "movie_id": local.id,
                "movie_name": local.name,
                "showtimes": movie_shows,
            }
        )
    return results


def _cairo_note(
    item: dict[str, Any], unreachable: list[str], complete: bool
) -> str:
    return strings.cairo_availability(item.get("branch_names") or [], complete, unreachable)


async def _resolve_cairo_movie(
    providers: Any, provider: Any, data: dict[str, Any]
) -> tuple[dict[str, Any], str] | None:
    """Resolve a typed query to the exact Cairo listing used by new-day watches."""

    query = search.clean_query(data.get("pending_query") or data.get("movie_name") or "")
    if len(search.normalize(query)) < 2:
        return None
    catalog = data.get("cairo_movies")
    if catalog:
        movies = [item["movie"] for item in catalog]
        hits = search.rank(query, movies, key=lambda movie: movie.get("name", ""), limit=1, min_score=0.9)
        if not hits:
            return None
        chosen = next(
            item for item in catalog if item["movie"].get("id") == hits[0].item.get("id")
        )
        return chosen["movie"], _cairo_note(
            chosen, data.get("cairo_unreachable") or [], bool(data.get("cairo_complete", True))
        )
    movies, unreachable, complete = await _cairo_movie_catalog(providers, provider)
    flat = [item["movie"] for item in movies]
    hits = search.rank(query, flat, key=lambda movie: movie.get("name", ""), limit=1, min_score=0.9)
    if not hits:
        return None
    chosen = next(
        item for item in movies if item["movie"].get("id") == hits[0].item.get("id")
    )
    return chosen["movie"], _cairo_note(chosen, unreachable, complete)


def _parse_branch_suffix(
    suffix: str, providers: Any, provider: Any, settings: Settings
) -> tuple[str, str]:
    """Split ``?start=b<provider>_<branch>``; legacy ``b<branch>`` defaults to VOX."""

    known = _provider_names(providers, provider)
    for name in known:
        prefix = f"{name}_"
        if suffix.startswith(prefix):
            return name, suffix[len(prefix) :]
    return getattr(provider, "name", None) or settings.provider, suffix


def _has_imax(showtimes: list[Showtime]) -> bool:
    return any(format_key(showtime.hall_type) == "IMAX" for showtime in showtimes)


def _imax_extra(movie: dict[str, Any]) -> str:
    return strings.imax_line(movie.get("imax_status"))


async def _imax_status(
    db: Database, imax: Any, movie: dict[str, Any], showtimes: list[Showtime]
) -> str | None:
    """Resolve the IMAX indicator only when the film has an IMAX screening."""

    if not _has_imax(showtimes):
        return None
    if movie.get("imax_status"):
        return str(movie["imax_status"])
    movie_id = str(movie.get("id") or "")
    if movie_id:
        override = await db.get_imax_override(movie_id)
        if override:
            return override
    if imax is None:
        return None
    try:
        return await imax.lookup(movie.get("name", ""))
    except Exception:
        return None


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
        seat_counts=getattr(provider, "seat_counts", True),
    )
    return branches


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
        seat_counts=getattr(selected, "seat_counts", True),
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
    data = await state.get_data()
    await state.update_data(window=window, follow_all=False)
    await _show_seat_picker(callback, state, data, settings)
    await answer(callback)


@router.callback_query(AddWatch.window, F.data == "win:follow")
async def follow_chosen(callback: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    """Watch every show of this movie in every cinema, on every date."""

    await _ack(callback)
    data = await state.get_data()
    await state.update_data(window=None, follow_all=True)
    await _show_seat_picker(callback, state, data, settings)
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
    required_seats = _required_seats(data.get("required_seats")) or 1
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
                "required_seats": required_seats,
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
        required_seats=required_seats,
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
            offer_discovery=await _offer_discovery(db, user),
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
    required_seats = _required_seats(data.get("required_seats")) or 1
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
            "required_seats": required_seats,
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
        required_seats=required_seats,
        settings=settings,
        selected_format=data.get("format"),
    )
    text = f"{text}\n\n{availability.text}"
    await edit(
        callback,
        text,
        watch_created_keyboard(
            ids[0],
            offer_discovery=await _offer_discovery(db, user),
            sessions=list(availability.sessions),
            link=availability.link,
            link_label=availability.link_label,
        ),
    )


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
                required_seats=entry.get("required_seats", 1),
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
            required_seats=int(entry.get("required_seats", 1)),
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
                "required_seats": 1,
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
        watch_created_keyboard(
            ids[0], offer_discovery=await _offer_discovery(db, user)
        ),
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
    supports_seat_counts = any(
        provider_supports_seat_counts(br["provider"]) for br in grouped
    )
    await state.update_data(
        date=chosen,
        movie_name=movie_name,
        window_branches=grouped,
        new_day=False,
        follow_all=False,
        supports_seats=supports_seats,
        seat_counts=supports_seat_counts,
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
    # The day the user picked may never have been fetched before (discovery
    # only reads the default day).  Fetch it once, on demand, through the
    # shared rate-limited client, then cache it like any other page.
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


async def _arabic_alias_matches(
    query: str, movies: list[dict[str, Any]], metadata: Any
) -> list[dict[str, Any]]:
    """Provider movies whose English title is behind an Arabic query.

    TMDB returns the original English title for the Arabic search; we rank
    those titles against the real listing instead of trusting the first TMDB
    hit, so a loose translation simply produces no match.
    """

    try:
        aliases = await metadata.aliases(query)
    except Exception:
        return []
    if not aliases:
        return []
    key = lambda movie: movie.get("name", "")  # noqa: E731 - tiny local helper
    matched: set[str] = set()
    for alias in aliases:
        for hit in search.rank(alias, movies, key=key, limit=20):
            matched.add(str(hit.item.get("id") or hit.item.get("name") or ""))
    if not matched:
        return []
    return [movie for movie in movies if str(movie.get("id") or movie.get("name") or "") in matched]


async def _search_movies(query: str, state: FSMContext, metadata: Any = None) -> tuple[str, Any]:
    """Search the current day's movies and return the reply text and keyboard."""

    query = search.clean_query(query)
    data = await state.get_data()
    movies = data.get("movies", [])
    if len(search.normalize(query)) < 2:
        return strings.search_too_short(), search_keyboard()

    key = lambda movie: movie.get("name", "")  # noqa: E731 - tiny local helper
    hits = search.rank(query, movies, key=key, limit=20)
    view = [hit.item for hit in hits]
    if metadata is not None and _ARABIC_RE.search(query):
        for movie in await _arabic_alias_matches(query, movies, metadata):
            if movie not in view:
                view.append(movie)
    if view:
        await state.update_data(
            movie_view=view,
            search_query=query,
            movies_total=len(movies),
            pending_query="",
        )
        await state.set_state(AddWatch.movie)
        return (
            strings.search_results(query, len(view), len(movies)),
            search_results_keyboard(view),
        )

    suggestions = search.suggest(query, movies, key=key, limit=3)
    items = [hit.item for hit in suggestions]
    names = [item.get("name", "") for item in items]
    await state.update_data(
        movie_view=items or None,
        search_query=query,
        movies_total=len(movies),
        pending_query="",
    )
    if items:
        await state.set_state(AddWatch.movie)
        return strings.search_no_results(query, names), suggestion_keyboard(items)
    # Keep the current state so the user can simply type another query.
    return strings.search_no_results(query), search_keyboard()


async def _localized_movie(metadata: Any, title: str) -> Any:
    """Localised TMDB metadata for the current interface language, if any.

    English keeps the provider copy (and avoids a TMDB call); Arabic asks for
    the Arabic title and overview and silently falls back on failure.
    """

    language = display_language(i18n.get_language())
    if metadata is None or not language or not title:
        return None
    try:
        movie = await metadata.localize(title, language=language)
    except Exception:
        return None
    return movie


async def _search_and_reply(message: Message, state: FSMContext, metadata: Any = None) -> None:
    text, keyboard = await _search_movies((message.text or "").strip(), state, metadata)
    await message.answer(text, reply_markup=keyboard)


@router.message(AddWatch.search)
async def movie_search_query(message: Message, state: FSMContext, metadata: Any = None) -> None:
    await _search_and_reply(message, state, metadata)


@router.message(AddWatch.movie)
async def movie_list_text_search(message: Message, state: FSMContext, metadata: Any = None) -> None:
    """Typing a name on the movie list is treated as a search, no button needed."""

    await _search_and_reply(message, state, metadata)


@router.callback_query(AddWatch.movie, F.data.startswith("mv:"))
async def movie_chosen(
    callback: CallbackQuery,
    state: FSMContext,
    cache: Any,
    settings: Settings,
    provider: Any,
    db: Database,
    imax: Any = None,
    providers: Any = None,
) -> None:
    await _ack(callback)
    data = await state.get_data()
    provider = _selected_provider(providers, provider, data)
    view = data.get("movie_view")
    movies = view if view is not None else data.get("movies", [])
    branch = data.get("branch", {})
    date = data.get("date", "")
    index = int_part(callback.data, 1, 2) or 0
    if not (0 <= index < len(movies)):
        await answer(callback, strings.error_expired(), alert=True)
        return
    movie = movies[index]
    provider_name = getattr(provider, "name", None) or settings.provider
    if data.get("new_day"):
        # The new-day flow deliberately skips showtimes: the watch is about
        # the next date that appears, not the screenings already on sale.
        await state.update_data(
            movie=dict(movie),
            showtimes=[],
            showtime={},
            format=None,
            scope="movie_all_dates",
            date_count=len(data.get("dates", [])),
            required_seats=1,
        )
        await _show_confirm(callback, state, settings)
        return
    showtimes = list(await provider.get_showtimes(branch["id"], date, movie_id=movie["id"]))
    if not showtimes:
        raw = await _cached(
            cache,
            showtimes_key(provider_name, branch["id"], date),
            settings.cache_showtimes_ttl,
        )
        fallback = [Showtime.from_dict(item) for item in (raw or [])]
        showtimes = [s for s in fallback if s.movie_id == movie["id"]]
    showtimes.sort(key=lambda s: (s.time, s.hall_type))
    if not showtimes:
        await edit(
            callback,
            strings.no_showtimes(),
            retry_keyboard(f"mv:{index}", "mv_all"),
        )
        return
    movie = dict(movie)
    if hasattr(provider, "get_movie_poster"):
        try:
            poster_movie = Movie(**{name: movie.get(name) for name in Movie.__dataclass_fields__})
            poster = await provider.get_movie_poster(poster_movie)
        except Exception:
            poster = None
        movie["poster_url"] = poster
    status = await _imax_status(db, imax, movie, showtimes) if provider_name == "vox" else None
    if status:
        movie["imax_status"] = status
    await state.update_data(
        movie=movie,
        showtimes=[s.to_dict() for s in showtimes],
        format=None,
    )
    await state.set_state(AddWatch.showtime)
    await edit(
        callback,
        strings.choose_showtime(
            movie["name"], date, extra=strings.imax_line(movie.get("imax_status"))
        ),
        showtime_keyboard(
            showtimes,
            formats=_format_counts(showtimes),
            date_count=len(data.get("dates", [])),
        ),
    )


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


def _required_seats(value: Any) -> int | None:
    """Parse a seat count from a button or typed message, enforcing 1–10."""

    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if SEAT_MIN <= number <= SEAT_MAX else None


def _seat_context(data: dict[str, Any]) -> str:
    movie = (data.get("movie") or {}).get("name") or data.get("movie_name")
    return str(movie or data.get("pending_query") or "")


def _confirm_payload(
    data: dict[str, Any], settings: Settings, required_seats: int
) -> tuple[str, Any]:
    """Rebuild the confirmation screen from the stored flow data."""

    supports_seats = bool(data.get("supports_seats", True))
    supports_seat_counts = bool(data.get("seat_counts", True))
    branch = data.get("branch", {})
    movie = data.get("movie", {})
    seat_note = strings.seat_data_note(
        data.get("provider_name") or branch.get("provider")
    )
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
        seat_note = ""
        # Some branches publish live counts and some publish none; the
        # confirmation must not promise a count for every cinema.
        if (
            supports_seats
            and supports_seat_counts
            and any(
                not provider_supports_seat_counts(br.get("provider"))
                for br in branches
            )
        ):
            seat_note = strings.seat_data_note("all")
        text = strings.confirm_follow_all(
            movie_name,
            len(branches),
            cinemas,
            required_seats,
            supports_seats=supports_seats,
            supports_seat_counts=supports_seat_counts,
            seat_note=seat_note,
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
            required_seats,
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
            required_seats,
            supports_seats=supports_seats,
            supports_seat_counts=supports_seat_counts,
            seat_note=seat_note,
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
            required_seats,
            supports_seats=supports_seats,
            supports_seat_counts=supports_seat_counts,
            seat_note=seat_note,
        )
    else:
        text = strings.confirm_watch(
            branch.get("name", ""),
            date,
            movie.get("name", ""),
            showtime.get("time", ""),
            showtime.get("hall_type", ""),
            showtime.get("status", ""),
            required_seats,
            supports_seats=supports_seats,
            supports_seat_counts=supports_seat_counts,
            seat_note=seat_note,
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


def _usable_sessions(shows: list[Showtime], required_seats: int) -> list[Showtime]:
    """Sessions that can be opened and have enough seats for this watch.

    A sold-out show never gets a button, and neither does a session with a
    real count below the number the user asked for.  An unknown count stays
    eligible because the cinema simply does not publish one.
    """

    required = max(1, int(required_seats or 1))
    usable: list[Showtime] = []
    for show in shows:
        if show.status == SOLD_OUT or not show.booking_url:
            continue
        if show.seats_available is not None and int(show.seats_available) < required:
            continue
        usable.append(show)
    return usable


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
    required_seats: int,
    supports_seats: bool,
    supports_seat_counts: bool,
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
        required_seats=required_seats,
        scope=scope,
        supports_seats=supports_seats,
        supports_seat_counts=supports_seat_counts,
        date=date,
    )
    buttons: list[tuple[str, str]] = []
    if allow_buttons:
        for show in _usable_sessions(shows, required_seats):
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
    selected: Any, data: dict[str, Any], required_seats: int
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
                    required_seats=required_seats,
                    scope="showtime",
                    supports_seats=getattr(selected, "supports_seats", True),
                    supports_seat_counts=getattr(selected, "seat_counts", True),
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
        required_seats=required_seats,
        supports_seats=getattr(selected, "supports_seats", True),
        supports_seat_counts=getattr(selected, "seat_counts", True),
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
    required_seats: int,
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
    supports_seat_counts = any(
        provider_supports_seat_counts(branch.get("provider")) for branch in branches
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
            for show in _usable_sessions(shows, required_seats)
        )
    if not groups:
        return CurrentAvailability(strings.availability_empty(date))
    return CurrentAvailability(
        strings.availability_grouped(
            groups,
            date=date,
            required_seats=required_seats,
            scope=scope,
            supports_seats=supports_seats,
            supports_seat_counts=supports_seat_counts,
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
        required_seats=int(watch.get("required_seats") or 1),
        supports_seats=provider_supports_seats(provider_name),
        supports_seat_counts=provider_supports_seat_counts(provider_name),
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
    required_seats = max(
        (int(row.get("required_seats") or 1) for row in rows), default=1
    )
    groups: list[tuple[str, list[tuple[str, str, str, int | None]]]] = []
    buttons: list[tuple[str, str]] = []
    reachable = 0
    supports_seats = False
    supports_seat_counts = False
    for row, shows in results:
        provider_name = str(row.get("provider") or "")
        supports_seats = supports_seats or provider_supports_seats(provider_name)
        supports_seat_counts = (
            supports_seat_counts or provider_supports_seat_counts(provider_name)
        )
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
                for show in _usable_sessions(filtered, required_seats)
            )
    if reachable == 0:
        return CurrentAvailability(strings.availability_unavailable(day))
    if not groups:
        return CurrentAvailability(strings.availability_empty(day))
    return CurrentAvailability(
        strings.availability_grouped(
            groups,
            date=day,
            required_seats=required_seats,
            scope="movie_all_dates",
            supports_seats=supports_seats,
            supports_seat_counts=supports_seat_counts,
        ),
        sessions=tuple(buttons[:MAX_AVAILABILITY_BUTTONS]),
    )


async def _show_seat_picker(
    callback: CallbackQuery,
    state: FSMContext,
    data: dict[str, Any],
    settings: Settings,
) -> None:
    if not data.get("supports_seats", True) or not data.get("seat_counts", True):
        # This cinema has no seat data, or only a sold-out flag.  Go straight
        # to confirmation instead of showing a threshold that cannot be used.
        await _show_confirm(callback, state, settings)
        return
    await state.set_state(AddWatch.seats)
    await edit(
        callback,
        strings.choose_seats(_seat_context(data)),
        seat_choice_keyboard(),
    )


async def _show_confirm(callback: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    data = await state.get_data()
    seats = _required_seats(data.get("required_seats")) or 1
    await state.set_state(
        AddWatch.window
        if data.get("window") or data.get("follow_all")
        else AddWatch.showtime
    )
    text, keyboard = _confirm_payload(data, settings, seats)
    poster = _confirm_poster(data)
    await edit(
        callback,
        strings.truncate(text, 1000) if poster else text,
        keyboard,
        photo_url=poster,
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
    data = await state.get_data()
    await _show_seat_picker(callback, state, data, settings)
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
    data = await state.get_data()
    await _show_seat_picker(callback, state, data, settings)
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
    data = await state.get_data()
    await _show_seat_picker(callback, state, data, settings)
    await answer(callback)


@router.callback_query(AddWatch.seats, F.data.startswith("add:seats:"))
async def seats_chosen(callback: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    seats = _required_seats(int_part(callback.data, 2, 3))
    if seats is None:
        await answer(callback, strings.seats_custom_invalid(), alert=True)
        return
    await state.update_data(required_seats=seats)
    await _show_confirm(callback, state, settings)
    await answer(callback)


@router.callback_query(AddWatch.seats, F.data == "add:seats_custom")
async def seats_custom_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddWatch.seats_custom)
    await edit(callback, strings.seats_custom_prompt(), back_home_keyboard())
    await answer(callback)


@router.message(AddWatch.seats_custom)
async def seats_custom_value(message: Message, state: FSMContext, settings: Settings) -> None:
    seats = _required_seats(message.text)
    if seats is None:
        await send(message, strings.seats_custom_invalid())
        return
    await state.update_data(required_seats=seats)
    data = await state.get_data()
    await state.set_state(
        AddWatch.window
        if data.get("window") or data.get("follow_all")
        else AddWatch.showtime
    )
    text, keyboard = _confirm_payload(data, settings, seats)
    poster = _confirm_poster(data)
    await send(
        message,
        strings.truncate(text, 1000) if poster else text,
        keyboard,
        photo_url=poster,
    )


@router.callback_query(F.data.startswith("add:seats"))
async def seats_expired(callback: CallbackQuery) -> None:
    await answer(callback, strings.error_expired(), alert=True)


async def _convert_existing_to_new_day(
    db: Database,
    user_id: int,
    provider_name: str,
    branch: dict[str, Any],
    movie: dict[str, Any],
    required_seats: int,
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
        required_seats,
        reset_baseline=not bool(existing.get("active")),
    )
    return existing if converted else None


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
    required_seats = _required_seats(data.get("required_seats")) or 1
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
                required_seats,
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
            required_seats=required_seats,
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
                    required_seats,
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
        availability = await _availability_block(selected, data, required_seats)
        text = f"{text}\n\n{availability.text}"
    if details.get("poster_url"):
        text = strings.truncate(text, 1000)
    await edit(
        callback,
        text,
        watch_created_keyboard(
            watch_id,
            offer_discovery=await _offer_discovery(db, user),
            sessions=list(availability.sessions),
            link=availability.link,
            link_label=availability.link_label,
        ),
        photo_url=details.get("poster_url"),
    )


# ------------------------------------------------------------------ my watches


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
    offer_discovery: bool = False,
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
                watch.get("required_seats") or 1,
            )
        )
    lines += ["", strings.watches_retention_note(settings.watch_retention_days)]
    if offer_discovery:
        lines += ["", strings.discovery_offer()]
    return "\n".join(lines), watches_keyboard(
        watches, page, offer_discovery=offer_discovery
    )


async def _offer_discovery(db: Database, user: dict[str, Any]) -> bool:
    """True only for accounts that never chose a discovery setting.

    New users get cinema-wide alerts at onboarding, and a user who switched
    them off already made a choice.  Asking again would be nagging, so the
    one-tap offer targets the accounts created before that default existed.
    """

    return await db.get_subscription(int(user["id"])) is None


async def _render_watches(
    callback: CallbackQuery,
    db: Database,
    user: dict[str, Any],
    settings: Settings,
    page: int = 0,
) -> None:
    watches = await db.list_watches(int(user["id"]))
    offer = bool(watches) and await _offer_discovery(db, user)
    text, keyboard = _watches_view(watches, settings, page, offer_discovery=offer)
    await edit(callback, text, keyboard)


@router.callback_query(F.data == "menu:watches")
async def my_watches(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    await answer(callback)
    user = await db.get_or_create_user(callback.from_user.id, watch_limit=settings.free_watch_limit)
    await _render_watches(callback, db, user, settings)


@router.callback_query(F.data == "ds:first")
async def enable_discovery_from_offer(
    callback: CallbackQuery, db: Database, settings: Settings
) -> None:
    """The one tap behind the watch list / new-watch card offer."""

    user = await db.get_or_create_user(callback.from_user.id, watch_limit=settings.free_watch_limit)
    sub = await db.get_subscription(int(user["id"]))
    if sub is None:
        await db.upsert_subscription(int(user["id"]), [], list(ALL_EVENT_TYPES), None, True)
    elif not sub.get("active"):
        await db.set_subscription_active(int(user["id"]), True)
    await edit(callback, strings.discovery_started(), discovery_started_keyboard())
    await answer(callback, strings.setting_saved())


@router.callback_query(F.data == "ds:later")
async def decline_discovery_offer(
    callback: CallbackQuery, db: Database, settings: Settings
) -> None:
    """Remember a "not now" so the offer is never shown again."""

    user = await db.get_or_create_user(callback.from_user.id, watch_limit=settings.free_watch_limit)
    if await db.get_subscription(int(user["id"])) is None:
        await db.upsert_subscription(int(user["id"]), [], list(ALL_EVENT_TYPES), None, False)
    await answer(callback, strings.discovery_declined())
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
    offer = bool(watches) and await _offer_discovery(db, user)
    text, keyboard = _watches_view(watches, settings, offer_discovery=offer)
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
        supports_seats = any(
            provider_supports_seats(row.get("provider")) for row in follow_rows
        )
        supports_seat_counts = any(
            provider_supports_seat_counts(row.get("provider")) for row in follow_rows
        )
        seat_note = strings.seat_data_note("all")
        date = "*"
        showtime = "*"
        hall = "*"
        scope = "movie_all_dates"
    else:
        branch = watch["branch_name"]
        provider = watch.get("provider")
        supports_seats = provider_supports_seats(provider)
        supports_seat_counts = provider_supports_seat_counts(provider)
        seat_note = strings.seat_data_note(provider)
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
        watch.get("required_seats") or 1,
        supports_seats=supports_seats,
        supports_seat_counts=supports_seat_counts,
        seat_note=seat_note,
    )
    if availability is not None:
        text = f"{availability.text}\n\n{text}"
    return (
        text,
        watch_detail_keyboard(
            watch,
            supports_seats=supports_seats,
            supports_seat_counts=supports_seat_counts,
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


@router.callback_query(F.data.startswith("w:seats:"))
async def watch_seats(
    callback: CallbackQuery, state: FSMContext, db: Database, settings: Settings
) -> None:
    watch_id = int_part(callback.data, 2, 3)
    if watch_id is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    await state.clear()
    watch, _ = await _owned_watch(callback, db, settings, watch_id)
    if watch is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    rows = await _follow_rows(db, watch)
    if not any(provider_supports_seats(row.get("provider")) for row in rows):
        await answer(callback, strings.error_expired(), alert=True)
        return
    if not any(provider_supports_seat_counts(row.get("provider")) for row in rows):
        await answer(
            callback, strings.seat_data_note(watch.get("provider")), alert=True
        )
        return
    await edit(
        callback,
        strings.choose_seats(watch["movie_name"]),
        watch_seat_choice_keyboard(watch_id),
    )
    await answer(callback)


@router.callback_query(F.data.startswith("ws:"))
async def watch_seats_chosen(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
    metadata: Any = None,
) -> None:
    watch_id = int_part(callback.data, 1, 3)
    value = split_cb(callback.data, 3)[2]
    await state.clear()
    watch, user = (
        await _owned_watch(callback, db, settings, watch_id) if watch_id is not None else (None, {})
    )
    if watch is None:
        await answer(callback, strings.error_generic(), alert=True)
        return
    rows = await _follow_rows(db, watch)
    if not any(provider_supports_seats(row.get("provider")) for row in rows):
        await answer(callback, strings.error_expired(), alert=True)
        return
    if not any(provider_supports_seat_counts(row.get("provider")) for row in rows):
        await answer(
            callback, strings.seat_data_note(watch.get("provider")), alert=True
        )
        return
    if value == "custom":
        await state.set_state(EditSeats.custom)
        await state.update_data(edit_seats_watch_id=watch_id)
        await edit(callback, strings.seats_custom_prompt(), watch_seat_choice_keyboard(watch_id))
        await answer(callback)
        return
    seats = _required_seats(value)
    if seats is None:
        await answer(callback, strings.seats_custom_invalid(), alert=True)
        return
    if watch.get("follow_all") and watch.get("group_id"):
        await db.set_group_required_seats(
            str(watch["group_id"]), int(user["id"]), seats
        )
    else:
        await db.set_watch_required_seats(watch_id, int(user["id"]), seats)
    watch = await db.get_watch(watch_id)
    if watch is not None:
        await _render_watch_detail(callback, watch, settings, metadata, db)
    await answer(callback, strings.seats_updated(seats))


@router.message(EditSeats.custom)
async def watch_seats_custom_value(
    message: Message, state: FSMContext, db: Database, settings: Settings, metadata: Any = None
) -> None:
    seats = _required_seats(message.text)
    if seats is None:
        await send(message, strings.seats_custom_invalid())
        return
    data = await state.get_data()
    try:
        watch_id = int(data.get("edit_seats_watch_id"))
    except (TypeError, ValueError):
        await state.clear()
        await send(message, strings.error_expired(), back_home_keyboard())
        return
    user = await db.get_or_create_user(message.from_user.id, watch_limit=settings.free_watch_limit)
    watch = await db.get_watch(watch_id)
    if not watch or int(watch["user_id"]) != int(user["id"]) or not watch.get("active"):
        await state.clear()
        await send(message, strings.error_generic(), back_home_keyboard())
        return
    rows = await _follow_rows(db, watch)
    if not any(provider_supports_seats(row.get("provider")) for row in rows):
        await state.clear()
        await send(message, strings.error_expired(), back_home_keyboard())
        return
    if not any(provider_supports_seat_counts(row.get("provider")) for row in rows):
        await state.clear()
        await send(
            message,
            strings.seat_data_note(watch.get("provider")),
            back_home_keyboard(),
        )
        return
    if watch.get("follow_all") and watch.get("group_id"):
        await db.set_group_required_seats(
            str(watch["group_id"]), int(user["id"]), seats
        )
    else:
        await db.set_watch_required_seats(watch_id, int(user["id"]), seats)
    await state.clear()
    watch = await db.get_watch(watch_id)
    if watch is not None:
        text, keyboard = await _watch_detail_payload(watch, settings, metadata, db)
        await send(message, text, keyboard)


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
        seat_counts=provider_supports_seat_counts(provider_name),
    )
    await state.set_state(AddWatch.date)
    await send(
        message,
        strings.choose_date(branch.get("name", "")),
        date_keyboard(dates),
    )
    return True
