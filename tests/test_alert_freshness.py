"""Repeated alerts about one movie: always visibly newer, never a look-alike."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

import i18n
import strings
from broadcaster import Broadcaster
from models import AVAILABLE, Branch, DiscoveryEvent, Movie, Showtime, WatchEvent
from notifier import Notifier
from timeutil import clock_text


class RecordingSender:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def send(self, chat_id, text, reply_markup=None, photo_url=None, **kwargs) -> None:
        self.calls.append({"chat_id": chat_id, "text": text, "photo_url": photo_url})


def _showtime(time_value: str = "18:00") -> Showtime:
    return Showtime(
        provider="vox",
        branch_id="almaza",
        date="2026-12-16",
        movie_id="dune",
        movie_name="Dune",
        time=time_value,
        hall_type="MAX",
        status=AVAILABLE,
        seats_available=8,
        booking_url="https://example/booking/1",
    )


def _event(kind: str = "BOOKING_OPENED") -> WatchEvent:
    return WatchEvent(kind=kind, showtime=_showtime(), seats_available=8)


async def _watch(db) -> dict:
    user = await db.get_or_create_user(700, watch_limit=5)
    watch_id = await db.add_watch(
        user_id=int(user["id"]),
        provider="vox",
        branch_id="almaza",
        branch_name="Almaza",
        date="2026-12-16",
        movie_id="dune",
        movie_name="Dune",
        showtime="18:00",
        hall_type="MAX",
        watch_limit=5,
    )
    watch = await db.get_watch(watch_id)
    watch["telegram_id"] = 700
    watch["lang"] = "en"
    return watch


@pytest.mark.asyncio
async def test_alert_history_is_scoped_to_the_user_and_movie(db):
    await db.record_alert(
        700, "vox", "dune", "Dune", "BOOKING_OPENED", at="2026-11-12T10:00:00+00:00"
    )

    assert await db.previous_alert_for_movie(
        700, "vox", "dune", "2026-11-12T09:00:00+00:00"
    )
    assert (
        await db.previous_alert_for_movie(700, "vox", "dune", "2026-11-12T11:00:00+00:00")
        is None
    )
    assert (
        await db.previous_alert_for_movie(701, "vox", "dune", "2026-11-12T09:00:00+00:00")
        is None
    )
    assert (
        await db.previous_alert_for_movie(700, "vox", "arrival", "2026-11-12T09:00:00+00:00")
        is None
    )


@pytest.mark.asyncio
async def test_watch_alert_always_carries_the_send_time(db, test_settings, clock):
    i18n.set_language("en")
    try:
        watch = await _watch(db)
        sender = RecordingSender()
        notifier = Notifier(sender, db, test_settings, clock=clock)

        await notifier.send_watch_alert(watch, _event())

        text = sender.calls[0]["text"]
        assert strings.alert_sent_at(
            strings.format_clock(clock_text(clock(), test_settings.timezone))
        ) in text
        assert "New alert about the same movie" not in text
    finally:
        i18n.set_language("ar")


@pytest.mark.asyncio
async def test_second_watch_alert_says_it_is_newer_than_the_previous_one(
    db, test_settings, clock
):
    i18n.set_language("en")
    try:
        watch = await _watch(db)
        sender = RecordingSender()
        notifier = Notifier(sender, db, test_settings, clock=clock)

        await notifier.send_watch_alert(watch, _event())
        await notifier.send_watch_alert(watch, _event("NEW_SHOWTIMES"))

        second = sender.calls[1]["text"]
        assert "New alert about the same movie" in second
        assert (
            "The previous alert was at "
            f"{strings.format_clock(clock_text(clock(), test_settings.timezone))}"
        ) in second
    finally:
        i18n.set_language("ar")


@pytest.mark.asyncio
async def test_an_old_alert_is_not_foregrounded_as_a_follow_up(
    db, test_settings, clock
):
    i18n.set_language("en")
    try:
        watch = await _watch(db)
        await db.record_alert(
            700,
            "vox",
            "dune",
            "Dune",
            "BOOKING_OPENED",
            at=(
                datetime.fromtimestamp(
                    clock() - test_settings.alert_followup_window - 60, tz=UTC
                ).isoformat(timespec="seconds")
            ),
        )
        sender = RecordingSender()
        notifier = Notifier(sender, db, test_settings, clock=clock)

        await notifier.send_watch_alert(watch, _event())

        assert "New alert about the same movie" not in sender.calls[0]["text"]
    finally:
        i18n.set_language("ar")


def _discovery_event(kind: str = "NEW_SHOWTIMES") -> DiscoveryEvent:
    return DiscoveryEvent(
        kind=kind,
        branch=Branch("almaza", "Almaza", "vox"),
        movie=Movie("dune", "Dune", "dune"),
        date="2026-12-16",
        times=("21:30",),
        event_key=f"{kind}:almaza:dune:2026-12-16",
    )


@pytest.mark.asyncio
async def test_second_discovery_card_for_one_movie_is_marked_as_a_follow_up(
    db, test_settings, clock
):
    i18n.set_language("en")
    try:
        user = await db.get_or_create_user(960, watch_limit=test_settings.free_watch_limit)
        await db.set_user_language(960, "en")
        await db.upsert_subscription(
            int(user["id"]), [], ["NEW_SHOWTIMES"], None, True, delivery="instant"
        )
        sender = RecordingSender()
        broadcaster = Broadcaster(test_settings, db, sender, clock=clock)

        await broadcaster.process([_discovery_event()], now=clock())
        clock.advance(60)
        await broadcaster.process([_discovery_event()], now=clock())

        assert "Alert sent at" in sender.calls[0]["text"]
        assert "New alert about the same movie" not in sender.calls[0]["text"]
        assert "New alert about the same movie" in sender.calls[1]["text"]
    finally:
        i18n.set_language("ar")


def test_digest_names_the_time_it_was_sent():
    i18n.set_language("ar")
    try:
        text = strings.discovery_digest(
            "Madinaty", 2, ["a", "b"], "vox", sent_at="21:30"
        )
        assert "إشعار الساعة 9:30 م" in text
    finally:
        i18n.set_language("ar")


def test_follow_up_copy_is_explicit_and_localised():
    i18n.set_language("ar")
    arabic = strings.alert_followup("7:20 م")
    assert "إشعار جديد عن نفس الفيلم" in arabic
    assert "7:20 م" in arabic

    i18n.set_language("en")
    english = strings.alert_followup("7:20 PM")
    assert "New alert about the same movie" in english
    assert "7:20 PM" in english
    i18n.set_language("ar")


def test_clock_format_drops_the_after_midnight_note():
    i18n.set_language("ar")
    assert strings.format_clock("02:05") == "2:05 ص"
    i18n.set_language("en")
    assert strings.format_clock("02:05") == "2:05 AM"
    i18n.set_language("ar")
