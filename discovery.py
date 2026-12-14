"""New-movie / new-booking discovery.

One low-frequency job per branch.  It reuses the provider's whole-branch page,
compares it with the last known state, confirms changes, and publishes each
event exactly once through the broadcaster.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field, replace
from typing import Any

import i18n
import strings
from cache import Cache
from config import Settings
from db import Database
from http_client import CircuitOpenError, HttpClient, UpstreamError
from models import (
    SOLD_OUT,
    Branch,
    BranchOverview,
    DiscoveryEvent,
    Movie,
    Showtime,
    format_key,
)
from providers.base import ProviderRegistry
from timeutil import local_date

logger = logging.getLogger(__name__)

NEW_MOVIE = "NEW_MOVIE"
NEW_DATE_OPENED = "NEW_DATE_OPENED"
NEW_SHOWTIMES = "NEW_SHOWTIMES"
UPCOMING_MOVIE = "UPCOMING_MOVIE"
#: A screening format appeared on a day that was already on sale.
NEW_FORMAT_OPENED = "NEW_FORMAT_OPENED"
#: A session that was already listed silently gained a real booking link.
BOOKING_OPENED = "BOOKING_OPENED"

#: Only these providers publish a reliable hall/experience name per session.
#: Renaissance often lists several formats under one heading, so its label is
#: the first one and would create false "new format" cards.
NEW_FORMAT_PROVIDERS = frozenset({"vox", "premiere"})


def _transport_reported(exc: BaseException) -> bool:
    """True when the shared HTTP layer already sent an admin alert.

    Discovery runs every few minutes; alerting again for the same transport
    failure would spam the admin with a raw curl/httpx string.
    """

    return isinstance(exc, (UpstreamError, CircuitOpenError, OSError))


# ``known_state`` row used for the Coming Soon list; it is not a real branch.
COMING_SOON_STATE = "__comingsoon__"


@dataclass
class _State:
    movies: set[str]
    dates: set[str]
    pairs: set[str]
    showtimes: set[str]
    flap: dict[str, float]
    #: Dates whose showtimes have been recorded.  A listed date that is not in
    #: here is scanned once for a silent baseline instead of alerting for every
    #: pre-existing pre-sale session.
    scanned: set[str] = field(default_factory=set)
    #: Newly appeared dates that still need their first scan.  They must keep
    #: alerting even if another new date filled this pass's request budget.
    pending: set[str] = field(default_factory=set)
    #: Rotation position for rescanning already-known future dates.
    cursor: int = 0
    #: When each movie was last announced at this branch.  A cinema publishes
    #: a day in several waves; the timestamp keeps "new showtimes" from turning
    #: into a burst of near-identical cards for the same film and cinema.
    announced: dict[str, float] = field(default_factory=dict)
    #: Session keys that already had a real booking link.  VOX lists a pre-sale
    #: session as a grey placeholder long before it can be booked, so the
    #: appearance of the link is the actual "booking opened" signal.
    bookable: set[str] | None = None
    #: Session keys that have ever been bookable.  A link that comes back after
    #: a sell-out means refunded seats, not a first-time opening.  ``None``
    #: marks state written before this was tracked; the current ``bookable``
    #: set is used as the baseline on that first pass.
    ever_bookable: set[str] | None = None
    #: Dates whose booking state is fully known.  ``None`` means the state was
    #: written before bookability was tracked; such a date is baselined
    #: silently on its first scan instead of alerting for every open session.
    bookable_dates: set[str] | None = None
    #: Canonical hall types recorded for each fully-read date.  A date with no
    #: entry has no baseline yet, so its first read stays silent instead of
    #: reporting every format already on sale as "new".
    formats: dict[str, set[str]] = field(default_factory=dict)

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> _State:
        pairs = set(payload.get("pairs", []))
        scanned = {str(item) for item in payload.get("scanned", [])}
        if not scanned:
            # Older payloads only recorded the primary day, so infer it from
            # the pairs they stored.  Everything else gets a silent baseline.
            scanned = {_pair_date(pair) for pair in pairs if "|" in pair}
        return cls(
            movies=set(payload.get("movies", [])),
            dates=set(payload.get("dates", [])),
            pairs=pairs,
            showtimes=set(payload.get("showtimes", [])),
            flap={str(k): float(v) for k, v in payload.get("flap", {}).items()},
            scanned=scanned,
            pending={str(item) for item in payload.get("pending", [])},
            cursor=int(payload.get("cursor", 0) or 0),
            announced={
                str(movie_id): float(seen_at)
                for movie_id, seen_at in (payload.get("announced") or {}).items()
            },
            bookable=(
                None
                if payload.get("bookable") is None
                else {str(item) for item in payload.get("bookable") or ()}
            ),
            ever_bookable=(
                None
                if payload.get("ever_bookable") is None
                else {str(item) for item in payload.get("ever_bookable") or ()}
            ),
            bookable_dates=(
                None
                if payload.get("bookable_dates") is None
                else {str(item) for item in payload.get("bookable_dates") or ()}
            ),
            formats={
                str(day): {str(item) for item in values}
                for day, values in (payload.get("formats") or {}).items()
                if isinstance(values, (list, tuple, set))
            },
        )

    def to_payload(self) -> dict[str, Any]:
        return {
            "movies": sorted(self.movies),
            "dates": sorted(self.dates),
            "pairs": sorted(self.pairs),
            "showtimes": sorted(self.showtimes),
            "flap": {k: v for k, v in sorted(self.flap.items())},
            "scanned": sorted(self.scanned),
            "pending": sorted(self.pending),
            "cursor": int(self.cursor),
            "announced": {k: v for k, v in sorted(self.announced.items())},
            "bookable": None if self.bookable is None else sorted(self.bookable),
            "ever_bookable": (
                None if self.ever_bookable is None else sorted(self.ever_bookable)
            ),
            "bookable_dates": (
                None if self.bookable_dates is None else sorted(self.bookable_dates)
            ),
            "formats": {
                day: sorted(values) for day, values in sorted(self.formats.items())
            },
        }


def _pair(movie_id: str, date: str) -> str:
    return f"{movie_id}|{date}"


def _pair_date(pair: str) -> str:
    return pair.rsplit("|", 1)[-1]


def _showtime_date(key: str) -> str:
    parts = key.split("|")
    return parts[1] if len(parts) > 1 else ""


@dataclass
class _UpcomingState:
    movies: dict[str, dict[str, Any]]
    released: set[str]
    baseline: bool = False

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> _UpcomingState:
        raw = payload.get("movies", {})
        if isinstance(raw, list):  # early/simple payload
            raw = {str(item): {"id": str(item)} for item in raw}
        movies = {str(key): dict(value) for key, value in raw.items() if isinstance(value, dict)}
        return cls(
            movies=movies,
            released={str(item) for item in payload.get("released", [])},
        )

    def to_payload(self) -> dict[str, Any]:
        return {"movies": self.movies, "released": sorted(self.released)}


def _movie_payload(movie: Movie) -> dict[str, Any]:
    return {
        "id": movie.id,
        "name": movie.name,
        "slug": movie.slug,
        "provider": movie.provider,
        "poster_url": movie.poster_url,
        "duration_minutes": movie.duration_minutes,
        "rating": movie.rating,
        "language": movie.language,
    }


def _movie_from_payload(payload: dict[str, Any], current: Movie | None = None) -> Movie:
    values: dict[str, Any] = {field: payload.get(field) for field in Movie.__dataclass_fields__}
    if current is not None:
        values |= {
            field: value for field, value in current.__dict__.items() if value not in (None, "")
        }
    values["id"] = values.get("id") or (current.id if current else "")
    values["name"] = values.get("name") or values["id"]
    values["slug"] = values.get("slug") or values["id"]
    values["provider"] = values.get("provider") or "vox"
    return Movie(**values)


def upcoming_release_events(
    overview: BranchOverview, upcoming: _UpcomingState | None
) -> list[DiscoveryEvent]:
    """Turn a known Coming Soon title into an "it is out now" event."""

    if upcoming is None or upcoming.baseline:
        return []
    events: list[DiscoveryEvent] = []
    for movie in overview.movies:
        keys = [key for key in (movie.id, movie.slug) if key in upcoming.movies]
        if not keys or any(key in upcoming.released for key in keys):
            continue
        shows = [s for s in overview.showtimes if s.movie_id == movie.id]
        if not shows:
            continue
        first = min(shows, key=lambda s: (s.date, s.time, s.hall_type))
        sessions = tuple(s for s in shows if s.date == first.date)
        events.append(
            DiscoveryEvent(
                kind=UPCOMING_MOVIE,
                branch=overview.branch,
                movie=_movie_from_payload(upcoming.movies[keys[0]], movie),
                date=first.date,
                showtime=first,
                booking_url=first.booking_url,
                event_key=f"{UPCOMING_MOVIE}:{keys[0]}",
                released=True,
                sessions=sessions,
            )
        )
    return events


def _showtime_key(movie_id: str, date: str, showtime: Showtime) -> str:
    return f"{movie_id}|{date}|{showtime.time}|{showtime.hall_type}"


def build_state(overview: BranchOverview) -> _State:
    movies = {m.id for m in overview.movies}
    dates = set(overview.dates)
    pairs: set[str] = set()
    showtimes: set[str] = set()
    formats: dict[str, set[str]] = {}
    for showtime in overview.showtimes:
        pairs.add(_pair(showtime.movie_id, showtime.date))
        showtimes.add(_showtime_key(showtime.movie_id, showtime.date, showtime))
        hall = format_key(showtime.hall_type)
        if hall and hall != "*":
            formats.setdefault(showtime.date, set()).add(hall)
    scanned = {showtime.date for showtime in overview.showtimes}
    # A link on a SOLD_OUT session only opens a full seat map.  Keep it out of
    # ``bookable`` so it cannot produce a "booking just opened" card; remember
    # it in ``ever_bookable`` so a later AVAILABLE transition is still read as
    # returned seats rather than a first-time opening.
    bookable = {
        _showtime_key(showtime.movie_id, showtime.date, showtime)
        for showtime in overview.showtimes
        if showtime.booking_url and showtime.status != SOLD_OUT
    }
    ever_bookable = {
        _showtime_key(showtime.movie_id, showtime.date, showtime)
        for showtime in overview.showtimes
        if showtime.booking_url
    }
    return _State(
        movies=movies,
        dates=dates,
        pairs=pairs,
        showtimes=showtimes,
        flap={},
        scanned=scanned,
        bookable=bookable,
        ever_bookable=ever_bookable,
        bookable_dates=set(scanned),
        formats=formats,
    )


def _new_format_events(
    previous: _State,
    current: _State,
    overview: BranchOverview,
    new_pairs: set[str],
) -> list[DiscoveryEvent]:
    """Formats that appeared on a day that was already fully on sale.

    The first read of a date is a silent baseline, a brand-new date is covered
    by its own ``NEW_DATE_OPENED`` card, and a format that only arrived with a
    brand-new movie is covered by that movie's ``NEW_MOVIE`` card.  Everything
    else is a real change on an existing day.
    """

    if overview.branch.provider not in NEW_FORMAT_PROVIDERS:
        return []

    movie_by_id = {movie.id: movie for movie in overview.movies}
    days = sorted(current.formats)
    events: list[DiscoveryEvent] = []
    for date in days:
        prior = previous.formats.get(date)
        if not prior:
            continue  # first baseline for this date
        if date not in previous.dates or date not in previous.scanned:
            continue
        prior_keys = {format_key(item) for item in prior}
        fresh = set(current.formats.get(date, set())) - prior_keys
        if not fresh:
            continue

        day_sessions = [s for s in overview.showtimes if s.date == date]
        kept: set[str] = set()
        for key in fresh:
            sessions = [s for s in day_sessions if format_key(s.hall_type) == key]
            if not sessions:
                continue
            # A format whose only sessions belong to a movie that just opened
            # on this date is already explained by the new-movie card.
            if any(_pair(s.movie_id, date) not in new_pairs for s in sessions):
                kept.add(key)
        if not kept:
            continue

        sessions = sorted(
            (s for s in day_sessions if format_key(s.hall_type) in kept),
            key=lambda s: (s.time, s.hall_type, s.movie_name),
        )
        first = sessions[0]
        movie = movie_by_id.get(first.movie_id) or Movie(
            first.movie_id,
            first.movie_name or first.movie_id,
            first.movie_id,
            provider=first.provider or overview.branch.provider,
        )
        events.append(
            DiscoveryEvent(
                kind=NEW_FORMAT_OPENED,
                branch=overview.branch,
                movie=movie,
                date=date,
                showtime=first,
                booking_url=first.booking_url,
                event_key=(
                    f"{NEW_FORMAT_OPENED}:{overview.branch.id}:{date}:"
                    + ",".join(sorted(kept))
                ),
                sessions=tuple(sessions),
                formats=tuple(sorted(kept)),
                previous_formats=tuple(sorted(prior_keys)),
            )
        )
    return events


def diff_states(
    previous: _State,
    current: _State,
    overview: BranchOverview,
    now: float,
    flap_window: float,
    upcoming_ids: set[str] | None = None,
    movie_cooldown: float = 0.0,
) -> tuple[list[DiscoveryEvent], _State]:
    """Return events and the next state (with flap bookkeeping)."""

    movie_by_id: dict[str, Movie] = {m.id: m for m in overview.movies}
    showtimes_by_movie: dict[str, list[Showtime]] = {}
    for showtime in overview.showtimes:
        showtimes_by_movie.setdefault(showtime.movie_id, []).append(showtime)

    # Announcements already sent for this movie at this branch.  A cinema can
    # publish one day's schedule in waves, so without this guard each wave
    # produced another near-identical card for the same film and cinema.
    recent = (
        {
            movie_id
            for movie_id, announced_at in previous.announced.items()
            if now - announced_at < movie_cooldown
        }
        if movie_cooldown > 0
        else set()
    )

    events: list[DiscoveryEvent] = []
    new_movies = current.movies - previous.movies
    new_pairs = current.pairs - previous.pairs
    for movie_id in sorted(new_movies):
        if upcoming_ids and movie_id in upcoming_ids:
            # A Coming Soon release is reported as UPCOMING_MOVIE instead, so
            # subscribers do not get two near-identical messages.
            continue
        movie = movie_by_id.get(movie_id) or Movie(movie_id, movie_id, movie_id)
        showtimes = showtimes_by_movie.get(movie_id, [])
        first = min(showtimes, key=lambda s: (s.date, s.time), default=None)
        sessions = tuple(s for s in showtimes if first is not None and s.date == first.date)
        events.append(
            DiscoveryEvent(
                kind=NEW_MOVIE,
                branch=overview.branch,
                movie=movie,
                date=first.date if first else overview.fetched_date,
                showtime=first,
                booking_url=first.booking_url if first else None,
                event_key=f"{NEW_MOVIE}:{overview.branch.id}:{movie_id}",
                sessions=sessions,
            )
        )

    events.extend(_new_format_events(previous, current, overview, new_pairs))

    # A new date for a known movie (pairs only exist when showtimes exist).
    grouped_pairs: dict[tuple[str, str], list[Showtime]] = {}
    for showtime in overview.showtimes:
        pair = _pair(showtime.movie_id, showtime.date)
        if pair in new_pairs and showtime.movie_id not in new_movies:
            if showtime.movie_id in recent:
                logger.debug("Cooldown: no new-date card for %s", pair)
                continue
            grouped_pairs.setdefault((showtime.movie_id, showtime.date), []).append(showtime)
    for (movie_id, date), showtimes in sorted(grouped_pairs.items()):
        movie = movie_by_id.get(movie_id) or Movie(movie_id, movie_id, movie_id)
        first = min(showtimes, key=lambda s: (s.time, s.hall_type))
        events.append(
            DiscoveryEvent(
                kind=NEW_DATE_OPENED,
                branch=overview.branch,
                movie=movie,
                date=date,
                showtime=first,
                booking_url=first.booking_url,
                event_key=f"{NEW_DATE_OPENED}:{overview.branch.id}:{movie_id}:{date}",
                sessions=tuple(showtimes),
            )
        )

    new_showtimes = current.showtimes - previous.showtimes
    grouped_showtimes: dict[tuple[str, str], list[Showtime]] = {}
    for showtime in overview.showtimes:
        key = _showtime_key(showtime.movie_id, showtime.date, showtime)
        if (
            key in new_showtimes
            and showtime.movie_id not in new_movies
            and showtime.movie_id not in recent
            and _pair(showtime.movie_id, showtime.date) not in new_pairs
        ):
            grouped_showtimes.setdefault((showtime.movie_id, showtime.date), []).append(showtime)
    for (movie_id, date), showtimes in sorted(grouped_showtimes.items()):
        movie = movie_by_id.get(movie_id) or Movie(movie_id, movie_id, movie_id)
        first = min(showtimes, key=lambda s: (s.time, s.hall_type))
        events.append(
            DiscoveryEvent(
                kind=NEW_SHOWTIMES,
                branch=overview.branch,
                movie=movie,
                date=date,
                showtime=first,
                booking_url=first.booking_url,
                event_key=(
                    f"{NEW_SHOWTIMES}:{overview.branch.id}:{movie_id}:{date}:"
                    + ",".join(sorted({s.time for s in showtimes}))
                ),
                times=tuple(sorted({s.time for s in showtimes})),
                sessions=tuple(showtimes),
            )
        )

    # A session can be listed for weeks with no booking link (a grey
    # placeholder) and only later become bookable.  The movie/date/session
    # sets do not change at that moment, so none of the diffs above fire; the
    # booking link is the only signal.  Dates whose booking state was never
    # recorded after the upgrade are skipped: their first scan is a silent
    # baseline, exactly like the session baseline above.
    known_bookable_dates = previous.bookable_dates or set()
    if previous.bookable is not None and known_bookable_dates:
        # A link that was already seen before means the session sold out and
        # seats were refunded, not that booking is opening for the first time.
        previously_bookable = (
            previous.ever_bookable
            if previous.ever_bookable is not None
            else previous.bookable
        )
        newly_bookable = current.bookable - previous.bookable
        booked_new: dict[tuple[str, str, bool], list[Showtime]] = {}
        for showtime in overview.showtimes:
            key = _showtime_key(showtime.movie_id, showtime.date, showtime)
            if key not in newly_bookable or showtime.date not in known_bookable_dates:
                continue
            if showtime.status == SOLD_OUT:
                # A full seat map is not news, even when a link is attached.
                continue
            if showtime.movie_id in new_movies or showtime.movie_id in recent:
                continue
            if _pair(showtime.movie_id, showtime.date) in new_pairs:
                continue
            if key in new_showtimes:
                continue
            reopened = key in previously_bookable
            booked_new.setdefault(
                (showtime.movie_id, showtime.date, reopened), []
            ).append(showtime)
        for (movie_id, date, reopened), showtimes in sorted(booked_new.items()):
            movie = movie_by_id.get(movie_id) or Movie(movie_id, movie_id, movie_id)
            first = min(showtimes, key=lambda s: (s.time, s.hall_type))
            times = tuple(sorted({s.time for s in showtimes}))
            events.append(
                DiscoveryEvent(
                    kind=BOOKING_OPENED,
                    branch=overview.branch,
                    movie=movie,
                    date=date,
                    showtime=first,
                    booking_url=first.booking_url,
                    event_key=(
                        f"{BOOKING_OPENED}:{overview.branch.id}:{movie_id}:{date}:"
                        + ("reopened:" if reopened else "opened:")
                        + ",".join(times)
                    ),
                    times=times,
                    sessions=tuple(showtimes),
                    reopened=reopened,
                )
            )

    # Ignore items that flap back within the configured window.  Ignored items
    # must not be committed as "known", otherwise they would look like old
    # news once the flap window expires.
    flap = dict(current.flap or previous.flap)
    confirmed: list[DiscoveryEvent] = []
    for event in events:
        last_gone = flap.get(event.event_key)
        if last_gone is not None and now - last_gone < flap_window:
            logger.info("Ignoring flapping discovery event %s", event.event_key)
            _forget_event(current, event, previous)
            continue
        flap.pop(event.event_key, None)
        confirmed.append(event)

    next_state = current
    next_state.flap = flap
    return confirmed, next_state


def _forget_event(state: _State, event: DiscoveryEvent, previous: _State) -> None:
    """Remove an unconfirmed item from the candidate state.

    The item stays visible upstream and will be reported again on a later
    pass, at which point it either confirms or enters the flap window.
    """

    if event.kind == NEW_MOVIE:
        state.movies.discard(event.movie.id)
        return
    if event.kind == NEW_DATE_OPENED:
        if event.date:
            state.pairs.discard(_pair(event.movie.id, event.date))
        return
    if event.kind == NEW_FORMAT_OPENED:
        if event.date:
            state.formats[event.date] = set(state.formats.get(event.date, set())) - set(
                event.formats
            )
            for session in event.sessions:
                key = _showtime_key(session.movie_id, session.date, session)
                if key not in previous.showtimes:
                    state.showtimes.discard(key)
        return
    if event.kind == BOOKING_OPENED:
        known = previous.bookable or set()
        event_keys = {
            _showtime_key(session.movie_id, session.date, session)
            for session in event.sessions
            if session is not None
        }
        state.bookable = {
            key
            for key in (state.bookable or set())
            if key not in event_keys or key in known
        }
        return
    if event.date:
        prefix = f"{event.movie.id}|{event.date}|"
        state.showtimes = {
            key
            for key in state.showtimes
            if not (key.startswith(prefix) and key not in previous.showtimes)
        }


@dataclass(frozen=True)
class _FutureScan:
    """Which future dates to read this pass and how to treat their sessions."""

    dates: tuple[str, ...]
    #: Future dates that were never recorded: store them as a silent baseline
    #: instead of alerting for the sessions already on sale.
    baseline_dates: frozenset[str]
    #: Every newly listed date, including those that did not fit this pass.
    new_dates: frozenset[str]
    cursor: int


def _movies_for(movies: Iterable[Movie], showtimes: Iterable[Showtime]) -> tuple[Movie, ...]:
    """Merge the primary-day movies with movies only present on scanned days."""

    by_id = {movie.id: movie for movie in movies}
    for showtime in showtimes:
        if showtime.movie_id not in by_id:
            by_id[showtime.movie_id] = Movie(
                showtime.movie_id,
                showtime.movie_name or showtime.movie_id,
                showtime.movie_id,
                provider=showtime.provider,
            )
    return tuple(by_id.values())


def _augment_overview(overview: BranchOverview, extra: Iterable[Showtime]) -> BranchOverview:
    fresh: list[Showtime] = []
    seen = {(s.movie_id, s.date, s.time, s.hall_type) for s in overview.showtimes}
    for showtime in extra:
        key = (showtime.movie_id, showtime.date, showtime.time, showtime.hall_type)
        if key not in seen:
            seen.add(key)
            fresh.append(showtime)
    if not fresh:
        return overview
    return replace(
        overview,
        movies=_movies_for(overview.movies, fresh),
        showtimes=tuple(overview.showtimes) + tuple(fresh),
    )


def _event_overview(overview: BranchOverview, showtimes: Iterable[Showtime]) -> BranchOverview:
    """An overview limited to the sessions allowed to produce alerts."""

    shows = tuple(showtimes)
    return replace(
        overview,
        movies=_movies_for(overview.movies, shows),
        showtimes=shows,
    )


class DiscoveryJob:
    def __init__(
        self,
        settings: Settings,
        db: Database,
        cache: Cache,
        providers: ProviderRegistry,
        broadcaster: Any | None = None,
        http: HttpClient | None = None,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        rng: random.Random | None = None,
        on_admin_message: Callable[[str], Awaitable[None]] | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.cache = cache
        self.providers = providers
        self.broadcaster = broadcaster
        self.http = http
        self._clock = clock
        self._sleep = sleep
        self._rng = rng or random.Random()
        self._on_admin_message = on_admin_message
        self._next_allowed: dict[str, float] = {}
        self._next_probe: dict[str, float] = {}
        self._next_coming_soon: dict[str, float] = {}
        self.last_run: dict[str, float] = {}
        self.events_today = 0
        self.last_error: str | None = None
        self.provider_last_run: dict[str, float] = {}
        self.provider_last_error: dict[str, str] = {}
        self.provider_events: dict[str, int] = {}

    async def run_once(
        self, now: float | None = None, branch_ids: Iterable[str] | None = None
    ) -> int:
        now = self._clock() if now is None else now
        wanted = set(branch_ids) if branch_ids is not None else None
        queued = 0
        for provider_name in self.providers.names():
            provider = self.providers.get(provider_name)
            self.provider_last_run[provider_name] = now
            try:
                branches = await provider.get_branches()
            except Exception as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"
                self.provider_last_error[provider_name] = self.last_error
                if _transport_reported(exc):
                    logger.warning("Discovery could not list branches for %s: %s", provider_name, exc)
                else:
                    logger.exception("Discovery could not list branches for %s", provider_name)
                    with i18n.use(i18n.admin_language()):
                        alert = strings.admin_discovery_branches_failed(exc)
                    await self._admin(alert)
                continue
            self.provider_last_error.pop(provider_name, None)
            upcoming = await self._upcoming_state(provider, now)
            for branch in branches:
                if wanted is not None and branch.id not in wanted:
                    continue
                probing = False
                if self._due(provider_name, branch.id, now):
                    self._mark_run(provider, branch.id, now)
                    action = self._process_branch
                elif self._probe_due(provider, branch.id, now):
                    self._mark_probe(provider, branch.id, now)
                    action = self._probe_branch
                    probing = True
                else:
                    continue
                try:
                    queued += await action(
                        branch, provider, now, upcoming=upcoming
                    )
                except Exception as exc:
                    if probing:
                        # The fast lane is best effort.  A lasting outage is
                        # still reported by the full scan on its own cadence;
                        # a probe must not multiply admin alerts by five.
                        logger.warning(
                            "Discovery probe failed for %s: %s", branch.id, exc
                        )
                        continue
                    self.last_error = f"{type(exc).__name__}: {exc}"
                    self.provider_last_error[provider_name] = self.last_error
                    if _transport_reported(exc):
                        logger.warning(
                            "Discovery failed for %s: %s", branch.id, exc
                        )
                    else:
                        logger.exception("Discovery failed for %s", branch.id)
                        with i18n.use(i18n.admin_language()):
                            alert = strings.admin_discovery_branch_failed(branch.name, exc)
                        await self._admin(alert)
            self.provider_events[provider_name] = self.provider_events.get(provider_name, 0)
            if upcoming is not None:
                await self._save_upcoming(upcoming, now, provider)
        return queued

    def _due(self, provider_name: str, branch_id: str, now: float) -> bool:
        return now >= self._next_allowed.get(f"{provider_name}:{branch_id}", 0.0)

    def _probe_due(self, provider: Any, branch_id: str, now: float) -> bool:
        interval = getattr(provider, "probe_interval", None)
        if not interval:
            return False
        return now >= self._next_probe.get(f"{provider.name}:{branch_id}", 0.0)

    def _mark_run(self, provider: Any, branch_id: str, now: float) -> None:
        jitter = 1.0 + self._rng.uniform(
            -self.settings.discovery_jitter, self.settings.discovery_jitter
        )
        key = f"{provider.name}:{branch_id}"
        interval = getattr(provider, "scan_interval", None)
        if not interval:
            interval = self.settings.discovery_interval
        self._next_allowed[key] = now + float(interval) * jitter
        self.last_run[key] = now
        # The full scan already read the overview.  The next cheap probe runs
        # after the provider's own fast interval, not after the slow scan.
        probe_interval = getattr(provider, "probe_interval", None)
        if probe_interval:
            self._next_probe[key] = now + float(probe_interval) * jitter

    def _mark_probe(self, provider: Any, branch_id: str, now: float) -> None:
        interval = getattr(provider, "probe_interval", None)
        if not interval:
            return
        jitter = 1.0 + self._rng.uniform(
            -self.settings.discovery_jitter, self.settings.discovery_jitter
        )
        self._next_probe[f"{provider.name}:{branch_id}"] = now + float(interval) * jitter

    async def _probe_branch(
        self,
        branch: Branch,
        provider: Any,
        now: float,
        upcoming: _UpcomingState | None = None,
    ) -> int:
        """Check only the date strip between full scans.

        A new booking day is visible on the branch overview before its day
        page is read.  Reading that one page each minute keeps the alert close
        to publication; the full scan (overview + future day pages) stays on its
        slower cadence so the extra requests do not multiply.
        """

        row = await self.db.get_known_state(f"{provider.name}:{branch.id}")
        if row is None:
            # The first pass stores a silent baseline.  Do not probe a branch
            # that has never been seen.
            return 0
        previous = _State.from_payload(json.loads(row["payload"]))
        overview = await provider.get_branch_overview(branch.id, force_refresh=True)
        new_dates = {day for day in overview.dates if day not in previous.dates}
        new_movies = {movie.id for movie in overview.movies if movie.id not in previous.movies}
        if not new_dates and not new_movies:
            return 0
        logger.info(
            "Discovery probe %s: %s new date(s), %s new movie(s)",
            branch.name,
            len(new_dates),
            len(new_movies),
        )
        # Reuse the page just fetched; the full scan should not request it
        # again.
        self._mark_run(provider, branch.id, now)
        return await self._process_branch(
            branch, provider, now, upcoming=upcoming, overview=overview
        )

    async def _upcoming_state(self, provider: Any, now: float) -> _UpcomingState | None:
        if not hasattr(provider, "get_coming_soon"):
            return None
        state_key = f"{COMING_SOON_STATE}:{provider.name}"
        row = await self.db.get_known_state(state_key)
        state = _UpcomingState.from_payload(json.loads(row["payload"])) if row is not None else None
        if state is not None and now < self._next_coming_soon.get(provider.name, 0.0):
            return state
        self._next_coming_soon[provider.name] = now + self.settings.coming_soon_interval
        baseline = state is None
        try:
            movies = await provider.get_coming_soon(force_refresh=True)
        except Exception:
            logger.exception("Discovery could not fetch Coming Soon")
            # Retry on the next discovery pass instead of waiting a full hour
            # with no baseline.
            self._next_coming_soon[provider.name] = 0.0
            return state
        if hasattr(provider, "refresh_prebook_dates"):
            try:
                await provider.refresh_prebook_dates()
            except Exception:
                logger.exception("Discovery could not refresh pre-book dates")
        if baseline:
            state = _UpcomingState(
                movies={
                    (movie.id or movie.slug): _movie_payload(movie)
                    for movie in movies
                    if (movie.id or movie.slug)
                },
                released=set(),
                baseline=True,
            )
            logger.info("Coming Soon baseline stored: %s movies", len(state.movies))
            return state
        assert state is not None
        for movie in movies:
            key = movie.id or movie.slug
            if not key:
                continue
            payload = state.movies.setdefault(key, _movie_payload(movie))
            for field_name, value in _movie_payload(movie).items():
                if value not in (None, ""):
                    payload[field_name] = value
        return state

    async def _save_upcoming(self, state: _UpcomingState, now: float, provider: Any) -> None:
        state_key = f"{COMING_SOON_STATE}:{provider.name}"
        await self.db.set_known_state(state_key, json.dumps(state.to_payload()), now)

    async def _enrich(self, provider: Any, events: list[DiscoveryEvent]) -> list[DiscoveryEvent]:
        """Load movie details for this batch before publishing it.

        Details come from a separate movie page per title.  Fetching them
        concurrently overlaps the network latency (the shared rate limiter
        still paces the requests), so a digest with several new films is not
        held back by one page at a time.  Each movie is loaded once, and the
        original event order is preserved.
        """

        if not events or not hasattr(provider, "get_movie_details"):
            return events
        movies: dict[str, Movie] = {}
        for event in events:
            key = event.movie.slug or event.movie.id
            movies.setdefault(key, event.movie)

        async def load(key: str) -> tuple[str, Movie]:
            try:
                return key, await provider.get_movie_details(movies[key])
            except Exception:
                logger.warning("Could not enrich movie details for %s", movies[key].name)
                return key, movies[key]

        details = dict(await asyncio.gather(*(load(key) for key in movies)))
        return [
            replace(event, movie=details[event.movie.slug or event.movie.id]) for event in events
        ]

    def _future_scan_plan(
        self, overview: BranchOverview, previous: _State, now: float
    ) -> _FutureScan:
        """Choose a bounded set of future dates to read on this pass.

        The branch overview only exposes the first day's sessions.  Future
        dates (VOX pre-sales can be weeks away) are rotated through so a new
        session on any listed day is eventually discovered without turning one
        pass into a burst of requests.
        """

        limit = max(0, int(self.settings.discovery_future_dates))
        if not limit:
            return _FutureScan((), frozenset(), frozenset(), previous.cursor)
        today = local_date(now, self.settings.timezone).isoformat()
        primary = overview.fetched_date
        listed = sorted(
            day for day in overview.dates if day >= today and (primary is None or day != primary)
        )
        if not listed:
            return _FutureScan((), frozenset(), frozenset(), 0)

        pending = set(previous.pending) & set(listed)
        new_dates = [day for day in listed if day not in previous.dates and day not in pending]
        unseen = [
            day
            for day in listed
            if day not in previous.scanned and day not in pending and day not in new_dates
        ]
        rescan = [day for day in listed if day in previous.scanned and day not in pending]

        # Dates whose sessions are listed but still have no booking link are
        # the most likely to produce a booking-opening alert, so read them
        # first.  Keep one slot for a fully bookable date so a busy branch
        # cannot starve normal rescans.
        known_days = previous.bookable_dates or set()
        bookable_days = {
            _showtime_date(key) for key in (previous.bookable or set())
        }
        waiting = [
            day for day in rescan if day in known_days and day not in bookable_days
        ]
        ready = [day for day in rescan if day not in waiting]

        cursor = previous.cursor % len(rescan) if rescan else 0

        def _rotate(days: list[str]) -> list[str]:
            start = cursor % len(days) if days else 0
            return days[start:] + days[:start]

        rotated_waiting = _rotate(waiting)
        rotated_ready = _rotate(ready)
        if rotated_waiting and rotated_ready and limit > 1:
            rescan_order = (
                rotated_waiting[: limit - 1]
                + rotated_ready[:1]
                + rotated_waiting[limit - 1 :]
                + rotated_ready[1:]
            )
        else:
            rescan_order = rotated_waiting + rotated_ready

        ordered = sorted(pending) + new_dates + unseen
        ordered += rescan_order
        selected = tuple(dict.fromkeys(ordered))[:limit]

        baseline = frozenset(day for day in selected if day in unseen)
        used_rescans = sum(1 for day in selected if day in rescan)
        next_cursor = (cursor + used_rescans) % len(rescan) if rescan else 0
        return _FutureScan(
            dates=selected,
            baseline_dates=baseline,
            new_dates=frozenset(new_dates),
            cursor=next_cursor,
        )

    async def _fetch_future_showtimes(
        self,
        provider: Any,
        branch_id: str,
        dates: Iterable[str],
        *,
        force_refresh: bool,
        allowed_dates: set[str] | None = None,
    ) -> tuple[list[Showtime], set[str]]:
        getter = getattr(provider, "get_day_showtimes", None)
        if getter is None:
            return [], set()
        showtimes: list[Showtime] = []
        fetched: set[str] = set()
        for day in dates:
            if allowed_dates is not None and day not in allowed_dates:
                continue
            try:
                showtimes.extend(await getter(branch_id, day, force_refresh=force_refresh))
            except Exception:
                logger.warning("Discovery could not read %s %s", branch_id, day)
                continue
            fetched.add(day)
        return showtimes, fetched

    def _merge_state(
        self,
        previous: _State,
        overview: BranchOverview,
        augmented_state: _State,
        diff_state: _State,
        plan: _FutureScan,
        fetched: set[str],
        event_movie_ids: set[str],
    ) -> _State:
        dates = set(overview.dates)
        primary = overview.fetched_date
        scanned = set(previous.scanned) | set(fetched)
        if primary:
            scanned.add(primary)
        scanned &= dates
        pending = ((set(previous.pending) | set(plan.new_dates)) & dates) - scanned

        # Dates that were neither read nor reported keep their previous
        # sessions.  Everything else is rebuilt below so a flap-suppressed
        # item cannot be committed as known.
        reported = {showtime.date for showtime in overview.showtimes}
        untouched = dates - set(fetched) - reported
        kept_pairs = {pair for pair in previous.pairs if _pair_date(pair) in untouched}
        kept_showtimes = {key for key in previous.showtimes if _showtime_date(key) in untouched}

        # A silent baseline (first scan of a date that predates the feature)
        # has no diff, so it is committed straight from the fetched sessions.
        baseline_pairs = {
            pair for pair in augmented_state.pairs if _pair_date(pair) in plan.baseline_dates
        }
        baseline_showtimes = {
            key for key in augmented_state.showtimes if _showtime_date(key) in plan.baseline_dates
        }
        diff_pairs = {pair for pair in diff_state.pairs if _pair_date(pair) in dates}
        diff_showtimes = {key for key in diff_state.showtimes if _showtime_date(key) in dates}

        # Bookability follows the same rule: a fetched/primary day is fully
        # known, untouched days keep what was recorded before.  A day that was
        # never scanned with this version stays unknown and is baselined on its
        # first scan instead of alerting for the whole schedule.
        fresh_days = set(fetched)
        if primary:
            fresh_days.add(primary)
        known_bookable_days = (previous.bookable_dates or set()) & dates
        bookable_dates = known_bookable_days | (fresh_days & dates)
        kept_bookable = {
            key for key in (previous.bookable or set()) if _showtime_date(key) in untouched
        }
        baseline_bookable = {
            key
            for key in (augmented_state.bookable or set())
            if _showtime_date(key) in plan.baseline_dates
        }
        # Read from the diff state, not the augmented one: a booking that was
        # suppressed (flap) must stay uncommitted so it is reported again.
        fresh_bookable = {
            key for key in (diff_state.bookable or set()) if _showtime_date(key) in fresh_days
        }

        # Remember every session that was ever bookable so a link that comes
        # back after a sell-out is reported as refunded seats, not a brand-new
        # opening.  The set is bounded to sessions the branch still lists.
        next_showtimes = kept_showtimes | baseline_showtimes | diff_showtimes
        listed_sessions = {
            key for key in augmented_state.showtimes if _showtime_date(key) in dates
        }
        ever_bookable = set(
            previous.ever_bookable
            if previous.ever_bookable is not None
            else (previous.bookable or set())
        )
        # Include links seen on sold-out sessions: they are not usable now, but
        # when the status turns AVAILABLE the card must say "booking is back",
        # not "booking just opened".
        ever_bookable |= {
            key
            for key in (
                (augmented_state.ever_bookable or set())
                | (augmented_state.bookable or set())
            )
            if _showtime_date(key) in dates
        }
        ever_bookable &= next_showtimes | listed_sessions

        # Hall formats follow the same rule as the sessions.  A day that was
        # read this pass takes the post-confirmation state so a flapped format
        # is reported again; an untouched day keeps what was known before.
        formats: dict[str, set[str]] = {
            day: set(values)
            for day, values in previous.formats.items()
            if day in untouched
        }
        for day in plan.baseline_dates & dates:
            if day in augmented_state.formats:
                formats[day] = set(augmented_state.formats[day])
        for day in fresh_days & dates:
            if day in diff_state.formats:
                formats[day] = set(diff_state.formats[day])
            elif day in plan.baseline_dates and day in augmented_state.formats:
                formats[day] = set(augmented_state.formats[day])
            else:
                formats.pop(day, None)

        flapped_movies = {
            key.rsplit(":", 1)[-1]
            for key in diff_state.flap
            if key.startswith(f"{NEW_MOVIE}:{overview.branch.id}:")
        }
        movie_ids = set(diff_state.movies)
        movie_ids |= {
            movie_id
            for movie_id in augmented_state.movies
            if movie_id not in event_movie_ids and movie_id not in flapped_movies
        }
        movie_ids |= {
            pair.split("|", 1)[0]
            for pair in kept_pairs
            if pair.split("|", 1)[0] not in flapped_movies
        }

        return _State(
            movies=movie_ids,
            dates=dates,
            pairs=kept_pairs | baseline_pairs | diff_pairs,
            showtimes=next_showtimes,
            flap=dict(diff_state.flap),
            scanned=scanned,
            pending=pending,
            cursor=plan.cursor,
            announced=dict(previous.announced),
            bookable=kept_bookable | baseline_bookable | fresh_bookable,
            ever_bookable=ever_bookable,
            bookable_dates=bookable_dates,
            formats=formats,
        )

    async def _process_branch(
        self,
        branch: Branch,
        provider: Any,
        now: float,
        upcoming: _UpcomingState | None = None,
        overview: BranchOverview | None = None,
    ) -> int:
        if overview is None:
            overview = await provider.get_branch_overview(branch.id, force_refresh=True)
        row = await self.db.get_known_state(state_key := f"{provider.name}:{branch.id}")

        if row is None:
            # Seed the first baseline with the whole-day data we can read in
            # one bounded pass.  Nothing is announced for a brand-new branch.
            today = local_date(now, self.settings.timezone).isoformat()
            primary = overview.fetched_date
            seed_dates = tuple(
                day
                for day in sorted(overview.dates)
                if day >= today and (primary is None or day != primary)
            )[: max(0, int(self.settings.discovery_future_dates))]
            extra, fetched = await self._fetch_future_showtimes(
                provider, branch.id, seed_dates, force_refresh=True
            )
            augmented = _augment_overview(overview, extra)
            current = build_state(augmented)
            current.scanned |= fetched
            current.flap = {}
            if upcoming is not None and upcoming.baseline:
                for movie in augmented.movies:
                    for key in (movie.id, movie.slug):
                        if key in upcoming.movies:
                            upcoming.released.add(key)
            await self._save_state(state_key, current, now)
            logger.info("Discovery baseline stored for %s", branch.name)
            return 0

        previous = _State.from_payload(json.loads(row["payload"]))
        plan = self._future_scan_plan(overview, previous, now)
        extra, fetched = await self._fetch_future_showtimes(
            provider, branch.id, plan.dates, force_refresh=True
        )
        augmented = _augment_overview(overview, extra)
        event_showtimes = tuple(
            show for show in augmented.showtimes if show.date not in plan.baseline_dates
        )
        event_view = _event_overview(overview, event_showtimes)
        event_ids = {movie.id for movie in event_view.movies}

        if upcoming is not None and upcoming.baseline:
            # Anything already on sale is not a later Coming Soon release.
            for movie in augmented.movies:
                for key in (movie.id, movie.slug):
                    if key in upcoming.movies:
                        upcoming.released.add(key)
        upcoming_ids = None
        if upcoming is not None:
            upcoming_ids = set(upcoming.movies)
            # The Coming Soon listing sometimes only exposes a slug while the
            # day page uses the HO identifier; map both directions.
            for movie in event_view.movies:
                if movie.id in upcoming.movies or movie.slug in upcoming.movies:
                    upcoming_ids.add(movie.id)

        current = build_state(event_view)
        current.flap = dict(previous.flap)
        diff_events, next_event_state = diff_states(
            previous,
            current,
            event_view,
            now,
            self.settings.discovery_flap_window,
            upcoming_ids=upcoming_ids,
            movie_cooldown=self.settings.discovery_movie_cooldown,
        )
        release_events = upcoming_release_events(event_view, upcoming)
        events = diff_events + release_events
        next_state = self._merge_state(
            previous,
            overview,
            build_state(augmented),
            next_event_state,
            plan,
            fetched,
            event_ids,
        )
        if not events:
            await self._save_state(state_key, next_state, now)
            return 0

        # Confirm with a second read.  By default this re-reads the provider
        # cache (no extra upstream request), so there is nothing to wait for;
        # only a real network confirmation needs the settling delay.
        # DISCOVERY_CONFIRM_NETWORK=true enables that second request.
        if self.settings.discovery_confirm_network:
            await self._sleep(self.settings.discovery_confirm_delay)
        try:
            if self.settings.discovery_confirm_network:
                confirmed_overview = await provider.get_branch_overview(
                    branch.id, force_refresh=True
                )
            else:
                confirmed_overview = await provider.get_branch_overview(
                    branch.id, force_refresh=False
                )
            confirmed_extra, confirmed_fetched = await self._fetch_future_showtimes(
                provider,
                branch.id,
                plan.dates,
                force_refresh=False,
                allowed_dates=set(confirmed_overview.dates),
            )
        except Exception:
            logger.warning("Discovery confirmation failed for %s", branch.id)
            await self._save_state(state_key, next_state, now)
            return 0

        confirmed_augmented = _augment_overview(confirmed_overview, confirmed_extra)
        confirmed_event_showtimes = tuple(
            show for show in confirmed_augmented.showtimes if show.date not in plan.baseline_dates
        )
        confirmed_view = _event_overview(confirmed_overview, confirmed_event_showtimes)
        confirmed_ids = {movie.id for movie in confirmed_view.movies}
        confirmed_state = build_state(confirmed_view)
        confirmed_state.flap = dict(next_event_state.flap)
        confirmed_diff, final_event_state = diff_states(
            previous,
            confirmed_state,
            confirmed_view,
            now,
            self.settings.discovery_flap_window,
            upcoming_ids=upcoming_ids,
            movie_cooldown=self.settings.discovery_movie_cooldown,
        )
        confirmed_events = confirmed_diff + upcoming_release_events(confirmed_view, upcoming)
        final_state = self._merge_state(
            previous,
            confirmed_overview,
            build_state(confirmed_augmented),
            final_event_state,
            plan,
            confirmed_fetched,
            confirmed_ids,
        )
        confirmed_keys = {e.event_key for e in confirmed_events}
        kept = [e for e in events if e.event_key in confirmed_keys]
        dropped = [e for e in events if e.event_key not in confirmed_keys]
        for event in dropped:
            final_state.flap[event.event_key] = now

        # Merge flap entries from the first pass, keeping the newer timestamps
        # recorded for events that were dropped by confirmation.
        merged_flap = dict(next_state.flap)
        merged_flap.update(final_state.flap)
        final_state.flap = merged_flap

        published: list[DiscoveryEvent] = []
        for event in kept:
            if event.kind == UPCOMING_MOVIE and upcoming is not None:
                if event.movie.id:
                    upcoming.released.add(event.movie.id)
                if event.movie.slug:
                    upcoming.released.add(event.movie.slug)
            # Mark before enqueueing: exactly-once is more important than
            # retrying after a process crash.
            if not await self.db.mark_broadcast(event.event_key):
                continue
            published.append(event)

        published = await self._enrich(provider, published)
        # Stamp the detection time once, right before the events leave the
        # scan; the broadcaster logs how long delivery actually took.
        published = [replace(event, detected_at=now) for event in published]
        if published and self.broadcaster is not None:
            await self.broadcaster.enqueue_events(published)
        if published:
            # Remember that this movie was just announced at this cinema so the
            # next schedule wave does not produce another near-identical card.
            final_state.announced.update(
                {event.movie.id: now for event in published if event.movie.id}
            )
        self.events_today += len(published)
        self.provider_events[provider.name] = self.provider_events.get(provider.name, 0) + len(
            published
        )
        await self._save_state(state_key, final_state, now)
        logger.info(
            "Discovery %s: %s events, %s published, %s dropped",
            branch.name,
            len(events),
            len(published),
            len(dropped),
        )
        return len(published)

    async def _save_state(self, branch_id: str, state: _State, now: float) -> None:
        cooldown = self.settings.discovery_movie_cooldown
        if cooldown > 0 and state.announced:
            cutoff = now - cooldown
            state.announced = {
                movie_id: seen_at
                for movie_id, seen_at in state.announced.items()
                if seen_at >= cutoff
            }
        await self.db.set_known_state(branch_id, json.dumps(state.to_payload()), now)

    async def _admin(self, text: str) -> None:
        if self._on_admin_message:
            try:
                await self._on_admin_message(text)
            except Exception:  # pragma: no cover
                logger.exception("Could not notify admin")
