"""Telegram delivery: one shared limiter for watch alerts and broadcasts."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from aiogram.types import FSInputFile

import i18n
import strings
from config import Settings
from db import Database
from http_client import TokenBucket
from keyboards import watch_alert_keyboard, watch_expired_keyboard
from links import branch_showtimes_url, watch_cinema_url, watch_movie_url
from metadata import display_language
from models import SOLD_OUT, Branch, alert_hall_rank
from timeutil import clock_from_iso, clock_text, today_iso

logger = logging.getLogger(__name__)

#: Telegram rejects photo captions longer than 1024 characters.  Leave a small
#: margin so a truncated HTML entity cannot tip a card over the limit.
MAX_PHOTO_CAPTION = 1000

#: An inline keyboard is capped at 100 buttons.  Leave room for the day page,
#: manage, trailer, snooze and remove controls; a day never gets near this.
MAX_SESSION_BUTTONS = 48


def _session_groups(sessions: Any) -> list[tuple[str | None, list[Any]]]:
    """Group a day's sessions by hall, in card order, times ascending.

    The card and the keyboard both read from this one grouping so the headings
    and the button order can never disagree.
    """

    buckets: dict[str, list[Any]] = {}
    for session in sessions:
        buckets.setdefault(str(session.hall_type or ""), []).append(session)
    ordered = sorted(
        buckets.items(),
        key=lambda item: (
            alert_hall_rank(item[0]),
            min(session.time for session in item[1]),
            item[0],
        ),
    )
    return [
        (hall or None, sorted(shows, key=lambda session: session.time))
        for hall, shows in ordered
    ]


class UserBlocked(Exception):
    def __init__(self, chat_id: int | str) -> None:
        super().__init__(f"Bot blocked by {chat_id}")
        self.chat_id = chat_id


def _is_retry_after(exc: Exception) -> bool:
    return exc.__class__.__name__ in {"TelegramRetryAfter", "RetryAfter"}


def _is_forbidden(exc: Exception) -> bool:
    return (
        exc.__class__.__name__
        in {
            "TelegramForbiddenError",
            "TelegramBadRequest",
            "Forbidden",
        }
        and "blocked" in str(exc).lower()
    )


def _photo_source(photo: Any) -> Any:
    """Upload a bundled image from disk; pass URLs and Telegram file ids through."""

    if isinstance(photo, (str, os.PathLike)):
        path = os.fspath(photo)
        if os.path.isfile(path):
            return FSInputFile(path)
    return photo


def _alert_link(
    watch: dict[str, Any],
    fallback_url: str | None,
    multiple: bool,
    date: str | None = None,
) -> tuple[str | None, str | None]:
    """Pick the card's link.

    A single-session card keeps the exact booking link, even for a movie-wide
    watch: clicking it must land on the showtime named on the card, not on
    another day whose session is already full.  A card that covers several
    screenings must not deep-link to one of them: the reader would land in a
    single showtime and never see the rest.  The branch's day page keeps every
    session in one place, uses the event's own day (a movie-wide watch stores
    ``date="*"``), and can never point at a different cinema.  The movie page
    is the fallback when the branch page is unavailable.
    """

    lang = i18n.current_language()
    if not multiple and fallback_url:
        return fallback_url, None
    provider = str(watch.get("provider") or "").strip()
    branch_id = str(watch.get("branch_id") or "").strip()
    if provider and branch_id:
        branch = Branch(
            id=branch_id,
            name=str(watch.get("branch_name") or ""),
            provider=provider,
        )
        day_url = branch_showtimes_url(
            branch, str(date or watch.get("date") or ""), lang
        )
        if day_url:
            return day_url, strings.BTN_ALL_SHOWTIMES_LINK
    if not multiple:
        return fallback_url, None
    movie_url = watch_movie_url(watch, lang)
    if movie_url:
        return movie_url, strings.BTN_ALL_SHOWTIMES_LINK
    cinema_url = watch_cinema_url(watch, lang)
    if cinema_url:
        return cinema_url, strings.BTN_CINEMA_PAGE
    return fallback_url, None


class TelegramSender:
    """Global ~25 msg/s plus 1 msg/s per chat, with RetryAfter handling."""

    def __init__(
        self,
        bot: Any,
        settings: Settings,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.bot = bot
        self.settings = settings
        self._clock = clock
        self._sleep = sleep
        self._bucket = TokenBucket(
            settings.telegram_rate_per_second,
            # Capacity 1 keeps the *sliding* one-second window at or below the
            # configured rate (a larger burst would allow rate+1 in a window).
            capacity=1.0,
            clock=clock,
            sleep=sleep,
        )
        self._last_chat_send: dict[int | str, float] = {}
        self._last_chat_sweep = self._clock()
        self._chat_lock = asyncio.Lock()
        self.sent = 0

    async def _wait_chat(self, chat_id: int | str) -> None:
        interval = 1.0 / max(self.settings.telegram_per_chat_per_second, 0.01)
        async with self._chat_lock:
            now = self._clock()
            if now - self._last_chat_sweep > 300:
                self._last_chat_sweep = now
                self._last_chat_send = {
                    chat_id: sent_at
                    for chat_id, sent_at in self._last_chat_send.items()
                    if now - sent_at < 60
                }
            last = self._last_chat_send.get(chat_id)
            if last is not None:
                wait = interval - (now - last)
                if wait > 0:
                    await self._sleep(wait)
            self._last_chat_send[chat_id] = self._clock()

    async def send(
        self,
        chat_id: int | str,
        text: str,
        reply_markup: Any | None = None,
        parse_mode: str | None = "HTML",
        disable_web_page_preview: bool = True,
        photo_url: Any | None = None,
    ) -> Any:
        await self._bucket.acquire()
        await self._wait_chat(chat_id)
        send_photo = getattr(self.bot, "send_photo", None)
        source = _photo_source(photo_url)
        if source is not None and send_photo is not None:
            try:
                message = await send_photo(
                    chat_id=chat_id,
                    photo=source,
                    caption=text,
                    reply_markup=reply_markup,
                    parse_mode=parse_mode,
                )
                self.sent += 1
                return message
            except Exception as exc:
                if _is_retry_after(exc):
                    retry_after = float(getattr(exc, "retry_after", 1) or 1)
                    logger.warning("Telegram flood limit: waiting %ss", retry_after)
                    await self._sleep(retry_after)
                elif _is_forbidden(exc):
                    raise UserBlocked(chat_id) from exc
                else:
                    # Telegram may reject a poster URL (expired, blocked, too
                    # large).  The alert text still matters, so fall back.
                    logger.warning("sendPhoto failed (%s); falling back to text", exc)
        attempts = 2
        for attempt in range(attempts):
            try:
                message = await self.bot.send_message(
                    chat_id=chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode=parse_mode,
                    disable_web_page_preview=disable_web_page_preview,
                )
                self.sent += 1
                return message
            except Exception as exc:
                if _is_retry_after(exc):
                    retry_after = float(getattr(exc, "retry_after", 1) or 1)
                    logger.warning("Telegram flood limit: waiting %ss", retry_after)
                    await self._sleep(retry_after)
                    if attempt + 1 < attempts:
                        continue
                if _is_forbidden(exc):
                    raise UserBlocked(chat_id) from exc
                raise


class Notifier:
    def __init__(
        self,
        sender: TelegramSender,
        db: Database,
        settings: Settings,
        metadata: Any | None = None,
        posters: Any | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.sender = sender
        self.db = db
        self.settings = settings
        self.metadata = metadata
        self.posters = posters
        self._clock = clock
        self.bot_username = settings.bot_username

    def manage_url(self, watch_id: int) -> str | None:
        if not self.bot_username:
            return None
        return f"https://t.me/{self.bot_username}?start=w{watch_id}"

    async def _localized_title(self, watch: dict[str, Any]) -> str | None:
        """Arabic title for this recipient, or ``None`` to keep the provider's."""

        if self.metadata is None:
            return None
        language = display_language(watch.get("lang"))
        if not language:
            return None
        title = str(watch.get("movie_name") or "").strip()
        if not title:
            return None
        try:
            movie = await self.metadata.localize(title, language=language)
        except Exception:
            return None
        return movie.title if movie is not None else None

    async def _poster(self, watch: dict[str, Any]) -> str | None:
        """Resolve artwork for a watch, filling legacy rows that never stored it.

        Older watches can have no ``poster_url`` (they predate the column, or
        their movie details fetch failed).  Resolving on demand means those
        alerts finally arrive as picture cards too; the URL is written back so
        the lookup happens once.
        """

        stored = str(watch.get("poster_url") or "").strip()
        if stored:
            return stored
        title = str(watch.get("movie_name") or "").strip()
        if not title or self.posters is None:
            return None
        try:
            url = await self.posters.url(title)
        except Exception:
            logger.warning("Could not resolve a poster for watch %s", watch.get("id"))
            return None
        if not url:
            return None
        watch["poster_url"] = url
        watch_id = watch.get("id")
        if watch_id is not None:
            try:
                await self.db.set_watch_poster(int(watch_id), url)
            except Exception:
                logger.warning("Could not store the poster for watch %s", watch_id)
        return url

    async def send_watch_alert(self, watch: dict[str, Any], event: Any) -> None:
        title = await self._localized_title(watch)
        poster = await self._poster(watch)
        now = self._clock()
        sent_at = clock_text(now, self.settings.timezone)
        previous_clock = await self._previous_alert_clock(watch, now)
        telegram_id = int(watch["telegram_id"])
        with i18n.use(watch.get("lang")):
            followup = (
                strings.alert_followup(strings.format_clock(previous_clock))
                if previous_clock
                else None
            )
            text, keyboard = self._watch_alert_payload(
                watch,
                event,
                title_override=title,
                followup=followup,
                sent_at=sent_at,
            )
            brand = strings.cinema_name(watch.get("provider")) if watch.get("provider") else ""
            if brand:
                text = f"🎬 ({brand})\n\n{text}"
        if poster:
            if event.kind == "NEW_DATE_OPENED" and len(text) > MAX_PHOTO_CAPTION:
                # A new-day card lists every hall and showtime; clipping it to
                # fit a photo caption would silently drop the rest of the day,
                # so the card goes out as text instead.
                poster = None
            else:
                text = strings.truncate(text, MAX_PHOTO_CAPTION)
        try:
            await self.sender.send(telegram_id, text, keyboard, photo_url=poster)
        except UserBlocked:
            await self._deactivate(telegram_id)
            logger.info("Deactivated blocked user %s", watch["telegram_id"])
            raise
        await self._remember_alert(watch, event, now)

    async def _previous_alert_clock(
        self, watch: dict[str, Any], now: float
    ) -> str | None:
        """Local send time of a recent alert about this same movie, if any."""

        if self.db is None or not watch.get("movie_id"):
            return None
        since = (
            datetime.fromtimestamp(now, tz=UTC)
            - timedelta(seconds=self.settings.alert_followup_window)
        ).isoformat(timespec="seconds")
        try:
            previous = await self.db.previous_alert_for_movie(
                int(watch["telegram_id"]),
                watch.get("provider"),
                watch.get("movie_id"),
                since,
            )
        except Exception:
            logger.warning("Could not read the alert history for %s", watch.get("id"))
            return None
        if not previous:
            return None
        return clock_from_iso(previous.get("sent_at"), self.settings.timezone)

    async def _remember_alert(self, watch: dict[str, Any], event: Any, now: float) -> None:
        if self.db is None:
            return
        try:
            await self.db.record_alert(
                int(watch["telegram_id"]),
                watch.get("provider"),
                watch.get("movie_id"),
                watch.get("movie_name"),
                getattr(event, "kind", None),
                at=datetime.fromtimestamp(now, tz=UTC).isoformat(timespec="seconds"),
            )
        except Exception:
            logger.warning("Could not store the alert history for %s", watch.get("id"))

    def _watch_alert_payload(
        self,
        watch: dict[str, Any],
        event: Any,
        title_override: str | None = None,
        *,
        followup: str | None = None,
        sent_at: str | None = None,
    ) -> tuple[str, Any]:
        showtime = event.showtime
        movie_title = (
            title_override or showtime.movie_name or watch.get("movie_name") or ""
        ).strip()
        movie_scope = (watch.get("scope") or "showtime") in {"movie", "movie_all_dates"}
        times = list(event.times or ())
        sessions = tuple(getattr(event, "sessions", ()) or ())
        opened_date = today_iso(self.settings.timezone)
        if event.kind == "NEW_DATE_OPENED":
            if sessions:
                groups = _session_groups(sessions)
                text = strings.alert_new_date(
                    movie_title,
                    watch["branch_name"],
                    showtime.date,
                    [
                        (hall, [session.time for session in shows])
                        for hall, shows in groups
                    ],
                )
            else:
                text = strings.alert_new_date(
                    movie_title,
                    watch["branch_name"],
                    showtime.date,
                    [(showtime.hall_type, times)],
                )
        elif event.kind == "BOOKING_OPENED":
            if getattr(event, "reopened", False):
                # The session was bookable before, sold out, and now has seats
                # again.  Use the refund copy instead of "booking opened".
                if movie_scope and len(times) > 1:
                    text = strings.alert_movie_seats_available(
                        movie_title,
                        watch["branch_name"],
                        showtime.date,
                        times,
                        event.seats_available,
                        previous_status=SOLD_OUT,
                    )
                else:
                    text = strings.alert_seats_available(
                        movie_title,
                        showtime.hall_type,
                        showtime.time,
                        watch["branch_name"],
                        event.seats_available,
                        showtime.date,
                        previous_status=SOLD_OUT,
                    )
            elif movie_scope and len(times) > 1:
                text = strings.alert_movie_booking_opened(
                    movie_title,
                    watch["branch_name"],
                    showtime.date,
                    times,
                    event.seats_available,
                    opened_date,
                )
            else:
                text = strings.alert_booking_opened(
                    movie_title,
                    showtime.hall_type,
                    showtime.time,
                    watch["branch_name"],
                    event.seats_available,
                    showtime.date,
                    opened_date,
                )
        elif event.kind == "SEATS_AVAILABLE":
            if movie_scope and len(times) > 1:
                text = strings.alert_movie_seats_available(
                    movie_title,
                    watch["branch_name"],
                    showtime.date,
                    times,
                    event.seats_available,
                    previous_status=event.previous_status,
                )
            else:
                text = strings.alert_seats_available(
                    movie_title,
                    showtime.hall_type,
                    showtime.time,
                    watch["branch_name"],
                    event.seats_available,
                    showtime.date,
                    previous_status=event.previous_status,
                )
        elif (watch.get("alert_mode") or "all") == "opening":
            # Scene lists a session only once it can be booked, so a new
            # session is the booking opening.  Keep the copy matched to the
            # mode the user picked.
            if movie_scope and len(times) > 1:
                text = strings.alert_movie_booking_opened(
                    movie_title,
                    watch["branch_name"],
                    showtime.date,
                    times,
                    event.seats_available,
                    opened_date,
                )
            else:
                text = strings.alert_booking_opened(
                    movie_title,
                    showtime.hall_type,
                    showtime.time,
                    watch["branch_name"],
                    event.seats_available,
                    showtime.date,
                    opened_date,
                )
        else:
            text = strings.alert_new_showtimes(
                movie_title,
                watch["branch_name"],
                showtime.date,
                list(event.times or (showtime.time,)),
                event.seats_available,
            )
        facts = strings.movie_facts(
            watch.get("duration_minutes"), watch.get("rating"), watch.get("language")
        )
        if facts:
            text += f"\n\n{facts}"
        synopsis = strings.synopsis_line(watch.get("synopsis"))
        if synopsis:
            text += f"\n\n{synopsis}"
        imax = strings.imax_line(watch.get("imax_status"))
        if imax:
            text += f"\n\n{imax}"
        if sent_at:
            text += f"\n\n{strings.alert_sent_at(strings.format_clock(sent_at))}"
        text += f"\n\n<i>{strings.alert_footer()}</i>"
        if followup:
            text = f"{followup}\n\n{text}"
        # One main link per alert, plus an exact button for every session the
        # card names.  A single session keeps its exact booking link.  Several
        # sessions share the event day's page so none of them is hidden, and
        # each one also gets its own button so the reader can open exactly the
        # show they picked instead of hunting for it on the day page.
        lang = i18n.current_language()
        multiple = len(set(times)) > 1 or len(
            {(session.time, session.hall_type) for session in sessions}
        ) > 1
        session_buttons: list[tuple[str, str]] = []
        if event.kind == "NEW_DATE_OPENED" or (multiple and len(sessions) > 1):
            session_buttons = [
                (
                    strings.session_button_label(session.time, hall),
                    str(session.booking_url),
                )
                for hall, shows in _session_groups(
                    [
                        session
                        for session in sessions
                        if session.booking_url and session.status != SOLD_OUT
                    ]
                )
                for session in shows
            ][:MAX_SESSION_BUTTONS]
        if event.kind == "NEW_DATE_OPENED":
            # A whole new day gets a day-page safety net even when it holds a
            # single session.
            booking_url = branch_showtimes_url(
                Branch(
                    id=str(watch.get("branch_id") or ""),
                    name=str(watch.get("branch_name") or ""),
                    provider=str(watch.get("provider") or ""),
                ),
                showtime.date,
                lang,
            ) or watch_movie_url(watch, lang) or watch_cinema_url(watch, lang)
            booking_label = strings.BTN_ALL_SHOWTIMES_LINK
        else:
            # A movie-wide watch still points at the exact session when the
            # card names only one.  ``times`` is empty on a single-showtime
            # event, so count the sessions as well.
            booking_url, booking_label = _alert_link(
                watch,
                showtime.booking_url if showtime.status != SOLD_OUT else None,
                multiple,
                date=showtime.date,
            )
        keyboard = watch_alert_keyboard(
            int(watch["id"]),
            booking_url,
            watch.get("trailer_url"),
            self.manage_url(int(watch["id"])),
            booking_label=booking_label,
            sessions=session_buttons or None,
        )
        return text, keyboard

    async def send_watch_reminder(self, watch: dict[str, Any]) -> None:
        title = await self._localized_title(watch)
        poster = await self._poster(watch)
        with i18n.use(watch.get("lang")):
            text = self._watch_reminder_text(watch, title_override=title)
            brand = strings.cinema_name(watch.get("provider")) if watch.get("provider") else ""
            if brand:
                text = f"🎬 ({brand})\n\n{text}"
            multiple = (watch.get("scope") or "showtime") in {"movie", "movie_all_dates"}
            booking_url, booking_label = _alert_link(
                watch, watch.get("booking_url"), multiple, date=watch.get("date")
            )
            keyboard = watch_alert_keyboard(
                int(watch["id"]),
                booking_url,
                watch.get("trailer_url"),
                self.manage_url(int(watch["id"])),
                booking_label=booking_label,
            )
        if poster:
            text = strings.truncate(text, MAX_PHOTO_CAPTION)
        try:
            await self.sender.send(
                int(watch["telegram_id"]),
                text,
                keyboard,
                photo_url=poster,
            )
        except UserBlocked:
            await self._deactivate(int(watch["telegram_id"]))
            logger.info("Deactivated blocked user %s", watch["telegram_id"])
            raise

    def _watch_reminder_text(self, watch: dict[str, Any], title_override: str | None = None) -> str:
        text = strings.watch_reminder(
            title_override or watch["movie_name"],
            watch["branch_name"],
            watch["date"],
            watch["showtime"],
            watch["hall_type"],
            watch.get("last_status") or "UNKNOWN",
            watch.get("last_seats"),
            watch.get("scope"),
            watch.get("alert_mode"),
        )
        facts = strings.movie_facts(
            watch.get("duration_minutes"), watch.get("rating"), watch.get("language")
        )
        if facts:
            text += f"\n\n\n{facts}"
        synopsis = strings.synopsis_line(watch.get("synopsis"))
        if synopsis:
            text += f"\n\n\n{synopsis}"
        imax = strings.imax_line(watch.get("imax_status"))
        if imax:
            text += f"\n\n\n{imax}"
        return text

    async def send_watch_expired(self, telegram_id: int, watches: list[dict[str, Any]]) -> None:
        """One grouped cleanup notice per user, no matter how many watches ended."""

        lang = watches[0].get("lang") if watches else None
        if not lang:
            user = await self.db.get_user(telegram_id)
            lang = (user or {}).get("lang")
        with i18n.use(lang):
            rows = [
                strings.watch_expired_row(
                    watch["movie_name"],
                    watch["branch_name"],
                    str(watch.get("date") or ""),
                    str(watch.get("showtime") or ""),
                )
                for watch in watches[:15]
            ]
            text = strings.watch_expired_summary(rows, more=max(0, len(watches) - 15))
            keyboard = watch_expired_keyboard()
        try:
            await self.sender.send(telegram_id, text, keyboard)
        except UserBlocked:
            await self._deactivate(telegram_id)
            logger.info("Deactivated blocked user %s", telegram_id)
            raise

    async def send_admin(self, text: str | Callable[[], str]) -> None:
        """Send an operator message in the admin's own language.

        A callable is preferred: it is evaluated here so the text is built under
        the admin's catalog even when the caller runs in a background task.
        """

        if not self.settings.admin_id:
            return
        with i18n.use(i18n.admin_language()):
            body = text() if callable(text) else text
        try:
            await self.sender.send(self.settings.admin_id, body)
        except Exception:
            logger.exception("Could not send admin message")

    async def _deactivate(self, telegram_id: int) -> None:
        await self.db.deactivate_watches_for_telegram(telegram_id)
        await self.db.deactivate_subscription_for_telegram(telegram_id)
