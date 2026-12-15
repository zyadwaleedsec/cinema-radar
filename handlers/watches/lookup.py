"""Movie search and localization helpers shared by the watch flows."""

from __future__ import annotations

from typing import Any

from aiogram.fsm.context import FSMContext

import i18n
import search
import strings
from keyboards import (
    search_keyboard,
    search_results_keyboard,
    suggestion_keyboard,
)
from metadata import display_language

from .base import _ARABIC_RE, AddWatch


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
