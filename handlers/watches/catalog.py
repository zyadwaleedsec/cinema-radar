"""Cairo / window catalog lookups and provider helpers for watches."""

from __future__ import annotations

from typing import Any

import search
import strings
from branch_scopes import CAIRO_BRANCH_IDS, branch_in_scope
from config import Settings
from db import Database
from models import Showtime, format_key

from .base import _ARABIC_RE, _provider_names, _selected_provider
from .lookup import _arabic_alias_matches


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
