"""Provider contract.  VOX is first; other cinemas can be added without
touching the watcher or bot layers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable

from models import Branch, BranchOverview, Movie, Showtime


class UpstreamFormatError(RuntimeError):
    """The provider returned a page we could not understand."""


#: Human-readable brand names, shown in the cinema picker and watch badges.
PROVIDER_DISPLAY = {
    "vox": "VOX",
    "renaissance": "Renaissance",
    "premiere": "Premiere",
    "scene": "Scene",
}

#: How each cinema reports seat state:
#:
#: * ``counts``  - a live seat count; no current provider publishes one.
#: * ``returns`` - only a sold-out/available flag; alerts when a show becomes
#:   bookable again, with no threshold (VOX, Renaissance).
#: * ``none``    - no seat data at all; hide the seat mode (Premiere, Scene).
SEAT_DATA_COUNTS = "counts"
SEAT_DATA_RETURNS = "returns"
SEAT_DATA_NONE = "none"

PROVIDER_SEAT_DATA: dict[str, str] = {
    "vox": SEAT_DATA_RETURNS,
    "renaissance": SEAT_DATA_RETURNS,
    "premiere": SEAT_DATA_NONE,
    "scene": SEAT_DATA_NONE,
}

#: Cinemas whose listing never exposes seat counts or a sold-out flag.  Their
#: watch screens hide the seat mode instead of promising an alert that cannot
#: fire.
NO_SEAT_PROVIDERS: frozenset[str] = frozenset(
    name for name, mode in PROVIDER_SEAT_DATA.items() if mode == SEAT_DATA_NONE
)


def provider_seat_data(name: object) -> str:
    """Return the seat capability for a provider name."""

    return PROVIDER_SEAT_DATA.get(
        str(name or "").strip().lower(), SEAT_DATA_RETURNS
    )


def provider_supports_seats(name: object) -> bool:
    """Whether a provider can produce meaningful seat alerts."""

    return provider_seat_data(name) != SEAT_DATA_NONE


def provider_supports_seat_counts(name: object) -> bool:
    """Whether a provider publishes a live seat count.

    VOX and every other shipped provider only expose a sold-out/available
    flag, so this stays ``False`` today.  The capability remains for a future
    provider that really publishes counts.
    """

    return provider_seat_data(name) == SEAT_DATA_COUNTS


class CinemaProvider(ABC):
    name: str = "base"

    #: Optional override for how often the watcher refreshes this branch's
    #: date strip while a "new day" or all-days watch is active.
    dates_refresh: float | None = None

    #: False when the listing never exposes seat counts or a sold-out flag.
    #: The watch UI then hides the seat mode instead of promising an alert
    #: that cannot fire.
    supports_seats: bool = True

    #: True when the upstream showtimes endpoint is per movie rather than a
    #: whole branch/day page.  The watcher then passes ``movie_id`` and does
    #: not coalesce two different movies into the same in-flight request.
    showtimes_per_movie: bool = False

    @abstractmethod
    async def get_branches(self, force_refresh: bool = False) -> list[Branch]: ...

    @abstractmethod
    async def get_dates(self, branch_id: str, force_refresh: bool = False) -> list[str]: ...

    @abstractmethod
    async def get_movies(
        self, branch_id: str, date: str, force_refresh: bool = False
    ) -> list[Movie]: ...

    @abstractmethod
    async def get_showtimes(
        self,
        branch_id: str,
        date: str,
        movie_id: str | None = None,
        force_refresh: bool = False,
        ttl: float | None = None,
    ) -> list[Showtime]: ...

    async def get_branch_movies(self, branch_id: str, force_refresh: bool = False) -> list[Movie]:
        """Every movie with at least one bookable date at this branch.

        The per-day movie list only carries titles that have sessions on that
        date, so pre-sale movies (which start weeks later) are invisible when
        the first date is inspected.  The new-day picker needs the wider list;
        providers with a cheaper source override this.
        """

        found: dict[str, Movie] = {}
        for day in await self.get_dates(branch_id, force_refresh=force_refresh):
            for movie in await self.get_movies(branch_id, day, force_refresh=force_refresh):
                found.setdefault(movie.id or movie.slug, movie)
        return list(found.values())

    async def get_day_showtimes(
        self, branch_id: str, date: str, force_refresh: bool = False
    ) -> list[Showtime]:
        """Every session at a branch on one day, across all movies.

        Providers whose showtimes endpoint is per movie override it with a
        cached whole-day snapshot.
        """

        return await self.get_showtimes(branch_id, date, force_refresh=force_refresh)

    async def get_coming_soon(self, force_refresh: bool = False) -> list[Movie]:
        """Movies announced for a future release.  Optional providers return []."""

        return []

    async def get_movie_details(self, movie: Movie, force_refresh: bool = False) -> Movie:
        """Poster, duration, rating and language.  Optional providers keep *movie*."""

        return movie

    async def get_movie_poster(self, movie: Movie) -> str | None:
        """Return official (TMDB-hosted) artwork for a listing, if available."""

        return movie.poster_url

    async def get_branch_overview(
        self, branch_id: str, force_refresh: bool = False
    ) -> BranchOverview:
        branches = await self.get_branches(force_refresh=force_refresh)
        branch = next((b for b in branches if b.id == branch_id), Branch(branch_id, branch_id))
        dates = await self.get_dates(branch_id, force_refresh=force_refresh)
        movies: list[Movie] = []
        showtimes: list[Showtime] = []
        if dates:
            movies = await self.get_movies(branch_id, dates[0], force_refresh=force_refresh)
            showtimes = await self.get_showtimes(branch_id, dates[0], force_refresh=force_refresh)
        return BranchOverview(
            branch=branch,
            dates=tuple(dates),
            movies=tuple(movies),
            showtimes=tuple(showtimes),
            fetched_date=dates[0] if dates else None,
        )


class ProviderRegistry:
    def __init__(self, providers: Iterable[CinemaProvider]) -> None:
        self._providers = {p.name: p for p in providers}

    def names(self) -> tuple[str, ...]:
        return tuple(self._providers)

    def __contains__(self, name: object) -> bool:
        return name in self._providers

    def get(self, name: str) -> CinemaProvider:
        try:
            return self._providers[name]
        except KeyError as exc:
            raise KeyError(f"Unknown provider: {name}") from exc
