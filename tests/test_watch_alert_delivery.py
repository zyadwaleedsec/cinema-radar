"""Watch alerts must reach every watcher, not just the first one on a target.

These tests pin the dedupe contract that broke in production: several people
can watch the same session, and one person receiving the alert must never
silence it for the others.  They also cover the intended behaviour inside one
user's account, where every overlapping watch gets its own message.
"""

from __future__ import annotations

from models import AVAILABLE, NOT_AVAILABLE, Showtime, WatchEvent
from scheduler import Scheduler
from watcher import (
    BOOKING_OPENED,
    NEW_DATE_OPENED,
    SEATS_AVAILABLE,
    Watcher,
    alert_dedupe_key,
)


class FakeProvider:
    name = "vox"

    def __init__(self, dates: list[str], showtimes: dict[str, list[Showtime]]) -> None:
        self.dates = dates
        self.showtimes = showtimes

    async def get_dates(self, branch_id):
        return list(self.dates)

    async def get_showtimes(self, branch_id, date, movie_id=None, force_refresh=False, ttl=None):
        return list(self.showtimes.get(date, []))


class FakeHttp:
    slowdown_factor = 1.0

    def target_multiplier(self, key):
        return 1.0


class FakeProviders:
    def __init__(self, provider):
        self.provider = provider

    def get(self, name):
        return self.provider


class RecordingNotifier:
    def __init__(self):
        self.events = []
        self.watch_ids: list[int] = []

    async def send_watch_alert(self, watch, event):
        self.watch_ids.append(int(watch["id"]))
        self.events.append(event)


def _showtime(
    date: str,
    status: str = AVAILABLE,
    hall: str = "MAX",
    *,
    time: str = "10:45",
    seats: int | None = None,
    booking_url: str | None = "https://example/booking/1",
) -> Showtime:
    if seats is None and status == AVAILABLE:
        seats = 4
    return Showtime(
        provider="vox",
        branch_id="almaza",
        date=date,
        movie_id="HO1",
        movie_name="Avengers",
        time=time,
        hall_type=hall,
        status=status,
        seats_available=seats,
        booking_url=booking_url,
        showtime_id=f"{date}-{time}-{hall}",
    )


async def _add_day_watch(db, telegram_id: int, date: str = "2026-12-20") -> int:
    user = await db.get_or_create_user(telegram_id, watch_limit=10)
    return await db.add_watch(
        user_id=int(user["id"]),
        provider="vox",
        branch_id="almaza",
        branch_name="Almaza",
        date=date,
        movie_id="HO1",
        movie_name="Avengers",
        showtime="10:45",
        hall_type="MAX",
        watch_limit=10,
        alert_mode="all",
    )


async def _add_all_dates_watch(
    db,
    telegram_id: int,
    *,
    hall: str = "*",
    alert_mode: str = "all",
) -> int:
    user = await db.get_or_create_user(telegram_id, watch_limit=10)
    return await db.add_watch(
        user_id=int(user["id"]),
        provider="vox",
        branch_id="almaza",
        branch_name="Almaza",
        date="*",
        movie_id="HO1",
        movie_name="Avengers",
        showtime="*",
        hall_type=hall,
        watch_limit=10,
        alert_mode=alert_mode,
        scope="movie_all_dates",
    )


def _watcher(settings, db, cache, clock, provider, notifier):
    return Watcher(
        settings,
        db,
        cache,
        Scheduler(settings, clock),
        FakeProviders(provider),
        FakeHttp(),
        notifier=notifier,
        clock=clock,
        sleep=clock.sleep,
    )


def _watch_row(user_id: int, **overrides) -> dict:
    row = {
        "id": user_id * 10,
        "user_id": user_id,
        "provider": "vox",
        "branch_id": "almaza",
        "date": "2026-12-20",
        "movie_id": "HO1",
    }
    row.update(overrides)
    return row


def test_alert_dedupe_key_is_scoped_to_each_watch():
    event = WatchEvent(kind=BOOKING_OPENED, showtime=_showtime("2026-12-20"))
    first_watch = _watch_row(7, id=10)
    second_watch = _watch_row(7, id=11)

    assert alert_dedupe_key(first_watch, event) != alert_dedupe_key(second_watch, event)


def test_alert_dedupe_key_separates_overlapping_watches_of_one_user():
    event = WatchEvent(kind=BOOKING_OPENED, showtime=_showtime("2026-12-20"))
    day_watch = _watch_row(7, id=10)
    all_dates_watch = _watch_row(7, id=11, branch_id="*", date="*")

    assert alert_dedupe_key(day_watch, event) != alert_dedupe_key(all_dates_watch, event)


def test_alert_dedupe_key_keeps_days_formats_and_event_kinds_apart():
    watch = _watch_row(7)
    first_day = WatchEvent(kind=BOOKING_OPENED, showtime=_showtime("2026-12-20"))
    second_day = WatchEvent(kind=BOOKING_OPENED, showtime=_showtime("2026-12-21"))
    other_format = WatchEvent(kind=BOOKING_OPENED, showtime=_showtime("2026-12-20", hall="IMAX"))
    other_kind = WatchEvent(kind=SEATS_AVAILABLE, showtime=_showtime("2026-12-20"))

    keys = {
        alert_dedupe_key(watch, event)
        for event in (first_day, second_day, other_format, other_kind)
    }
    assert len(keys) == 4


async def test_two_day_watches_on_the_same_session_both_get_the_booking_alert(
    db, cache, test_settings, clock
):
    date = "2026-12-20"
    provider = FakeProvider(
        [date],
        {date: [_showtime(date, NOT_AVAILABLE, seats=None, booking_url=None)]},
    )
    notifier = RecordingNotifier()
    watcher = _watcher(test_settings, db, cache, clock, provider, notifier)
    first = await _add_day_watch(db, 950, date)
    second = await _add_day_watch(db, 951, date)

    assert await watcher.run_once(now=clock()) == 0
    assert notifier.events == []

    provider.showtimes[date] = [_showtime(date, AVAILABLE, seats=4)]
    clock.advance(2000)
    assert await watcher.run_once(now=clock()) == 2
    assert [event.kind for event in notifier.events] == [BOOKING_OPENED, BOOKING_OPENED]
    assert set(notifier.watch_ids) == {first, second}


async def test_two_all_dates_watches_both_get_the_new_day_alert(db, cache, test_settings, clock):
    first_date, second_date, new_date = "2026-12-20", "2026-12-21", "2026-12-22"
    provider = FakeProvider(
        [first_date, second_date],
        {
            first_date: [_showtime(first_date)],
            second_date: [_showtime(second_date)],
        },
    )
    notifier = RecordingNotifier()
    watcher = _watcher(test_settings, db, cache, clock, provider, notifier)
    first = await _add_all_dates_watch(db, 950, alert_mode="new_date")
    second = await _add_all_dates_watch(db, 951, alert_mode="new_date")

    assert await watcher.run_once(now=clock()) == 0
    assert notifier.events == []
    clock.advance(100)
    await watcher.sync_targets()

    provider.dates = [first_date, second_date, new_date]
    provider.showtimes[new_date] = [_showtime(new_date)]
    clock.advance(2000)
    assert await watcher.run_once(now=clock()) == 2
    assert [event.kind for event in notifier.events] == [NEW_DATE_OPENED, NEW_DATE_OPENED]
    assert set(notifier.watch_ids) == {first, second}


async def test_overlapping_watches_for_one_user_each_get_their_own_message(
    db, cache, test_settings, clock
):
    date = "2026-12-20"
    provider = FakeProvider([date], {date: [_showtime(date, AVAILABLE, seats=0)]})
    notifier = RecordingNotifier()
    watcher = _watcher(test_settings, db, cache, clock, provider, notifier)
    day_watch = await _add_day_watch(db, 950, date)
    all_dates_watch = await _add_all_dates_watch(db, 950)
    assert day_watch != all_dates_watch

    assert await watcher.run_once(now=clock()) == 0
    assert notifier.events == []
    clock.advance(100)
    await watcher.sync_targets()

    provider.showtimes[date] = [_showtime(date, AVAILABLE, seats=2)]
    clock.advance(2000)
    assert await watcher.run_once(now=clock()) == 2
    assert [event.kind for event in notifier.events] == [SEATS_AVAILABLE, SEATS_AVAILABLE]
    assert set(notifier.watch_ids) == {day_watch, all_dates_watch}
