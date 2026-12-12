"""Rate-limited fan-out for discovery alerts and the optional public channel."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import secrets
import time
from collections.abc import Callable, Iterable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import i18n
import strings
from config import Settings
from db import Database
from links import branch_showtimes_url, cinema_page_url, movie_page_url
from metadata import display_language
from models import DiscoveryEvent, format_key
from notifier import TelegramSender, UserBlocked
from timeutil import (
    clock_from_iso,
    clock_text,
    expiry_iso,
    local_date,
    resolve_timezone,
    today_iso,
)
from utils import json_list
from watcher import BOOKING_OPENED, NEW_DATE_OPENED, NEW_SHOWTIMES, alert_allowed

logger = logging.getLogger(__name__)

#: A digest is capped at this many update cards.  Each card spans several
#: lines now, so a large count would overflow the photo caption.
MAX_DIGEST_EVENTS = 6

#: Photo captions are capped at 1024 characters by Telegram.  Stop adding
#: cards at this budget so the header, divider and footer still fit and the
#: digest arrives as one photo card instead of being rejected.
MAX_DIGEST_CHARS = 800

#: A day-level event: a format appeared on a date that was already on sale.
NEW_FORMAT_OPENED = "NEW_FORMAT_OPENED"

#: Backpressure for discovery bursts.  The worker drains batches in order; a
#: full queue makes discovery wait instead of growing memory without bound.
MAX_QUEUED_BATCHES = 1000

#: How many formats a single digest line may name.  Premium experiences come
#: first so "IMAX · MAX" is shown instead of "Standard · MAX · IMAX".
MAX_FORMATS = 2

#: Multi-movie digests use the bot's own artwork.  A single film's poster on a
#: card about several films reads as if the alert were only about that one, so
#: the brand mark keeps the digest neutral and easy to scan.
DIGEST_LOGO_PATH = Path(__file__).resolve().parent / "assets" / "logo-1024.png"

#: Format display order.  Mirrors the premium-to-standard order a viewer cares
#: about, not the alphabetical/canonical order of :data:`models.CANONICAL_FORMATS`.
_FORMAT_PRIORITY = (
    "IMAX",
    "SCREENX",
    "DOLBY",
    "MX4D",
    "4DX",
    "ONYX",
    "MAX",
    "PREMIUM",
    "VIP",
    "GOLD",
    "THEATRE",
    "LUXE",
    "CINECOMFORT",
    "DBOX",
    "BALCONE",
    "SPECIAL",
    "PLUS",
    "3D",
    "2D",
    "STANDARD",
    "KIDS",
)
_FORMAT_ORDER = {name: index for index, name in enumerate(_FORMAT_PRIORITY)}

#: Discovery event kind -> the watcher kind it would duplicate.
_DEDUPE_KIND = {
    "NEW_MOVIE": BOOKING_OPENED,
    "NEW_DATE_OPENED": NEW_DATE_OPENED,
    "NEW_SHOWTIMES": NEW_SHOWTIMES,
    "BOOKING_OPENED": BOOKING_OPENED,
}


class Broadcaster:
    def __init__(
        self,
        settings: Settings,
        db: Database,
        sender: TelegramSender,
        stats: Any | None = None,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[], Any] | None = None,
        posters: Any | None = None,
        metadata: Any | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.sender = sender
        self.stats = stats
        self.posters = posters
        self.metadata = metadata
        self._clock = clock
        self._queue: asyncio.Queue[list[DiscoveryEvent]] = asyncio.Queue(
            maxsize=MAX_QUEUED_BATCHES
        )
        self._worker: asyncio.Task[Any] | None = None
        self._flusher: asyncio.Task[Any] | None = None
        self.sent = 0

    async def start(self) -> None:
        if self._worker is None or self._worker.done():
            self._worker = asyncio.create_task(self._run(), name="broadcaster")
        if self._flusher is None or self._flusher.done():
            self._flusher = asyncio.create_task(self._flush_loop(), name="broadcaster-flush")

    async def stop(self) -> None:
        for task_name in ("_flusher", "_worker"):
            task = getattr(self, task_name)
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
                setattr(self, task_name, None)

    async def enqueue_events(self, events: Iterable[DiscoveryEvent]) -> None:
        batch = list(events)
        if not batch:
            return
        if self._queue.full():
            logger.warning(
                "Broadcaster queue is full (%s batches); discovery waits for delivery",
                MAX_QUEUED_BATCHES,
            )
        await self._queue.put(batch)

    @property
    def queue_length(self) -> int:
        return self._queue.qsize()

    async def _run(self) -> None:
        while True:
            batch = await self._queue.get()
            try:
                # Group everything already queued in this cycle.
                while True:
                    try:
                        batch.extend(self._queue.get_nowait())
                        self._queue.task_done()
                    except asyncio.QueueEmpty:
                        break
                await self.process(batch)
            except Exception:
                logger.exception("Broadcaster batch failed")
            finally:
                self._queue.task_done()

    async def process(self, events: list[DiscoveryEvent], now: float | None = None) -> int:
        now = self._clock() if now is None else now
        if not events:
            return 0
        # A provider can be switched off while its events are still in flight.
        # Never deliver an alert for a cinema the bot no longer watches.
        enabled = {str(name) for name in self.settings.providers}
        events = [
            event
            for event in events
            if not event.branch.provider or str(event.branch.provider) in enabled
        ]
        if not events:
            return 0
        await self._post_to_channel(events)

        subscriptions = await self.db.list_active_subscriptions()
        watches = await self._watches_by_user(subscriptions)
        sent = 0
        for sub in subscriptions:
            try:
                sub_watches = watches.get(int(sub["user_id"]), ())
                matching = self._filter_events(sub, events, sub_watches)
                if not matching:
                    continue
                if str(sub.get("delivery") or "hourly").lower() == "instant":
                    # A film's first showtimes usually appear at several
                    # branches within one scan pass.  Hold only that kind for a
                    # short window so the user gets one "started in N branches"
                    # card instead of a separate card per branch.
                    openings = [event for event in matching if event.kind == "NEW_MOVIE"]
                    if openings:
                        await self._defer(
                            sub,
                            openings,
                            now,
                            now + max(0, self.settings.movie_open_group_seconds),
                        )
                    immediate = [event for event in matching if event.kind != "NEW_MOVIE"]
                else:
                    await self._defer(sub, matching, now, 0.0)
                    immediate = []
                sent += await self._send_subscriber(
                    sub, immediate, now, watches=sub_watches
                )
            except Exception:
                # One broken row (bad preference, database hiccup, unexpected
                # payload) must not stop the rest of the fan-out.
                logger.exception("Discovery broadcast failed for %s", sub.get("telegram_id"))
        return sent

    async def _defer(
        self,
        sub: dict[str, Any],
        events: list[DiscoveryEvent],
        now: float,
        due_at: float,
    ) -> None:
        payloads = [
            json.dumps(event.to_dict(), ensure_ascii=False, separators=(",", ":"))
            for event in events
        ]
        await self.db.enqueue_discovery_events(int(sub["id"]), payloads, due_at=due_at)

    async def _flush_loop(self) -> None:
        while True:
            await asyncio.sleep(max(5, int(self.settings.delivery_flush_seconds)))
            try:
                sent = await self.flush_due()
                if sent:
                    logger.info("Deferred discovery digest sent %s cards", sent)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Deferred discovery flush failed")

    async def flush_due(self, now: float | None = None) -> int:
        """Send queued discovery events whose window has arrived."""

        now = self._clock() if now is None else now
        rows = await self.db.pending_discovery_queue()
        if not rows:
            return 0
        enabled = {str(name) for name in self.settings.providers}
        grouped: dict[int, list[dict[str, Any]]] = {}
        dropped: list[int] = []
        for row in rows:
            try:
                payload = json.loads(row["payload"])
            except (TypeError, ValueError):
                # Leave unreadable rows for the existing cleanup below.
                grouped.setdefault(int(row["subscription_id"]), []).append(row)
                continue
            branch = payload.get("branch") if isinstance(payload, dict) else None
            provider = branch.get("provider") if isinstance(branch, dict) else None
            if provider and str(provider) not in enabled:
                dropped.append(int(row["id"]))
                continue
            grouped.setdefault(int(row["subscription_id"]), []).append(row)
        if dropped:
            # Queued before the provider was disabled; drop instead of sending.
            await self.db.delete_discovery_queue(dropped)
        sent = 0
        for items in grouped.values():
            sub = items[0]
            if not int(sub.get("subscription_active") or 0):
                # Alerts were switched off after these events were queued.
                await self.db.delete_discovery_queue([int(row["id"]) for row in items])
                continue
            delivery = str(sub.get("delivery") or "hourly").lower()
            if delivery == "instant":
                due = [row for row in items if float(row["due_at"] or 0) <= now]
                if not due:
                    continue
            elif not self._digest_due(sub, delivery, now):
                continue
            else:
                due = items
            events = []
            for row in due:
                try:
                    events.append(DiscoveryEvent.from_dict(json.loads(row["payload"])))
                except (TypeError, ValueError):
                    logger.warning("Dropping an unreadable queued discovery event")
            if events:
                sent += await self._send_deferred(sub, events, now)
            await self.db.delete_discovery_queue([int(row["id"]) for row in due])
            await self.db.set_subscription_digest_at(
                int(sub["subscription_id"]),
                datetime.fromtimestamp(now, tz=UTC).isoformat(timespec="seconds"),
            )
        return sent

    def _digest_due(self, sub: dict[str, Any], delivery: str, now: float) -> bool:
        raw = sub.get("last_digest_at")
        if raw:
            try:
                last = datetime.fromisoformat(str(raw))
            except (TypeError, ValueError):
                last = None
            if last is not None:
                if last.tzinfo is None:
                    last = last.replace(tzinfo=UTC)
                stamp = last.timestamp()
                if delivery == "hourly" and now - stamp < 3600:
                    return False
                if delivery == "daily":
                    today = local_date(now, self.settings.timezone)
                    if local_date(stamp, self.settings.timezone) == today:
                        return False
        if delivery == "daily":
            hour = datetime.fromtimestamp(
                now, tz=resolve_timezone(self.settings.timezone)
            ).hour
            return hour >= int(self.settings.discovery_digest_hour)
        return True

    async def _send_deferred(
        self, sub: dict[str, Any], events: list[DiscoveryEvent], now: float
    ) -> int:
        """Send one queued batch: aggregated openings first, then the rest."""

        watches = await self._watches_by_user([sub])
        sub_watches = watches.get(int(sub["user_id"]), ())
        openings: dict[tuple[str, str], list[DiscoveryEvent]] = {}
        rest: list[DiscoveryEvent] = []
        for event in events:
            if event.kind == "NEW_MOVIE":
                key = (event.branch.provider, event.movie.id or event.movie.slug)
                openings.setdefault(key, []).append(event)
            else:
                rest.append(event)
        aggregated = []
        for group in openings.values():
            branches = {event.branch.id for event in group}
            if len(branches) > 1:
                aggregated.append(group)
            else:
                rest.extend(group)
        sent = await self._send_openings(sub, aggregated, now, sub_watches)
        sent += await self._send_subscriber(sub, rest, now, watches=sub_watches)
        return sent

    async def _send_openings(
        self,
        sub: dict[str, Any],
        groups: list[list[DiscoveryEvent]],
        now: float,
        watches: Iterable[dict[str, Any]] = (),
    ) -> int:
        """One card per film: "started in N branches" with the branch list."""

        if not groups:
            return 0
        from keyboards import discovery_keyboard

        telegram_id = int(sub["telegram_id"])
        day = self._local_day(now)
        sent = 0
        limit = int(self.settings.movie_alert_daily_limit)
        start = expiry_iso(day, "00:00", self.settings.timezone) or ""
        counts = (
            await self.db.movie_alert_counts(telegram_id, start) if start and limit > 0 else {}
        )
        for group in groups:
            group = self._filter_events(sub, group, watches)
            if not group:
                continue
            count = await self.db.get_discovery_count(int(sub["user_id"]), day)
            if count >= self.settings.discovery_daily_cap:
                break
            first = group[0]
            provider = first.branch.provider or "vox"
            if limit > 0 and counts.get((provider, first.movie.id), 0) >= limit:
                continue
            ordered = sorted(
                group, key=lambda event: (event.date or "", event.branch.name or "")
            )
            names: list[str] = []
            dates: list[str | None] = []
            seen: set[str] = set()
            for event in ordered:
                if event.branch.id in seen:
                    continue
                seen.add(event.branch.id)
                names.append(event.branch.name or event.branch.id)
                dates.append(event.date)
            shown = 6
            hidden = max(0, len(names) - shown)
            titles = await self._localized_titles(group, sub.get("lang"))
            title = titles.get(first.movie.name) or first.movie.name
            with i18n.use(sub.get("lang")):
                text = strings.discovery_movie_opening(
                    title,
                    provider,
                    names[:shown],
                    dates[:shown],
                    hidden,
                )
                facts = strings.movie_facts(
                    first.movie.duration_minutes,
                    first.movie.rating,
                    first.movie.language,
                )
                if facts:
                    text += f"\n\n{facts}"
                synopsis = strings.synopsis_line(first.movie.synopsis)
                if synopsis:
                    text += f"\n\n{synopsis}"
                imax = strings.imax_line(first.movie.imax_status)
                if imax:
                    text += f"\n\n{imax}"
                text += f"\n\n{strings.alert_sent_at(strings.format_clock(clock_text(now, self.settings.timezone)))}"
                followup = await self._followup_note(telegram_id, [first], now)
                if followup:
                    text = f"{followup}\n\n{text}"
            token = secrets.token_urlsafe(16)
            await self.db.add_discovery_action(
                token,
                telegram_id,
                first.branch.id,
                first.branch.name,
                first.date or today_iso(self.settings.timezone),
                first.movie.id,
                first.movie.name,
                provider,
                payload=json.dumps(_watch_choices(group, titles), ensure_ascii=False, separators=(",", ":")),
            )
            lang = i18n.current_language()
            linked = replace(first.movie, provider=provider)
            movie_url = movie_page_url(linked, lang, branch_id=first.branch.id)
            keyboard = (
                discovery_keyboard(
                    token=token,
                    booking_url=None,
                    page_url=movie_url,
                    page_label=strings.BTN_MOVIE_PAGE,
                    trailer_url=first.movie.trailer_url,
                )
                if movie_url
                else discovery_keyboard(
                    token=token, booking_url=None, trailer_url=first.movie.trailer_url
                )
            )
            try:
                await self.sender.send(
                    telegram_id,
                    text,
                    keyboard,
                    photo_url=await self._poster(first.movie),
                )
            except UserBlocked:
                await self.db.deactivate_subscription_for_telegram(telegram_id)
                logger.info("Deactivated blocked subscriber %s", telegram_id)
                break
            except Exception:
                logger.exception("Broadcast failed for %s", telegram_id)
                continue
            await self.db.increment_discovery_count(int(sub["user_id"]), day)
            await self._remember_page(telegram_id, group, now)
            counts[(provider, first.movie.id)] = counts.get((provider, first.movie.id), 0) + 1
            sent += 1
            self.sent += 1
            self._log_alert_latency(group, now)
            if self.stats is not None:
                self.stats.note_broadcast()
        return sent

    async def _watches_by_user(
        self, subscriptions: list[dict[str, Any]]
    ) -> dict[int, list[dict[str, Any]]]:
        """Load every subscriber's active watches in one bulk query."""

        if not subscriptions:
            return {}
        rows = await self.db.list_active_watches_for_users(
            [int(sub["user_id"]) for sub in subscriptions]
        )
        grouped: dict[int, list[dict[str, Any]]] = {}
        for row in rows:
            grouped.setdefault(int(row["user_id"]), []).append(row)
        return grouped

    async def _send_subscriber(
        self,
        sub: dict[str, Any],
        events: list[DiscoveryEvent],
        now: float,
        watches: Iterable[dict[str, Any]] = (),
    ) -> int:
        matching = self._filter_events(sub, events, watches)
        if not matching:
            return 0
        day = self._local_day(now)
        limit = int(self.settings.movie_alert_daily_limit)
        if limit > 0:
            movie_since = expiry_iso(day, "00:00", self.settings.timezone) or ""
            counts = (
                await self.db.movie_alert_counts(int(sub["telegram_id"]), movie_since)
                if movie_since
                else {}
            )
            matching = [
                event
                for event in matching
                if event.kind == NEW_FORMAT_OPENED
                or counts.get((event.branch.provider, event.movie.id), 0) < limit
            ]
            if not matching:
                return 0
        count = await self.db.get_discovery_count(int(sub["user_id"]), day)
        if count >= self.settings.discovery_daily_cap:
            return 0
        by_branch: dict[tuple[str, str], list[DiscoveryEvent]] = {}
        for event in matching:
            by_branch.setdefault((event.branch.provider, event.branch.id), []).append(event)
        start = expiry_iso(day, "00:00", self.settings.timezone) or ""
        provider_counts = (
            await self.db.discovery_actions_by_provider(int(sub["telegram_id"]), start)
            if start
            else {}
        )
        sent = 0
        for branch_events in await self._fair_branch_order(sub, by_branch, now, provider_counts):
            if count >= self.settings.discovery_daily_cap:
                break
            provider = branch_events[0].branch.provider or "vox"
            if provider_counts.get(provider, 0) >= self.settings.discovery_provider_cap:
                continue
            titles = await self._localized_titles(branch_events, sub.get("lang"))
            opened_date = (
                local_date(now, self.settings.timezone).isoformat()
                if now is not None
                else today_iso(self.settings.timezone)
            )
            pages = _paginate_events(branch_events, titles, opened_date)
            # The overview strips cinema-scraped artwork, so every alert
            # resolves official artwork from TMDB (cached for a month).  A
            # digest that covers several movies uses the bot logo instead.
            photo = await self._digest_photo(branch_events)
            blocked = False
            for index, page in enumerate(pages, 1):
                if count >= self.settings.discovery_daily_cap:
                    break
                with i18n.use(sub.get("lang")):
                    followup = (
                        await self._followup_note(int(sub["telegram_id"]), page, now)
                        if len(page) == 1
                        else None
                    )
                    text, keyboard = await self._build_message(
                        int(sub["telegram_id"]),
                        page,
                        titles=titles,
                        now=now,
                        total_events=len(branch_events),
                        page_index=index,
                        page_count=len(pages),
                        followup=followup,
                    )
                try:
                    await self.sender.send(
                        int(sub["telegram_id"]), text, keyboard, photo_url=photo
                    )
                except UserBlocked:
                    await self.db.deactivate_subscription_for_telegram(
                        int(sub["telegram_id"])
                    )
                    logger.info("Deactivated blocked subscriber %s", sub["telegram_id"])
                    blocked = True
                    break
                except Exception:
                    logger.exception("Broadcast failed for %s", sub["telegram_id"])
                    continue
                await self.db.increment_discovery_count(int(sub["user_id"]), day)
                await self._remember_page(int(sub["telegram_id"]), page, now)
                count += 1
                provider_counts[provider] = provider_counts.get(provider, 0) + 1
                sent += 1
                self.sent += 1
                self._log_alert_latency(page, now)
                if self.stats is not None:
                    self.stats.note_broadcast()
            if blocked:
                break
        return sent

    def _filter_events(
        self,
        sub: dict[str, Any],
        events: list[DiscoveryEvent],
        watches: Iterable[dict[str, Any]] = (),
    ) -> list[DiscoveryEvent]:
        branch_ids = set(json_list(sub.get("branch_ids")))
        event_types = json_list(sub.get("event_types"))
        # A watch the user already created covers the same branch/movie/date.
        # Sending a discovery card too would be a near-identical duplicate.
        covered = list(watches)
        result = []
        for event in events:
            candidates = {event.branch.id, f"{event.branch.provider}:{event.branch.id}"}
            if branch_ids and not (branch_ids & candidates):
                continue
            if (
                event_types
                and event.kind not in event_types
                # People who asked for new showtimes also want the moment
                # those showtimes actually open for booking.
                and not (event.kind == BOOKING_OPENED and NEW_SHOWTIMES in event_types)
            ):
                continue
            if any(_watch_covers(watch, event) for watch in covered):
                continue
            result.append(event)
        if not any(event.kind == NEW_FORMAT_OPENED for event in result):
            return result

        # A new-format card already lists the sessions that opened with it.
        # Drop those sessions from "new showtimes" cards so one change does not
        # produce two messages.  Users who switched the format card off never
        # reach this branch, so they keep receiving the showtimes card.
        covered_sessions = {
            _session_key(session)
            for event in result
            if event.kind == NEW_FORMAT_OPENED
            for session in event.sessions
        }
        if not covered_sessions:
            return result
        filtered: list[DiscoveryEvent] = []
        for event in result:
            if event.kind != NEW_SHOWTIMES:
                filtered.append(event)
                continue
            sessions = event.sessions or (
                (event.showtime,) if event.showtime is not None else ()
            )
            remaining = [
                session
                for session in sessions
                if session is not None and _session_key(session) not in covered_sessions
            ]
            if not remaining:
                continue
            if len(remaining) == len(sessions):
                filtered.append(event)
                continue
            first = min(remaining, key=lambda s: (s.time, s.hall_type))
            filtered.append(
                replace(
                    event,
                    showtime=first,
                    times=tuple(sorted({session.time for session in remaining})),
                    sessions=tuple(remaining),
                )
            )
        return filtered

    def _local_day(self, now: float) -> str:
        return local_date(now, self.settings.timezone).isoformat()

    @staticmethod
    def _log_alert_latency(events: Iterable[DiscoveryEvent], now: float) -> None:
        """Log how long a discovery card waited from detection to delivery."""

        items = [event for event in events if event.detected_at > 0]
        if not items:
            return
        age = max(0.0, now - min(event.detected_at for event in items))
        kinds = ", ".join(sorted({event.kind for event in items}))
        logger.info("Alert latency %.0fs after detection (%s card)", age, kinds)

    async def _fair_branch_order(
        self,
        sub: dict[str, Any],
        by_branch: dict[tuple[str, str], list[DiscoveryEvent]],
        now: float,
        counts: dict[str, int] | None = None,
    ) -> list[list[DiscoveryEvent]]:
        """Interleave providers so one cinema cannot fill the daily cap first."""

        groups = list(by_branch.values())
        if len(groups) <= 1:
            return groups
        by_provider: dict[str, list[list[DiscoveryEvent]]] = {}
        for branch_events in groups:
            provider = branch_events[0].branch.provider or "vox"
            by_provider.setdefault(provider, []).append(branch_events)
        if counts is None:
            start = expiry_iso(self._local_day(now), "00:00", self.settings.timezone) or ""
            counts = (
                await self.db.discovery_actions_by_provider(int(sub["telegram_id"]), start)
                if start
                else {}
            )
        # Providers with the fewest messages today go first; within a provider
        # branches keep their discovery order.  Taking one branch per provider
        # in rounds spreads the last free slots across cinemas.
        providers = sorted(by_provider, key=lambda name: (counts.get(name, 0), name))
        ordered: list[list[DiscoveryEvent]] = []
        while any(by_provider[name] for name in providers):
            for name in providers:
                queue = by_provider[name]
                if queue:
                    ordered.append(queue.pop(0))
        return ordered

    async def _poster(self, movie: Any) -> str | None:
        """Return official artwork for a discovery event, if we can find it."""

        existing = getattr(movie, "poster_url", None)
        if existing:
            return existing
        if self.posters is None:
            return None
        try:
            return await self.posters.url(getattr(movie, "name", "") or "")
        except Exception:
            logger.warning("Could not resolve a discovery poster")
            return None

    async def _digest_photo(self, events: list[DiscoveryEvent]) -> Any | None:
        """Pick the card artwork for one branch's batch.

        A card about several movies must not lead with one film's poster: it
        looks like that film is the alert and distracts from the rest.  The bot
        logo keeps a digest visually neutral.  Several updates about the same
        movie still show its poster, because the artwork is then accurate.
        """

        if (
            (events and all(event.kind == NEW_FORMAT_OPENED for event in events))
            or (len(events) > 1 and _movie_count(events) > 1)
        ):
            if DIGEST_LOGO_PATH.is_file():
                return DIGEST_LOGO_PATH
            logger.warning("Digest logo missing at %s; using the first poster", DIGEST_LOGO_PATH)
        return await self._poster(events[0].movie)

    async def _localized_titles(self, events: list[DiscoveryEvent], lang: object) -> dict[str, str]:
        """Arabic titles keyed by the provider's English title."""

        language = display_language(i18n.normalize(lang))
        if self.metadata is None or not language:
            return {}
        titles: dict[str, str] = {}
        for event in events:
            name = event.movie.name
            if not name or name in titles:
                continue
            try:
                movie = await self.metadata.localize(name, language=language)
            except Exception:
                continue
            if movie is not None:
                titles[name] = movie.title
        return titles

    async def _build_message(
        self,
        telegram_id: int,
        events: list[DiscoveryEvent],
        titles: dict[str, str] | None = None,
        now: float | None = None,
        total_events: int | None = None,
        page_index: int = 1,
        page_count: int = 1,
        followup: str | None = None,
    ) -> tuple[str, Any]:
        from keyboards import discovery_keyboard

        titles = titles or {}
        first = events[0]
        branch_name = first.branch.name
        first_title = titles.get(first.movie.name) or first.movie.name
        opened_date = (
            local_date(now, self.settings.timezone).isoformat()
            if now is not None
            else today_iso(self.settings.timezone)
        )
        sent_at = clock_text(now, self.settings.timezone) if now is not None else None
        total = len(events) if total_events is None else total_events
        visible, lines = _digest_page(events, titles, opened_date)
        if len(events) == 1 and total == 1:
            text = _event_text(
                first,
                first_title,
                opened_date,
                followup=followup,
                sent_at=sent_at,
            )
        else:
            # A paged digest already carries its own share of the updates, so
            # nothing is hidden behind a "and N more" line.
            hidden = max(0, total - len(visible)) if total_events is None else 0
            text = strings.discovery_digest(
                branch_name,
                total,
                lines,
                first.branch.provider,
                hidden,
                page=page_index,
                pages=page_count,
                sent_at=sent_at,
            )

        token = secrets.token_urlsafe(16)
        await self.db.add_discovery_action(
            token,
            telegram_id,
            first.branch.id,
            first.branch.name,
            first.date or today_iso(self.settings.timezone),
            first.movie.id,
            first.movie.name,
            first.branch.provider,
            payload=json.dumps(
                _watch_choices(visible, titles), ensure_ascii=False, separators=(",", ":")
            ),
        )
        # A single event links straight to the movie; a digest covers several
        # movies at the same branch, so it links to the cinema page instead.
        lang = i18n.current_language()
        # The card is about one branch, so its links must stay on that
        # branch's provider even if a cached movie object carries a stale
        # provider.  Otherwise a VOX card can open another cinema's site.
        linked_movie = replace(first.movie, provider=first.branch.provider)
        branch_card = len(events) == 1 and first.kind == NEW_FORMAT_OPENED
        movie_url = (
            movie_page_url(linked_movie, lang, branch_id=first.branch.id)
            if len(events) == 1 and not branch_card
            else None
        )
        day_url = branch_showtimes_url(first.branch, first.date, lang)
        cinema_url = cinema_page_url(first.branch, lang)
        booking_url: str | None = None
        booking_label: str | None = None
        page_url: str | None = None
        page_label: str | None = None
        if branch_card:
            # A day-level card must open the whole day, not one movie.
            if day_url:
                booking_url, booking_label = day_url, strings.BTN_ALL_SHOWTIMES_LINK
            if cinema_url and cinema_url != booking_url:
                page_url, page_label = cinema_url, strings.BTN_CINEMA_PAGE
        elif len(events) == 1:
            sessions = first.sessions or (
                (first.showtime,) if first.showtime is not None else ()
            )
            if len(sessions) > 1:
                # The card covers several screenings, so a link to one of them
                # would hide the rest.  The branch's day page lists every
                # session at the cinema the card is actually about.
                if day_url:
                    booking_url, booking_label = day_url, strings.BTN_ALL_SHOWTIMES_LINK
                elif movie_url:
                    booking_url, booking_label = movie_url, strings.BTN_ALL_SHOWTIMES_LINK
                elif cinema_url:
                    booking_url, booking_label = cinema_url, strings.BTN_CINEMA_PAGE
            else:
                booking_url = first.booking_url or (
                    first.showtime.booking_url if first.showtime else None
                )
            if movie_url and movie_url != booking_url:
                page_url, page_label = movie_url, strings.BTN_MOVIE_PAGE
            elif cinema_url and cinema_url != booking_url:
                page_url, page_label = cinema_url, strings.BTN_CINEMA_PAGE
        elif cinema_url:
            page_url, page_label = cinema_url, strings.BTN_CINEMA_PAGE
        keyboard = discovery_keyboard(
            token=token,
            booking_url=booking_url,
            page_url=page_url,
            page_label=page_label,
            booking_label=booking_label,
            trailer_url=(
                first.movie.trailer_url if len(events) == 1 and not branch_card else None
            ),
            show_watch=any(event.kind != NEW_FORMAT_OPENED for event in events),
        )
        return text, keyboard

    async def _build_messages(
        self,
        telegram_id: int,
        events: list[DiscoveryEvent],
        titles: dict[str, str] | None = None,
        now: float | None = None,
    ) -> list[tuple[str, Any]]:
        """Split a large digest into clear pages instead of hiding updates."""

        opened_date = (
            local_date(now, self.settings.timezone).isoformat()
            if now is not None
            else today_iso(self.settings.timezone)
        )
        pages = _paginate_events(events, titles or {}, opened_date)
        total = len(events)
        messages: list[tuple[str, Any]] = []
        for index, page in enumerate(pages, 1):
            text, keyboard = await self._build_message(
                telegram_id,
                page,
                titles=titles,
                now=now,
                total_events=total,
                page_index=index,
                page_count=len(pages),
            )
            messages.append((text, keyboard))
        return messages

    async def _followup_note(
        self, telegram_id: int, events: list[DiscoveryEvent], now: float | None
    ) -> str | None:
        """Mark a card as a newer alert when the user heard about it before."""

        if now is None or not events:
            return None
        event = events[0]
        if event.kind == NEW_FORMAT_OPENED or not event.movie.id:
            return None
        since = (
            datetime.fromtimestamp(now, tz=UTC)
            - timedelta(seconds=self.settings.alert_followup_window)
        ).isoformat(timespec="seconds")
        try:
            previous = await self.db.previous_alert_for_movie(
                telegram_id, event.branch.provider, event.movie.id, since
            )
        except Exception:
            logger.warning("Could not read the alert history for %s", telegram_id)
            return None
        if not previous:
            return None
        clock = clock_from_iso(previous.get("sent_at"), self.settings.timezone)
        if not clock:
            return None
        return strings.alert_followup(strings.format_clock(clock))

    async def _remember_page(
        self, telegram_id: int, events: list[DiscoveryEvent], now: float | None
    ) -> None:
        """Remember the movies in a delivered card so its next alert is marked."""

        if now is None:
            return
        at = datetime.fromtimestamp(now, tz=UTC).isoformat(timespec="seconds")
        seen: set[tuple[str, str]] = set()
        for event in events:
            if event.kind == NEW_FORMAT_OPENED:
                continue
            key = (event.branch.provider, event.movie.id)
            if key in seen:
                continue
            seen.add(key)
            try:
                await self.db.record_alert(
                    telegram_id,
                    event.branch.provider,
                    event.movie.id,
                    event.movie.name,
                    event.kind,
                    at=at,
                )
            except Exception:
                logger.warning("Could not store the alert history for %s", telegram_id)

    async def _post_to_channel(self, events: list[DiscoveryEvent]) -> None:
        channel = self.settings.channel_chat_id
        if not channel:
            return
        titles = await self._localized_titles(events, i18n.DEFAULT_LANGUAGE)
        opened_date = today_iso(self.settings.timezone)
        for event in events:
            with i18n.use(i18n.DEFAULT_LANGUAGE):
                text = strings.discovery_channel(
                    _event_text(event, titles.get(event.movie.name), opened_date)
                )
            photo = await self._poster(event.movie)
            try:
                await self.sender.send(channel, text, photo_url=photo)
            except Exception:
                logger.exception("Could not post to public channel")


def _movie_count(events: Iterable[DiscoveryEvent]) -> int:
    """How many distinct movies this batch covers (not how many updates)."""

    return len({(event.movie.id or event.movie.name) for event in events if event.movie})


def _session_key(session: Any) -> tuple[str, str, str, str]:
    return (session.movie_id, session.date, session.time, session.hall_type)


def _event_halls(event: DiscoveryEvent) -> set[str]:
    """Every format this event really covers, not just its display session."""

    sessions = event.sessions or ((event.showtime,) if event.showtime is not None else ())
    return {format_key(session.hall_type) for session in sessions if session.hall_type}


def _event_formats(event: DiscoveryEvent) -> str | None:
    """A short, localised format label for alerts and digest lines.

    A day can open with several screens (Standard, MAX, IMAX...).  Naming the
    two most interesting ones tells the reader what they are actually booking,
    without turning every line into a format dump.
    """

    sessions = event.sessions or ((event.showtime,) if event.showtime is not None else ())
    keys: list[str] = []
    for session in sessions:
        key = format_key(session.hall_type)
        if key == "*" or key in keys:
            continue
        keys.append(key)
    if not keys:
        return None
    keys.sort(key=lambda key: _FORMAT_ORDER.get(key, len(_FORMAT_ORDER)))
    labels = [strings.format_label(key) for key in keys[:MAX_FORMATS]]
    if len(keys) > MAX_FORMATS:
        labels.append("…")
    return " · ".join(labels)


def _watch_covers(watch: dict[str, Any], event: DiscoveryEvent) -> bool:
    """True when an active watch already alerts about this discovery event.

    The watcher and discovery can report the same booking from two directions.
    Suppressing the discovery copy keeps one clear message per user, but only
    when the watch's alert mode would actually deliver it (a seats-only watch
    must not hide new-movie news).  A booking-open alert is never suppressed:
    the per-movie endpoint can already call a session live while the branch
    overview still calls it closed, so the watcher may have nothing to send.
    """

    if event.kind == BOOKING_OPENED:
        return False
    kind = _DEDUPE_KIND.get(event.kind)
    if kind is None or not alert_allowed(watch.get("alert_mode"), kind):
        return False
    if str(watch.get("provider") or "") != event.branch.provider:
        return False
    if str(watch.get("branch_id") or "") != event.branch.id:
        return False
    if str(watch.get("movie_id") or "") != event.movie.id:
        return False
    watch_hall = format_key(watch.get("hall_type"))
    if watch_hall != "*" and watch_hall not in _event_halls(event):
        return False
    if str(watch.get("scope") or "showtime") == "movie_all_dates":
        return True
    watch_date = str(watch.get("date") or "")
    return watch_date == "*" or (bool(event.date) and watch_date == event.date)


def _watch_choices(events: list[DiscoveryEvent], titles: dict[str, str]) -> list[dict[str, Any]]:
    """One row per movie in this digest, with everything a watch needs.

    The callback used to fetch showtimes again, which could fail upstream and
    broke the button.  Storing the event payload makes the follow-up purely
    local: the user picks a movie and the watch is created from this data.
    """

    choices: list[dict[str, Any]] = []
    index: dict[tuple[str, str, str], int] = {}
    movie_events = [event for event in events if event.kind != NEW_FORMAT_OPENED]
    for event in movie_events or events:
        key = (event.branch.provider, event.branch.id, event.movie.id)
        showtime = event.showtime
        movie = event.movie
        times = list(event.times or ())
        if not times and showtime is not None and showtime.time:
            times.append(showtime.time)
        position = index.get(key)
        if position is not None:
            # The same movie can appear in two updates for this branch.  Merge
            # their times so the confirmation can quote a real count.
            merged = choices[position]["times"]
            merged.extend(value for value in times if value not in merged)
            continue
        index[key] = len(choices)
        choices.append(
            {
                "provider": event.branch.provider,
                "branch_id": event.branch.id,
                "branch_name": event.branch.name,
                "date": event.date or "",
                "movie_id": movie.id,
                "movie_name": movie.name,
                "title": titles.get(movie.name) or movie.name,
                "line": _event_line(event, titles.get(movie.name)),
                "showtime": showtime.time if showtime else "",
                "hall_type": showtime.hall_type if showtime else "",
                "times": times,
                "booking_url": event.booking_url
                or (showtime.booking_url if showtime else None)
                or "",
                "poster_url": movie.poster_url or "",
                "duration_minutes": movie.duration_minutes,
                "rating": movie.rating,
                "language": movie.language,
                "synopsis": movie.synopsis,
                "trailer_url": movie.trailer_url,
                "imax_status": movie.imax_status,
            }
        )
    return choices


def _event_seats(event: DiscoveryEvent) -> int | None:
    """Seat count of the display session, when the provider exposes one."""

    seats = event.showtime.seats_available if event.showtime is not None else None
    return seats if seats and seats > 0 else None


def _event_text(
    event: DiscoveryEvent,
    title_override: str | None = None,
    opened_date: str | None = None,
    *,
    followup: str | None = None,
    sent_at: str | None = None,
) -> str:
    provider = event.branch.provider
    movie_name = (title_override or event.movie.name or "").strip()
    hall = _event_formats(event)
    seats = _event_seats(event)
    if event.kind == NEW_FORMAT_OPENED:
        text = strings.discovery_new_format(
            event.branch.name,
            event.date or "",
            list(event.formats),
            list(event.previous_formats),
            [
                (session.movie_name or event.movie.name or "", session.time)
                for session in event.sessions
            ],
            provider,
        )
        if sent_at:
            text += f"\n\n{strings.alert_sent_at(strings.format_clock(sent_at))}"
        if followup:
            text = f"{followup}\n\n{text}"
        return text
    if event.kind == "UPCOMING_MOVIE":
        text = strings.discovery_upcoming_released(
            movie_name, event.branch.name, event.date, hall, provider, seats
        )
    elif event.kind == "NEW_MOVIE":
        text = strings.discovery_new_movie(
            movie_name, event.branch.name, event.date, hall, provider, seats
        )
    elif event.kind == "NEW_DATE_OPENED":
        text = strings.discovery_new_date(
            movie_name, event.branch.name, event.date or "", provider, hall, seats
        )
    elif event.kind == BOOKING_OPENED:
        copy = (
            strings.discovery_booking_reopened
            if event.reopened
            else strings.discovery_booking_opened
        )
        text = copy(
            movie_name,
            event.branch.name,
            event.date or "",
            list(event.times or ((event.showtime.time,) if event.showtime else ())),
            provider,
            hall,
            opened_date,
        )
    else:
        text = strings.discovery_new_showtimes(
            movie_name,
            event.branch.name,
            event.date or "",
            list(event.times or ((event.showtime.time,) if event.showtime else ())),
            provider,
            hall,
            seats,
        )
    facts = strings.movie_facts(
        event.movie.duration_minutes, event.movie.rating, event.movie.language
    )
    if facts:
        text += f"\n\n{facts}"
    synopsis = strings.synopsis_line(event.movie.synopsis)
    if synopsis:
        text += f"\n\n{synopsis}"
    imax = strings.imax_line(event.movie.imax_status)
    if imax:
        text += f"\n\n{imax}"
    if sent_at:
        text += f"\n\n{strings.alert_sent_at(strings.format_clock(sent_at))}"
    if followup:
        text = f"{followup}\n\n{text}"
    return text


def _event_line(
    event: DiscoveryEvent,
    title_override: str | None = None,
    opened_date: str | None = None,
    *,
    multiline: bool = False,
) -> str:
    name = title_override or event.movie.name
    hall = _event_formats(event)
    if event.kind == NEW_FORMAT_OPENED:
        return strings.discovery_line_new_format(
            event.branch.name,
            event.date or "",
            list(event.formats),
            list(event.previous_formats),
            multiline=multiline,
        )
    if event.kind == "UPCOMING_MOVIE":
        return strings.discovery_line_upcoming(name, hall, multiline=multiline)
    if event.kind == "NEW_MOVIE":
        return strings.discovery_line_new_movie(name, hall, multiline=multiline)
    if event.kind == "NEW_DATE_OPENED":
        return strings.discovery_line_new_date(
            name, event.date or "", hall, multiline=multiline
        )
    if event.kind == BOOKING_OPENED:
        copy = (
            strings.discovery_line_booking_reopened
            if event.reopened
            else strings.discovery_line_booking_opened
        )
        return copy(
            name,
            event.times or (),
            hall,
            date_text=event.date,
            opened_date=opened_date,
            multiline=multiline,
        )
    return strings.discovery_line_new_showtimes(
        name,
        event.times or (),
        hall,
        date_text=event.date,
        multiline=multiline,
    )


def _digest_page(
    events: list[DiscoveryEvent],
    titles: dict[str, str],
    opened_date: str | None = None,
) -> tuple[list[DiscoveryEvent], list[str]]:
    """Pick the update cards that fit the photo-caption budget."""

    visible: list[DiscoveryEvent] = []
    lines: list[str] = []
    used = 0
    for event in events[:MAX_DIGEST_EVENTS]:
        line = _event_line(
            event,
            titles.get(event.movie.name),
            opened_date,
            multiline=True,
        )
        cost = len(line) + 4  # the wider gap between two cards
        if lines and used + cost > MAX_DIGEST_CHARS:
            break
        visible.append(event)
        lines.append(line)
        used += cost
    return visible, lines


def _paginate_events(
    events: list[DiscoveryEvent],
    titles: dict[str, str],
    opened_date: str | None = None,
) -> list[list[DiscoveryEvent]]:
    """Split every update into caption-sized pages, oldest page first."""

    pages: list[list[DiscoveryEvent]] = []
    remaining = list(events)
    while remaining:
        visible, _ = _digest_page(remaining, titles, opened_date)
        if not visible:
            # A single unusually long card still has to be delivered.
            visible = remaining[:1]
        pages.append(visible)
        remaining = remaining[len(visible) :]
    return pages
