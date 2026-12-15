"""Movie search handlers and movie selection for the add-watch flow."""

from __future__ import annotations

from typing import Any

from aiogram import F
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import strings
from cache import showtimes_key
from config import Settings
from db import Database
from handlers.utils import answer, edit, int_part
from keyboards import (
    retry_keyboard,
    showtime_keyboard,
)
from models import Movie, Showtime

from .base import AddWatch, _ack, _cached, _selected_provider, router
from .catalog import _imax_status
from .lookup import _search_movies
from .payloads import _format_counts, _show_confirm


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
