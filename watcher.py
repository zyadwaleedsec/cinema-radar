"""Watcher: turn due targets into at most one upstream request each, diff the
result against the last snapshot, confirm changes, and fire alerts."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

import search
from branch_scopes import branch_in_scope
from cache import Cache, alert_key, snapshot_key
from config import Settings
from db import Database
from http_client import CircuitOpenError, HttpClient, UpstreamError
from models import (
    AVAILABLE,
    NOT_AVAILABLE,
    SOLD_OUT,
    UNKNOWN,
    Showtime,
    TargetKey,
    WatchEvent,
    format_key,
    showtime_map,
)
from notifier import UserBlocked
from providers.base import ProviderRegistry
from scheduler import ScheduledTarget, Scheduler
from timeutil import day_end_iso, expiry_iso, local_date, today_iso

logger = logging.getLogger(__name__)

BOOKING_OPENED = "BOOKING_OPENED"
SEATS_AVAILABLE = "SEATS_AVAILABLE"
NEW_SHOWTIMES = "NEW_SHOWTIMES"
NEW_DATE_OPENED = "NEW_DATE_OPENED"

# Per-watch notification modes.  Each one answers a different question, so a
# user can ask for a new free seat without also hearing about a new day.
MODE_ALL = "all"
MODE_SEATS = "seats"
MODE_SHOWTIMES = "showtimes"
MODE_OPENING = "opening"
MODE_NEW_DATE = "new_date"
VALID_MODES = frozenset({MODE_ALL, MODE_SEATS, MODE_SHOWTIMES, MODE_OPENING, MODE_NEW_DATE})


def alert_allowed(mode: str | None, kind: str, provider: str | None = None) -> bool:
    """Return True when *kind* should be sent for this watch's alert mode.

    ``opening`` keeps its historical meaning (a session or a whole new day
    becoming bookable) so watches saved by older versions keep working;
    ``showtimes`` is the narrower "a new time appeared on a day already on
    sale" choice.

    Scene only lists a session once it is bookable, so there is no separate
    "not on sale yet" state: for that cinema a new session *is* the booking
    opening.
    """

    if mode == MODE_NEW_DATE:
        return kind == NEW_DATE_OPENED
    if mode == MODE_SHOWTIMES:
        return kind == NEW_SHOWTIMES
    if mode == MODE_OPENING:
        if kind in {BOOKING_OPENED, NEW_DATE_OPENED}:
            return True
        return kind == NEW_SHOWTIMES and str(provider or "").lower() == "scene"
    if mode == MODE_SEATS:
        return kind == SEATS_AVAILABLE
    return True


def alert_dedupe_key(watch: dict[str, Any], event: WatchEvent) -> str:
    """Key duplicate suppression per watch row, never per user or target.

    A user can deliberately keep overlapping watches: a single day and an
    all-dates watch, two formats, or two branches.  Each one is a separate
    request, so each must deliver its own message.  Keying by the watch id
    also keeps different users independent: one person receiving an alert can
    never silence it for someone else.  The event date and session stay in the
    key, so the same watch still gets separate alerts for different days or
    formats.
    """

    showtime = event.showtime
    target = (
        f"{int(watch['id'])}:{showtime.provider}:{showtime.branch_id}:"
        f"{showtime.date}:{showtime.movie_id}"
    )
    return alert_key(target, event.kind, showtime.key)


def _is_snoozed(watch: dict[str, Any], now: float) -> bool:
    raw = watch.get("snoozed_until")
    if not raw:
        return False
    try:
        until = datetime.fromisoformat(raw)
    except (TypeError, ValueError):
        return False
    if until.tzinfo is None:
        until = until.replace(tzinfo=UTC)
    return now < until.timestamp()


class RequestCoalescer:
    """One in-flight fetch per key; every caller awaits the same future."""

    def __init__(self) -> None:
        self._futures: dict[str, asyncio.Future[Any]] = {}

    async def run(self, key: str, factory: Callable[[], Awaitable[Any]]) -> Any:
        existing = self._futures.get(key)
        if existing is not None:
            return await asyncio.shield(existing)
        future: asyncio.Future[Any] = asyncio.ensure_future(factory())
        self._futures[key] = future
        try:
            return await asyncio.shield(future)
        finally:
            if self._futures.get(key) is future:
                self._futures.pop(key, None)


def _in_window(showtime: Showtime, window: str | None, morning_end_hour: int) -> bool:
    """True when ``showtime`` falls inside the requested morning/evening window."""

    if not window:
        return True
    try:
        hour = int(str(showtime.time or "").split(":", 1)[0])
    except (ValueError, IndexError):
        return False
    return hour < morning_end_hour if window == "morning" else hour >= morning_end_hour


def _required_seats(watch: dict[str, Any]) -> int:
    """Seats the user asked for; older rows and ``None`` mean one seat."""

    try:
        value = int(watch.get("required_seats") or 1)
    except (TypeError, ValueError):
        return 1
    return max(1, value)


def _seat_alertable(prev: Showtime | None, curr: Showtime, watch: dict[str, Any]) -> bool:
    """True when this poll just crossed the watch's seat requirement.

    ``prev`` and ``curr`` are the same showtime on consecutive polls.  An
    unknown current count fails open, and a count that was already enough does
    not alert again until it drops below the requirement.
    """

    required = _required_seats(watch)
    if curr.seats_available is None:
        return True
    if curr.seats_available < required:
        return False
    return prev is None or prev.seats_available is None or prev.seats_available < required


def compute_watch_events(
    previous: Iterable[Showtime],
    current: Iterable[Showtime],
    watches: Iterable[dict[str, Any]],
    morning_end_hour: int = 17,
    previously_bookable: set[str] | None = None,
) -> list[tuple[dict[str, Any], WatchEvent]]:
    """Pure diff logic, easy to unit-test with mocked provider responses.

    ``previously_bookable`` holds the ``time|hall`` keys that have had a real
    booking link in an earlier poll.  When the link comes back for one of
    them the session was sold out and seats may have been refunded: the alert
    must say the booking reopened, not that booking opened for the first time.
    """

    previous_map = showtime_map(previous)
    current_map = showtime_map(current)
    watches = list(watches)
    ever_bookable = previously_bookable or set()
    events: list[tuple[dict[str, Any], WatchEvent]] = []

    def scan(prev_map: dict[str, Showtime], curr_map: dict[str, Showtime]):
        new_by_movie: dict[str, list[Showtime]] = {}
        opened_by_movie: dict[str, list[Showtime]] = {}
        seats_by_movie: dict[str, list[Showtime]] = {}
        booked_by_movie: dict[str, list[Showtime]] = {}
        reopened_by_movie: dict[str, list[Showtime]] = {}
        for key, curr in curr_map.items():
            prev = prev_map.get(key)
            if prev is None:
                new_by_movie.setdefault(curr.movie_id, []).append(curr)
                continue
            # A booking link appearing is the clearest "booking opened" signal:
            # VOX lists a pre-sale session as a grey placeholder long before it
            # can be booked.  A link on a session that is still SOLD_OUT is not
            # usable seats, though: VOX keeps (or re-adds) the link while the
            # seat map is full.  Wait for the status to turn AVAILABLE, then
            # report the genuine sell-out -> available transition.
            if (
                prev.booking_url is None
                and curr.booking_url is not None
                and prev.status != AVAILABLE
                and curr.status != SOLD_OUT
            ):
                target = reopened_by_movie if key in ever_bookable else booked_by_movie
                target.setdefault(curr.movie_id, []).append(curr)
                continue
            if prev.status in {NOT_AVAILABLE, UNKNOWN} and curr.status == AVAILABLE:
                opened_by_movie.setdefault(curr.movie_id, []).append(curr)
            elif (prev.status == SOLD_OUT and curr.status == AVAILABLE) or (
                prev.status == AVAILABLE
                and curr.status == AVAILABLE
                and prev.seats_available is not None
                and curr.seats_available is not None
                and curr.seats_available > prev.seats_available
            ):
                seats_by_movie.setdefault(curr.movie_id, []).append(curr)
        return (
            new_by_movie,
            opened_by_movie,
            seats_by_movie,
            booked_by_movie,
            reopened_by_movie,
        )

    def aggregated(
        watch: dict[str, Any],
        shows: list[Showtime],
        kind: str,
        previous_status: str | None = None,
        *,
        reopened: bool = False,
    ):
        ordered = sorted(shows, key=lambda s: (s.time, s.hall_type))
        seats = [s.seats_available for s in ordered]
        total = None if any(value is None for value in seats) else sum(seats)
        return (
            watch,
            WatchEvent(
                kind=kind,
                showtime=ordered[0],
                previous_status=previous_status,
                seats_available=total,
                times=tuple(sorted({s.time for s in ordered})),
                sessions=tuple(ordered),
                reopened=reopened,
            ),
        )

    for watch in watches:
        if (watch.get("scope") or "showtime") in {"movie", "movie_all_dates"}:
            hall = format_key(watch.get("hall_type"))
            window = watch.get("time_window")
            if hall == "*":
                prev_map, curr_map = previous_map, current_map
            else:
                prev_map = {
                    k: v for k, v in previous_map.items() if format_key(v.hall_type) == hall
                }
                curr_map = {k: v for k, v in current_map.items() if format_key(v.hall_type) == hall}
            if window:
                prev_map = {
                    k: v for k, v in prev_map.items() if _in_window(v, window, morning_end_hour)
                }
                curr_map = {
                    k: v for k, v in curr_map.items() if _in_window(v, window, morning_end_hour)
                }
            new_by_movie, opened_by_movie, seats_by_movie, booked_by_movie, reopened_by_movie = (
                scan(prev_map, curr_map)
            )
            movie_id = watch["movie_id"]
            if movie_id in opened_by_movie:
                events.append(aggregated(watch, opened_by_movie[movie_id], BOOKING_OPENED))
            if movie_id in booked_by_movie:
                events.append(aggregated(watch, booked_by_movie[movie_id], BOOKING_OPENED))
            if movie_id in reopened_by_movie:
                events.append(
                    aggregated(
                        watch,
                        reopened_by_movie[movie_id],
                        BOOKING_OPENED,
                        previous_status=SOLD_OUT,
                        reopened=True,
                    )
                )
            if movie_id in seats_by_movie:
                eligible = [
                    show
                    for show in seats_by_movie[movie_id]
                    if _seat_alertable(prev_map.get(f"{show.time}|{show.hall_type}"), show, watch)
                ]
                if eligible:
                    statuses = {
                        previous.status
                        for show in eligible
                        if (
                            previous := prev_map.get(f"{show.time}|{show.hall_type}")
                        )
                        is not None
                    }
                    previous_status = SOLD_OUT if statuses == {SOLD_OUT} else None
                    events.append(
                        aggregated(
                            watch,
                            eligible,
                            SEATS_AVAILABLE,
                            previous_status=previous_status,
                        )
                    )
            if movie_id in new_by_movie:
                events.append(aggregated(watch, new_by_movie[movie_id], NEW_SHOWTIMES))
            continue

        key = f"{watch['showtime']}|{watch['hall_type']}"
        prev = previous_map.get(key)
        curr = current_map.get(key)
        if prev is None and curr is None:
            continue
        if prev is None and curr is not None:
            # Covered by the grouped NEW_SHOWTIMES event below.
            continue
        assert prev is not None
        if curr is None:
            continue

        prev_status = prev.status
        just_bookable = prev.booking_url is None and curr.booking_url is not None
        if just_bookable and prev_status != AVAILABLE and curr.status != SOLD_OUT:
            events.append(
                (
                    watch,
                    WatchEvent(
                        kind=BOOKING_OPENED,
                        showtime=curr,
                        previous_status=prev_status,
                        previous_seats=prev.seats_available,
                        seats_available=curr.seats_available,
                        reopened=key in ever_bookable,
                    ),
                )
            )
        elif prev_status in {NOT_AVAILABLE, UNKNOWN} and curr.status == AVAILABLE:
            events.append(
                (
                    watch,
                    WatchEvent(
                        kind=BOOKING_OPENED,
                        showtime=curr,
                        previous_status=prev_status,
                        previous_seats=prev.seats_available,
                        seats_available=curr.seats_available,
                    ),
                )
            )
        else:
            seat_event = (prev_status == SOLD_OUT and curr.status == AVAILABLE) or (
                prev_status == AVAILABLE
                and curr.status == AVAILABLE
                and prev.seats_available is not None
                and curr.seats_available is not None
                and curr.seats_available > prev.seats_available
            )
            if seat_event and _seat_alertable(prev, curr, watch):
                events.append(
                    (
                        watch,
                        WatchEvent(
                            kind=SEATS_AVAILABLE,
                            showtime=curr,
                            previous_status=prev_status,
                            previous_seats=prev.seats_available,
                            seats_available=curr.seats_available,
                        ),
                    )
                )

    # Group newly appeared showtimes per movie.  A watch only cares about the
    # movie it targets, so attach the group to watches of that movie.
    new_by_movie = scan(previous_map, current_map)[0]
    for movie_id, showtimes in new_by_movie.items():
        times = tuple(sorted({s.time for s in showtimes}))
        for watch in watches:
            if (watch.get("scope") or "showtime") in {"movie", "movie_all_dates"}:
                continue
            if watch["movie_id"] != movie_id:
                continue
            first = min(showtimes, key=lambda s: (s.time, s.hall_type))
            events.append(
                (
                    watch,
                    WatchEvent(
                        kind=NEW_SHOWTIMES,
                        showtime=first,
                        seats_available=first.seats_available,
                        is_new=True,
                        times=times,
                    ),
                )
            )
    return events


class Watcher:
    def __init__(
        self,
        settings: Settings,
        db: Database,
        cache: Cache,
        scheduler: Scheduler,
        providers: ProviderRegistry,
        http: HttpClient,
        notifier: Any | None = None,
        stats: Any | None = None,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        on_admin_message: Callable[[str], Awaitable[None]] | None = None,
        concurrency: int = 4,
    ) -> None:
        self.settings = settings
        self.db = db
        self.cache = cache
        self.scheduler = scheduler
        self.providers = providers
        self.http = http
        self.notifier = notifier
        self.stats = stats
        self._clock = clock
        self._sleep = sleep
        self._on_admin_message = on_admin_message
        self._coalescer = RequestCoalescer()
        self._semaphore = asyncio.Semaphore(max(concurrency, 1))
        self._dates_cache: dict[tuple[str, str], tuple[float, list[str]]] = {}
        #: Recently fetched branch/day pages, shared by every movie target.
        self._fetch_memo: dict[str, tuple[float, list[Showtime]]] = {}
        self._last_sync: float | None = None
        self._last_follow_expand: float | None = None
        self.last_run: float | None = None
        self.last_error: str | None = None

    # ---------------------------------------------------------------- lifecycle
    async def sync_targets(self) -> int:
        today = today_iso(self.settings.timezone)
        now = self._clock()
        now_iso = _iso(now)
        await self._backfill_watch_expiries()
        await self._expire_finished_watches(now_iso)
        # Legacy rows without an expiry are closed by date as a final safety
        # net; the normal path uses ``expires_at`` so the user gets one notice.
        await self.db.close_past_date_watches(today, now_iso)
        await self.db.prune_watch_baselines(today)
        await self.db.prune_alert_log(
            (datetime.fromtimestamp(now, tz=UTC) - timedelta(days=7)).isoformat(
                timespec="seconds"
            )
        )
        await self._delete_old_watches(now)
        rows = await self.db.active_watch_targets()
        active_keys: set[str] = set()
        supported = getattr(self.providers, "names", None)
        supported = supported() if callable(supported) else None
        for row in rows:
            if supported is not None and row["provider"] not in supported:
                # A database can outlive a provider switch; keep the old rows
                # stored but do not schedule work the current process cannot do.
                continue
            target = TargetKey(
                provider=row["provider"],
                branch_id=row["branch_id"],
                date=row["date"],
                movie_id=row["movie_id"],
            )
            active_keys.add(target.key)
            if target.key not in self.scheduler:
                # Check newly discovered targets on the next tick rather than
                # waiting a full (possibly 15 minute) far-date interval.
                self.scheduler.add(
                    target,
                    status=None,
                    interval=0.0,
                    now=self._clock(),
                    watchers=int(row.get("watch_count") or 1),
                )
        await self._expand_all_dates(today, active_keys)
        await self._expand_followed_movies(today)
        removed = self.scheduler.remove_missing(active_keys)
        self._prune_fetch_memo(self._clock())
        self._last_sync = self._clock()
        return len(rows) + removed

    def _prune_fetch_memo(self, now: float) -> None:
        """Drop shared pages that no movie target can reuse any more."""

        keep = max(float(self.settings.poll_fetch_share) * 4.0, 60.0)
        stale = [key for key, (fetched_at, _) in self._fetch_memo.items() if now - fetched_at > keep]
        for key in stale:
            self._fetch_memo.pop(key, None)

    async def _backfill_watch_expiries(self) -> None:
        """Give older date-specific watches an expiry without a migration step."""

        rows = await self.db.active_watches_missing_expiry()
        for watch in rows:
            expires = self._fallback_expiry(watch)
            if expires:
                await self.db.set_watch_expires_at(int(watch["id"]), expires)

    def _fallback_expiry(self, watch: dict[str, Any]) -> str | None:
        date = str(watch.get("date") or "")
        if not date or date == "*":
            return None
        if (watch.get("scope") or "showtime") in {"movie", "movie_all_dates"}:
            return day_end_iso(date, self.settings.timezone)
        return expiry_iso(date, str(watch.get("showtime") or ""), self.settings.timezone)

    async def _expire_finished_watches(self, now_iso: str) -> int:
        """Close due watches, then send one grouped message per affected user."""

        rows = await self.db.active_expired_watches(now_iso)
        if not rows:
            return 0
        for watch in rows:
            await self.db.expire_watch(int(watch["id"]), now_iso)

        pending = [watch for watch in rows if not int(watch.get("expiry_notified") or 0)]
        if not pending:
            return 0
        if self.notifier is None or not hasattr(self.notifier, "send_watch_expired"):
            for watch in pending:
                await self.db.mark_watch_expiry_notified(int(watch["id"]))
            return 0

        grouped: dict[int, list[dict[str, Any]]] = {}
        for watch in pending:
            grouped.setdefault(int(watch["user_id"]), []).append(watch)

        sent = 0
        for watches in grouped.values():
            telegram_id = int(watches[0]["telegram_id"])
            try:
                await self.notifier.send_watch_expired(telegram_id, watches)
            except UserBlocked:
                logger.info("User %s blocked the bot; expiry notice skipped", telegram_id)
            except Exception:
                logger.exception("Failed to send expiry notice to %s", telegram_id)
                continue
            else:
                sent += 1
            for watch in watches:
                await self.db.mark_watch_expiry_notified(int(watch["id"]))
        return sent

    async def _delete_old_watches(self, now: float) -> None:
        cutoff = datetime.fromtimestamp(now, tz=UTC) - timedelta(
            days=self.settings.watch_retention_days
        )
        await self.db.delete_inactive_watches(cutoff.isoformat(timespec="seconds"))

    async def _expand_all_dates(self, today: str, active_keys: set[str]) -> None:
        """Turn "all available days" watches into one target per branch/day."""

        watches = await self.db.active_all_dates_watches()
        if not watches:
            return
        grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for watch in watches:
            grouped.setdefault((watch["provider"], watch["branch_id"]), []).append(watch)
        for (provider, branch_id), group in grouped.items():
            dates = await self._branch_dates(provider, branch_id)
            dates = [value for value in dates if value >= today][: self.settings.all_dates_max]
            expires = day_end_iso(dates[-1], self.settings.timezone) if dates else None
            for watch in group:
                watch_id = int(watch["id"])
                # "New day only" watches must outlive the last date currently
                # on sale; otherwise they would close before the next day opens.
                # An all-cinemas follow also has no natural end: the film keeps
                # playing and new dates open all the time.
                open_ended = (watch.get("alert_mode") or MODE_ALL) == MODE_NEW_DATE or bool(
                    watch.get("follow_all")
                )
                if not open_ended:
                    if expires and watch.get("expires_at") != expires:
                        await self.db.set_watch_expires_at(watch_id, expires)
                    elif not dates and int(watch.get("baseline_done") or 0):
                        # The branch has no future bookable day left.  A watch
                        # that already completed its baseline can close tonight.
                        fallback = day_end_iso(today, self.settings.timezone)
                        if fallback and watch.get("expires_at") != fallback:
                            await self.db.set_watch_expires_at(watch_id, fallback)
                if not int(watch.get("baseline_done") or 0):
                    baselined = await self.db.count_watch_baselines(watch_id)
                    # Only finish the silent baseline once every expanded day
                    # has been seen, so a transient fetch failure cannot turn
                    # an existing day into a false "new date" alert.
                    if dates and baselined >= len(dates):
                        await self.db.mark_watch_baseline_done(watch_id)
                for date in dates:
                    target = TargetKey(
                        provider=provider,
                        branch_id=branch_id,
                        date=date,
                        movie_id=watch["movie_id"],
                    )
                    active_keys.add(target.key)
                    if target.key not in self.scheduler:
                        self.scheduler.add(
                            target,
                            status=None,
                            interval=0.0,
                            now=self._clock(),
                            watchers=len(group),
                        )

    async def _branch_dates(self, provider_name: str, branch_id: str) -> list[str]:
        now = self._clock()
        cached = self._dates_cache.get((provider_name, branch_id))
        try:
            provider = self.providers.get(provider_name)
        except Exception:
            logger.warning("Unknown provider %s while refreshing dates", provider_name)
            return cached[1] if cached is not None else []
        # A cinema with a published fast lane (VOX) refreshes the date strip
        # sooner than the global all-dates interval.  The network request is
        # still one per branch and is shared by every watch on that branch.
        interval = self.settings.all_dates_refresh
        override = getattr(provider, "dates_refresh", None)
        if override:
            interval = min(interval, float(override))
        if cached is not None and now - cached[0] < interval:
            return cached[1]
        try:
            if override:
                dates = sorted(set(await provider.get_dates(branch_id, force_refresh=True)))
            else:
                dates = sorted(set(await provider.get_dates(branch_id)))
        except Exception:
            logger.warning("Could not refresh dates for %s", branch_id)
            return cached[1] if cached is not None else []
        self._dates_cache[(provider_name, branch_id)] = (now, dates)
        return dates

    async def _expand_followed_movies(self, today: str) -> None:
        """Add a branch to an all-cinemas follow once that cinema lists the film.

        The follow is created from the branches that show the film today.  A
        cinema can add the same film days later, so the group is re-checked on
        a slow schedule and every new branch joins the same logical watch.
        """

        now = self._clock()
        interval = max(self.settings.follow_expand_interval, 0)
        if (
            self._last_follow_expand is not None
            and now - self._last_follow_expand < interval
        ):
            return
        self._last_follow_expand = now
        groups = await self.db.active_follow_groups()
        if not groups:
            return
        supported = getattr(self.providers, "names", None)
        supported = list(supported()) if callable(supported) else None
        for representative in groups:
            group_id = str(representative.get("group_id") or "")
            user_id = int(representative.get("user_id") or 0)
            if not group_id or not user_id:
                continue
            rows = await self.db.group_watches(group_id, user_id)
            if not rows:
                continue
            known = {(row["provider"], row["branch_id"]) for row in rows}
            movie_name = str(rows[0].get("movie_name") or "")
            if not movie_name:
                continue
            scope = str(rows[0].get("group_scope") or "all")
            alert_mode = str(rows[0].get("alert_mode") or MODE_ALL)
            for provider_name in supported or [rows[0]["provider"]]:
                provider = self.providers.get(provider_name)
                try:
                    branches = await provider.get_branches()
                except Exception:
                    continue
                for branch in branches:
                    if (provider_name, branch.id) in known:
                        continue
                    if not branch_in_scope(provider_name, branch.id, scope):
                        continue
                    movie = await self._find_movie(
                        provider, branch.id, movie_name, today
                    )
                    if movie is None:
                        continue
                    added = await self.db.add_follow_watch(
                        user_id=user_id,
                        group_id=group_id,
                        provider=provider_name,
                        branch_id=branch.id,
                        branch_name=branch.name,
                        movie_id=movie.id or movie.slug,
                        movie_name=movie.name or movie_name,
                        required_seats=int(rows[0].get("required_seats") or 1),
                        poster_url=movie.poster_url or rows[0].get("poster_url"),
                        duration_minutes=movie.duration_minutes,
                        rating=movie.rating,
                        language=movie.language,
                        synopsis=movie.synopsis or rows[0].get("synopsis"),
                        trailer_url=movie.trailer_url,
                        imax_status=movie.imax_status,
                        alert_mode=alert_mode,
                        group_scope=scope,
                    )
                    known.add((provider_name, branch.id))
                    if added is not None:
                        logger.info(
                            "Follow %s: added %s branch %s (%s)",
                            group_id,
                            provider_name,
                            branch.id,
                            movie.name,
                        )

    async def _find_movie(
        self, provider: Any, branch_id: str, movie_name: str, today: str
    ) -> Any | None:
        """Return the branch's own movie entry matching *movie_name*, if any."""

        try:
            dates = sorted(set(await provider.get_dates(branch_id)))
        except Exception:
            return None
        future = [value for value in dates if value >= today]
        for date in future[: max(self.settings.follow_expand_dates, 1)]:
            try:
                movies = await provider.get_movies(branch_id, date)
            except Exception:
                continue
            # The title already comes from a cinema listing, so only a very
            # close match joins the follow.  A wrong film here would ping the
            # user about something they never asked for.
            hits = search.rank(movie_name, movies, limit=1, min_score=0.9)
            if hits:
                return hits[0].item
        return None

    async def _maybe_sync(self, now: float) -> None:
        """Reconcile the scheduler at a low cadence instead of every tick.

        ``run_once`` fires every ``WATCHER_TICK`` (one second by default).
        Permanent maintenance queries and the full watch table scan do not need
        that rate: new watches are scheduled directly when they are created.
        """

        interval = max(self.settings.watcher_sync_interval, 0.0)
        if self._last_sync is not None and now - self._last_sync < interval:
            return
        await self.sync_targets()

    async def run_once(self, now: float | None = None) -> int:
        now = self._clock() if now is None else now
        await self._send_due_reminders(now)
        await self._maybe_sync(now)
        due = self.scheduler.pop_due(now)
        if not due:
            return 0
        results = await asyncio.gather(
            *(self._process_with_semaphore(item, now) for item in due),
            return_exceptions=True,
        )
        sent = 0
        for result in results:
            if isinstance(result, Exception):
                logger.exception("Watcher target failed: %s", result)
            else:
                sent += int(result or 0)
        self.last_run = now
        return sent

    async def _process_with_semaphore(self, item: ScheduledTarget, now: float) -> int:
        async with self._semaphore:
            return await self._process_target(item, now)

    # ------------------------------------------------------------------ target
    async def _process_target(self, item: ScheduledTarget, now: float) -> int:
        target = item.target
        try:
            return await self._process_target_inner(
                target,
                now,
                expected_open_at=item.expected_open_at,
                bookable=item.bookable,
            )
        except Exception as exc:  # keep the target alive even on bugs
            logger.exception("Watcher error for %s", target.key)
            self.last_error = f"{type(exc).__name__}: {exc}"
            await self.http.report_failure("unknown", target.key)
            self.scheduler.schedule(
                target,
                status=item.status or UNKNOWN,
                slowdown=self.http.slowdown_factor * self.http.target_multiplier(target.key),
                now=now,
                expected_open_at=item.expected_open_at,
                bookable=item.bookable,
                watchers=item.watchers,
            )
            return 0

    async def _process_target_inner(
        self,
        target: TargetKey,
        now: float,
        *,
        expected_open_at: datetime | None = None,
        bookable: bool | None = None,
    ) -> int:
        watches = await self.db.active_watches_for_target(
            target.provider, target.branch_id, target.date, target.movie_id
        )
        if not watches:
            self.scheduler.remove(target.key)
            return 0
        if target.date < today_iso(self.settings.timezone):
            self.scheduler.remove(target.key)
            return 0

        provider = self.providers.get(target.provider)
        per_movie = bool(getattr(provider, "showtimes_per_movie", False))
        movie_id = target.movie_id if per_movie else None
        # The admin incident shows how many watches sit on this target; the
        # scheduler size is unrelated to what a single fetch failure affects.
        watcher_count = len(watches)
        self.http.affected_hint = watcher_count
        # A per-movie endpoint serves every branch with one response, so the
        # in-flight key must not include the branch (or a different movie).
        fetch_key = (
            f"{target.provider}:{target.date}:{target.movie_id}" if per_movie else target.fetch_key
        )
        try:
            memo = self._fetch_memo.get(fetch_key)
            if memo is not None and now - memo[0] <= max(
                float(self.settings.poll_fetch_share), 0.0
            ):
                # Another movie on this branch/day just downloaded the page;
                # reuse it instead of fetching the same HTML again.
                showtimes = memo[1]
            else:
                showtimes = await self._coalescer.run(
                    fetch_key,
                    lambda: provider.get_showtimes(
                        target.branch_id, target.date, movie_id, force_refresh=True
                    ),
                )
                self._fetch_memo[fetch_key] = (now, showtimes)
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            logger.warning("Fetch failed for %s: %s", target.key, exc)
            if not isinstance(exc, (UpstreamError, CircuitOpenError)):
                await self.http.report_failure("unknown", target.key)
            self.scheduler.schedule(
                target,
                status=watches[0].get("last_status") or UNKNOWN,
                slowdown=self.http.slowdown_factor * self.http.target_multiplier(target.key),
                now=now,
                expected_open_at=expected_open_at,
                bookable=bookable,
                watchers=watcher_count,
            )
            return 0

        movie_showtimes = [s for s in showtimes if s.movie_id == target.movie_id]
        # A listed session without a booking link can open at any moment; keep
        # that state across reschedules so far dates use the faster cadence.
        if movie_showtimes:
            bookable = any(s.booking_url for s in movie_showtimes)
        current_map = showtime_map(movie_showtimes)
        normal_watches = [w for w in watches if (w.get("date") or "") != "*"]
        all_dates_watches = [w for w in watches if (w.get("date") or "") == "*"]
        previous_raw = await self.cache.get_json(
            snapshot_key(target.provider, target.branch_id, target.date, target.movie_id),
            allow_stale=True,
        )
        previous = [Showtime.from_dict(item) for item in previous_raw] if previous_raw else []
        # Sessions that have had a booking link at any earlier poll.  A link
        # that reappears for one of them means refunded seats, not a first-time
        # booking opening.
        previously_bookable = {
            f"{item.get('time')}|{item.get('hall_type')}"
            for item in (previous_raw or [])
            if item.get("ever_bookable") or item.get("booking_url")
        }

        if previous_raw is None:
            # Baseline: never flood users because the bot just started.
            events, updates = await self._all_dates_candidates(
                all_dates_watches, [], movie_showtimes, target, previously_bookable
            )
            sent, deferred = await self._dispatch(events, now)
            await self._commit_baselines(updates, deferred)
            await self._store_snapshot(target, movie_showtimes, previous_raw)
            await self._update_watch_states(normal_watches, current_map, target.date)
            self._reschedule(
                target,
                movie_showtimes,
                now,
                expected_open_at=expected_open_at,
                bookable=bookable,
                watchers=watcher_count,
            )
            return sent

        normal_events = compute_watch_events(
            previous,
            movie_showtimes,
            normal_watches,
            self.settings.morning_end_hour,
            previously_bookable,
        )
        all_events, updates = await self._all_dates_candidates(
            all_dates_watches, previous, movie_showtimes, target, previously_bookable
        )
        events = normal_events + all_events
        if events:
            confirmed = await self._confirm_showtimes(target)
            if confirmed is None:
                # Upstream changed again or failed: keep the old snapshot and
                # try next cycle; no half-confirmed alert.
                self._reschedule(
                    target,
                    movie_showtimes,
                    now,
                    expected_open_at=expected_open_at,
                    bookable=bookable,
                    watchers=watcher_count,
                )
                return 0
            movie_showtimes = confirmed
            normal_events = compute_watch_events(
                previous,
                movie_showtimes,
                normal_watches,
                self.settings.morning_end_hour,
                previously_bookable,
            )
            all_events, updates = await self._all_dates_candidates(
                all_dates_watches, previous, movie_showtimes, target, previously_bookable
            )
            events = normal_events + all_events

        sent, deferred = await self._dispatch(events, now)
        await self._commit_baselines(updates, deferred)
        await self._store_snapshot(target, movie_showtimes, previous_raw)
        await self._update_watch_states(normal_watches, showtime_map(movie_showtimes), target.date)
        self._reschedule(
            target,
            movie_showtimes,
            now,
            expected_open_at=expected_open_at,
            bookable=bookable,
            watchers=watcher_count,
        )
        return sent

    async def _all_dates_candidates(
        self,
        watches: list[dict[str, Any]],
        previous: list[Showtime],
        current: list[Showtime],
        target: TargetKey,
        previously_bookable: set[str] | None = None,
    ) -> tuple[list[tuple[dict[str, Any], WatchEvent]], list[tuple[int, str, str | None]]]:
        """Diff all-days watches against their own per-date baseline.

        A watch's first full scan is silent.  Afterwards a date that starts
        showing the movie (or a brand new date on sale) produces one
        ``NEW_DATE_OPENED`` alert instead of a generic "new showtimes" one.
        """

        events: list[tuple[dict[str, Any], WatchEvent]] = []
        updates: list[tuple[int, str, str | None]] = []
        for watch in watches:
            watch_id = int(watch["id"])
            hall = format_key(watch.get("hall_type"))
            if hall == "*":
                previous_shows, current_shows = previous, current
            else:
                previous_shows = [s for s in previous if format_key(s.hall_type) == hall]
                current_shows = [s for s in current if format_key(s.hall_type) == hall]
            status = aggregate_status(current_shows) if current_shows else None
            baseline = await self.db.get_watch_baseline(watch_id, target.date)
            # Most polls change nothing; skip the UPDATE instead of rewriting
            # one baseline row per watch per date every few minutes.
            if baseline is None or baseline.get("status") != status:
                updates.append((watch_id, target.date, status))
            if baseline is None:
                if int(watch.get("baseline_done") or 0) and current_shows:
                    events.append((watch, self._new_date_event(current_shows)))
                continue
            previous_status = baseline.get("status")
            if previous_status in {None, "", UNKNOWN} and current_shows:
                events.append((watch, self._new_date_event(current_shows)))
                continue
            events.extend(
                compute_watch_events(
                    previous_shows,
                    current_shows,
                    [watch],
                    self.settings.morning_end_hour,
                    previously_bookable,
                )
            )
        return events, updates

    @staticmethod
    def _new_date_event(showtimes: list[Showtime]) -> WatchEvent:
        ordered = sorted(showtimes, key=lambda s: (s.time, s.hall_type))
        return WatchEvent(
            kind=NEW_DATE_OPENED,
            showtime=ordered[0],
            seats_available=ordered[0].seats_available,
            times=tuple(sorted({s.time for s in ordered})),
            sessions=tuple(ordered),
        )

    async def _commit_baselines(
        self,
        updates: list[tuple[int, str, str | None]],
        deferred: set[tuple[int, str]] | None = None,
    ) -> None:
        for watch_id, date, status in updates:
            if deferred and (watch_id, date) in deferred:
                continue
            await self.db.set_watch_baseline(watch_id, date, status)

    async def _confirm_showtimes(self, target: TargetKey) -> list[Showtime] | None:
        await self._sleep(self.settings.watch_confirm_delay)
        provider = self.providers.get(target.provider)
        movie_id = target.movie_id if getattr(provider, "showtimes_per_movie", False) else None
        try:
            showtimes = await provider.get_showtimes(
                target.branch_id, target.date, movie_id, force_refresh=True
            )
        except Exception:
            logger.warning("Confirmation fetch failed for %s", target.key)
            return None
        return [s for s in showtimes if s.movie_id == target.movie_id]

    # ------------------------------------------------------------------ output
    async def _send_due_reminders(self, now: float) -> int:
        if self.notifier is None:
            return 0
        rows = await self.db.list_due_snoozes(_iso(now))
        sent = 0
        for watch in rows:
            try:
                await self.notifier.send_watch_reminder(watch)
                sent += 1
            except UserBlocked:
                logger.info("User %s blocked the bot; reminder skipped", watch.get("telegram_id"))
            except Exception:
                logger.exception("Failed to send reminder to %s", watch.get("telegram_id"))
            finally:
                await self.db.clear_watch_snooze(int(watch["id"]))
        return sent

    async def _dispatch(
        self, events: list[tuple[dict[str, Any], WatchEvent]], now: float
    ) -> tuple[int, set[tuple[int, str]]]:
        sent = 0
        deferred: set[tuple[int, str]] = set()
        for watch, event in events:
            watch_key = (int(watch["id"]), event.showtime.date)
            if not alert_allowed(
                watch.get("alert_mode"), event.kind, watch.get("provider")
            ):
                continue
            if event.kind == SEATS_AVAILABLE and not int(watch.get("notify_cancellations", 1) or 0):
                continue
            if _is_snoozed(watch, now):
                deferred.add(watch_key)
                continue
            if self._on_cooldown(watch, now):
                deferred.add(watch_key)
                continue
            dedupe = alert_dedupe_key(watch, event)
            if await self.cache.get(dedupe) is not None:
                continue
            try:
                if self.notifier is not None:
                    await self.notifier.send_watch_alert(watch, event)
            except UserBlocked:
                # The notifier already deactivated this user's watches and
                # subscription.  Skip the rest of their events quietly.
                logger.info(
                    "User %s blocked the bot; watch alert skipped", watch.get("telegram_id")
                )
                continue
            except Exception:
                logger.exception("Failed to send watch alert to %s", watch.get("telegram_id"))
                deferred.add(watch_key)
                continue
            await self.cache.put(dedupe, "1", ttl=self.settings.watch_alert_cooldown)
            await self.db.mark_watch_alert(int(watch["id"]), _iso(now))
            await self.db.increment_alerts_sent(_local_date(now, self.settings.timezone))
            if self.stats is not None:
                self.stats.note_alert()
            sent += 1
        return sent, deferred

    def _on_cooldown(self, watch: dict[str, Any], now: float) -> bool:
        raw = watch.get("last_alert_at")
        if not raw:
            return False
        try:
            last = datetime.fromisoformat(raw)
            if last.tzinfo is None:
                last = last.replace(tzinfo=UTC)
            return (now - last.timestamp()) < self.settings.watch_alert_cooldown
        except (TypeError, ValueError):
            return False

    async def _store_snapshot(
        self,
        target: TargetKey,
        showtimes: list[Showtime],
        previous_raw: list[dict[str, Any]] | None = None,
    ) -> None:
        # Carry "has been bookable before" forward so a refunded session is
        # recognised even after its link disappears on a sell-out.
        previously_bookable = {
            f"{item.get('time')}|{item.get('hall_type')}"
            for item in (previous_raw or [])
            if item.get("ever_bookable") or item.get("booking_url")
        }
        payload: list[dict[str, Any]] = []
        for showtime in showtimes:
            item = showtime.to_dict()
            item["ever_bookable"] = bool(item.get("booking_url")) or (
                showtime.key in previously_bookable
            )
            payload.append(item)
        await self.cache.put_json(
            snapshot_key(target.provider, target.branch_id, target.date, target.movie_id),
            payload,
            ttl=self.settings.cache_stale_ttl,
        )

    async def _update_watch_states(
        self, watches: list[dict[str, Any]], current: dict[str, Showtime], date: str
    ) -> None:
        for watch in watches:
            if (watch.get("date") or "") == "*":
                continue
            if (watch.get("scope") or "showtime") in {"movie", "movie_all_dates"}:
                shows = list(current.values())
                hall = format_key(watch.get("hall_type"))
                if hall != "*":
                    shows = [show for show in shows if format_key(show.hall_type) == hall]
                status = aggregate_status(shows) if shows else None
                seats = [
                    showtime.seats_available
                    for showtime in shows
                    if showtime.seats_available is not None
                ]
                total_seats = sum(seats) if seats else None
                if watch.get("last_status") != status or watch.get("last_seats") != total_seats:
                    await self.db.update_watch_state(int(watch["id"]), status, total_seats)
                latest = max((show.time for show in shows if show.time), default=None)
                if latest:
                    expires = expiry_iso(date, latest, self.settings.timezone)
                    if expires and expires != watch.get("expires_at"):
                        await self.db.set_watch_expires_at(int(watch["id"]), expires)
                continue
            showtime = current.get(f"{watch['showtime']}|{watch['hall_type']}")
            status = showtime.status if showtime else None
            seats = showtime.seats_available if showtime else None
            if watch.get("last_status") != status or watch.get("last_seats") != seats:
                await self.db.update_watch_state(int(watch["id"]), status, seats)

    def _reschedule(
        self,
        target: TargetKey,
        showtimes: list[Showtime],
        now: float,
        *,
        expected_open_at: datetime | None = None,
        bookable: bool | None = None,
        watchers: int = 1,
    ) -> None:
        status = aggregate_status(showtimes)
        slowdown = self.http.slowdown_factor * self.http.target_multiplier(target.key)
        self.scheduler.schedule(
            target,
            status=status,
            slowdown=slowdown,
            now=now,
            expected_open_at=expected_open_at,
            bookable=bookable,
            watchers=watchers,
        )


def aggregate_status(showtimes: Iterable[Showtime]) -> str:
    statuses = {s.status for s in showtimes}
    if AVAILABLE in statuses:
        return AVAILABLE
    if SOLD_OUT in statuses:
        return SOLD_OUT
    if NOT_AVAILABLE in statuses:
        return NOT_AVAILABLE
    return UNKNOWN


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=UTC).isoformat(timespec="seconds")


def _local_date(epoch: float, timezone_name: str) -> str:
    return local_date(epoch, timezone_name).isoformat()
