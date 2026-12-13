"""Per-target scheduling and request coalescing."""

from __future__ import annotations

import random
from dataclasses import replace
from datetime import date as date_cls
from datetime import timedelta

import pytest

from models import AVAILABLE, SOLD_OUT, Showtime, TargetKey
from scheduler import Scheduler, expected_opening_for
from timeutil import today_iso
from watcher import Watcher


class FakeProvider:
    name = "vox"

    def __init__(self) -> None:
        self.calls = 0

    async def get_showtimes(self, branch_id, date, movie_id=None, force_refresh=False, ttl=None):
        self.calls += 1
        return [
            Showtime(
                provider="vox",
                branch_id=branch_id,
                date=date,
                movie_id="HO1",
                movie_name="Movie",
                time="10:45",
                hall_type="MAX",
                status=AVAILABLE,
                booking_url="https://example/booking/1",
                showtime_id=f"{date}-1",
            )
        ]


class TwoMovieProvider:
    name = "vox"

    def __init__(self) -> None:
        self.calls = 0

    async def get_showtimes(self, branch_id, date, movie_id=None, force_refresh=False, ttl=None):
        self.calls += 1
        return [
            Showtime(
                provider="vox",
                branch_id=branch_id,
                date=date,
                movie_id=movie,
                movie_name=f"Movie {movie}",
                time="10:45",
                hall_type="MAX",
                status=AVAILABLE,
                booking_url=f"https://example/booking/{movie}",
                showtime_id=f"{date}-{movie}",
            )
            for movie in ("HO1", "HO2")
        ]


class FakeHttp:
    slowdown_factor = 1.0

    def target_multiplier(self, key):
        return 1.0


class FakeProviders:
    def __init__(self, provider):
        self.provider = provider

    def get(self, name):
        return self.provider


class FakeDates:
    def __init__(self, dates):
        self.dates = dates
        self.calls = 0

    async def get_dates(self, branch_id):
        self.calls += 1
        return self.dates


class FastDates(FakeDates):
    dates_refresh = 30.0

    def __init__(self, dates):
        super().__init__(dates)
        self.forced = 0

    async def get_dates(self, branch_id, force_refresh=False):
        self.calls += 1
        if force_refresh:
            self.forced += 1
        return self.dates


class FakeDatesProviders:
    def __init__(self, providers):
        self._providers = providers

    def get(self, name):
        return self._providers[name]


class FakeNotifier:
    def __init__(self):
        self.sent = 0

    async def send_watch_alert(self, watch, event):
        self.sent += 1


@pytest.mark.asyncio
async def test_1000_watchers_20_targets_make_20_requests(db, cache, test_settings, clock):
    provider = FakeProvider()
    http = FakeHttp()
    scheduler = Scheduler(test_settings, clock)
    notifier = FakeNotifier()
    watcher = Watcher(
        test_settings,
        db,
        cache,
        scheduler,
        FakeProviders(provider),
        http,
        notifier=notifier,
        clock=clock,
        sleep=clock.sleep,
    )

    # 50 users x 20 targets = 1000 watchers.
    for u in range(50):
        user = await db.get_or_create_user(10_000 + u, watch_limit=25)
        for d in range(20):
            date = f"2027-01-{1 + d:02d}"
            await db.add_watch(
                user_id=int(user["id"]),
                provider="vox",
                branch_id="almaza",
                branch_name="Almaza",
                date=date,
                movie_id="HO1",
                movie_name="Movie",
                showtime="10:45",
                hall_type="MAX",
                watch_limit=25,
            )

    await watcher.sync_targets()
    assert len(scheduler) == 20
    clock.advance(1000)
    sent = await watcher.run_once(now=clock())
    assert sent == 0
    assert provider.calls == 20
    assert notifier.sent == 0
    assert len(scheduler) == 20


async def test_run_once_reconciles_at_the_configured_cadence(db, cache, test_settings, clock):
    scheduler = Scheduler(test_settings, clock)
    watcher = Watcher(
        test_settings,
        db,
        cache,
        scheduler,
        FakeProviders(FakeProvider()),
        FakeHttp(),
        notifier=FakeNotifier(),
        clock=clock,
        sleep=clock.sleep,
    )
    calls = 0
    sync = watcher.sync_targets

    async def counting_sync():
        nonlocal calls
        calls += 1
        return await sync()

    watcher.sync_targets = counting_sync

    await watcher.run_once(now=clock())
    assert calls == 1

    # A one-second tick must not re-scan the whole watch table.
    clock.advance(test_settings.watcher_tick)
    await watcher.run_once(now=clock())
    assert calls == 1

    clock.advance(test_settings.watcher_sync_interval)
    await watcher.run_once(now=clock())
    assert calls == 2


async def test_branch_dates_cache_is_scoped_by_provider(db, cache, test_settings, clock):
    vox = FakeDates(["2026-12-01"])
    renaissance = FakeDates(["2026-12-02"])
    watcher = Watcher(
        test_settings,
        db,
        cache,
        Scheduler(test_settings, clock),
        FakeDatesProviders({"vox": vox, "renaissance": renaissance}),
        FakeHttp(),
        clock=clock,
        sleep=clock.sleep,
    )

    assert await watcher._branch_dates("vox", "same-id") == ["2026-12-01"]
    assert await watcher._branch_dates("renaissance", "same-id") == ["2026-12-02"]
    assert vox.calls == 1 and renaissance.calls == 1


async def test_branch_dates_tolerates_a_provider_that_no_longer_exists(
    db, cache, test_settings, clock
):
    watcher = Watcher(
        test_settings,
        db,
        cache,
        Scheduler(test_settings, clock),
        FakeDatesProviders({}),
        FakeHttp(),
        clock=clock,
        sleep=clock.sleep,
    )

    assert await watcher._branch_dates("removed", "branch") == []


async def test_vox_date_strip_refreshes_on_the_provider_fast_lane(
    db, cache, test_settings, clock
):
    settings = replace(test_settings, all_dates_refresh=300)
    vox = FastDates(["2026-12-01"])
    watcher = Watcher(
        settings,
        db,
        cache,
        Scheduler(settings, clock),
        FakeDatesProviders({"vox": vox}),
        FakeHttp(),
        clock=clock,
        sleep=clock.sleep,
    )

    assert await watcher._branch_dates("vox", "almaza") == ["2026-12-01"]
    assert vox.forced == 1

    # Still inside the provider's 30-second lane: no second request.
    clock.advance(29)
    assert await watcher._branch_dates("vox", "almaza") == ["2026-12-01"]
    assert vox.calls == 1

    # Past the fast lane, a new day is visible long before the global
    # five-minute refresh would run.
    clock.advance(2)
    vox.dates = ["2026-12-01", "2026-12-02"]
    assert await watcher._branch_dates("vox", "almaza") == [
        "2026-12-01",
        "2026-12-02",
    ]
    assert vox.calls == 2
    assert vox.forced == 2


def test_soon_dates_get_the_fast_lane(test_settings):
    settings = replace(
        test_settings,
        poll_soon=30,
        poll_soon_days=1,
        poll_open_with_seats=45,
        poll_sold_out=60,
        poll_far_min=180,
        poll_far_max=300,
        poll_jitter=0.0,
        far_date_days=7,
    )
    scheduler = Scheduler(settings, lambda: 0.0, random.Random(0))
    today = date_cls.fromisoformat(today_iso(settings.timezone))

    def target(offset: int) -> TargetKey:
        return TargetKey(
            provider="vox",
            branch_id="b",
            date=(today + timedelta(days=offset)).isoformat(),
            movie_id="m",
        )

    # Today and tomorrow are checked every 30s even when sold out, so a
    # last-minute cancellation is caught before the show starts.
    assert scheduler.compute_interval(target(0), AVAILABLE) == 30.0
    assert scheduler.compute_interval(target(1), SOLD_OUT) == 30.0

    # A near-but-not-tomorrow date follows the normal status intervals.
    assert scheduler.compute_interval(target(3), AVAILABLE) == 45.0
    assert scheduler.compute_interval(target(3), SOLD_OUT) == 60.0

    # Dates beyond the far horizon slow down to the 3-5 minute band.
    far = scheduler.compute_interval(target(8), AVAILABLE)
    assert 180.0 <= far <= 300.0

def test_far_unbookable_dates_poll_faster(test_settings):
    settings = replace(
        test_settings,
        poll_soon_days=1,
        poll_far_min=180,
        poll_far_max=300,
        poll_far_waiting=90,
        poll_burst=10,
        poll_jitter=0.0,
        far_date_days=7,
    )
    scheduler = Scheduler(settings, lambda: 0.0, random.Random(0))
    today = date_cls.fromisoformat(today_iso(settings.timezone))
    far = TargetKey(
        provider="vox",
        branch_id="b",
        date=(today + timedelta(days=10)).isoformat(),
        movie_id="m",
    )

    # Sessions exist but cannot be booked yet: the far band is too slow.
    assert scheduler.compute_interval(far, AVAILABLE, bookable=False) == 90.0
    # A bookable far date keeps the normal 3-5 minute band.
    assert 180.0 <= scheduler.compute_interval(far, AVAILABLE, bookable=True) <= 300.0
    # Unknown bookability stays conservative.
    assert 180.0 <= scheduler.compute_interval(far, AVAILABLE) <= 300.0


def test_opening_window_burst_applies_to_far_dates(test_settings):
    settings = replace(
        test_settings,
        poll_soon_days=1,
        poll_far_min=180,
        poll_far_max=300,
        poll_far_waiting=90,
        poll_burst=10,
        poll_opening_window_minutes=90,
        poll_jitter=0.0,
        far_date_days=7,
    )
    scheduler = Scheduler(settings, lambda: 0.0, random.Random(0))
    today = date_cls.fromisoformat(today_iso(settings.timezone))
    date = (today + timedelta(days=10)).isoformat()
    far = TargetKey(provider="vox", branch_id="b", date=date, movie_id="m")
    expected = expected_opening_for(date, timezone=settings.timezone)
    now = expected.timestamp()

    assert scheduler.compute_interval(
        far, AVAILABLE, now=now, bookable=False, expected_open_at=expected
    ) == 10.0

    # Outside the window the faster-but-still-safe far-waiting cadence is used.
    outside = now + 3 * 3600
    assert scheduler.compute_interval(
        far, AVAILABLE, now=outside, bookable=False, expected_open_at=expected
    ) == 90.0


def test_hot_targets_get_a_faster_lane_and_a_two_week_horizon(test_settings):
    settings = replace(
        test_settings,
        poll_soon=10,
        poll_soon_days=1,
        poll_open_with_seats=60,
        poll_sold_out=80,
        poll_far_min=180,
        poll_far_max=300,
        poll_far_waiting=90,
        poll_burst=10,
        poll_jitter=0.0,
        far_date_days=7,
        poll_hot_watch_threshold=3,
        poll_hot_watch_speedup=0.5,
        poll_hot_watch_days=14,
    )
    scheduler = Scheduler(settings, lambda: 0.0, random.Random(0))
    today = date_cls.fromisoformat(today_iso(settings.timezone))

    def target(offset: int) -> TargetKey:
        return TargetKey(
            provider="vox",
            branch_id="b",
            date=(today + timedelta(days=offset)).isoformat(),
            movie_id="m",
        )

    near = target(3)
    assert scheduler.compute_interval(near, AVAILABLE) == 60.0
    assert scheduler.compute_interval(near, AVAILABLE, watchers=2) == 60.0
    assert scheduler.compute_interval(near, AVAILABLE, watchers=3) == 30.0

    # A hot date in the second week keeps the normal status lane, then halves
    # it, instead of dropping into the 3-5 minute far band.
    next_week = target(10)
    assert 180.0 <= scheduler.compute_interval(next_week, AVAILABLE) <= 300.0
    assert scheduler.compute_interval(next_week, AVAILABLE, watchers=3) == 30.0

    # The demand-aware lane never goes below eight seconds.
    assert scheduler.compute_interval(target(0), AVAILABLE, watchers=3) == 8.0


async def test_one_branch_page_serves_every_movie_target(
    db, cache, test_settings, clock
):
    settings = replace(test_settings, poll_fetch_share=10.0, poll_jitter=0.0)
    provider = TwoMovieProvider()
    watcher = Watcher(
        settings,
        db,
        cache,
        Scheduler(settings, clock),
        FakeProviders(provider),
        FakeHttp(),
        clock=clock,
        sleep=clock.sleep,
    )
    date = (date_cls.fromisoformat(today_iso(settings.timezone)) + timedelta(days=3)).isoformat()
    for offset, movie_id in enumerate(("HO1", "HO2")):
        user = await db.get_or_create_user(21_000 + offset, watch_limit=10)
        await db.add_watch(
            user_id=int(user["id"]),
            provider="vox",
            branch_id="b",
            branch_name="B",
            date=date,
            movie_id=movie_id,
            movie_name=f"Movie {movie_id}",
            showtime="10:45",
            hall_type="MAX",
            watch_limit=10,
        )

    first = TargetKey(provider="vox", branch_id="b", date=date, movie_id="HO1")
    second = TargetKey(provider="vox", branch_id="b", date=date, movie_id="HO2")

    # The first target downloads the branch/day page and serves both movies.
    await watcher._process_target_inner(first, now=1_000.0)
    assert provider.calls == 1
    await watcher._process_target_inner(second, now=1_003.0)
    assert provider.calls == 1

    # Once the share window passes, the next target fetches a fresh page.
    await watcher._process_target_inner(first, now=1_012.0)
    assert provider.calls == 2

    # Pages nobody can reuse are dropped instead of growing the memo forever.
    watcher._prune_fetch_memo(1_100.0)
    assert watcher._fetch_memo == {}


async def test_watcher_uses_the_live_watch_count_for_the_fast_lane(
    db, cache, test_settings, clock
):
    settings = replace(
        test_settings,
        poll_jitter=0.0,
        poll_open_with_seats=60,
        poll_hot_watch_threshold=3,
        poll_hot_watch_speedup=0.5,
        poll_hot_watch_days=14,
    )
    date = (date_cls.fromisoformat(today_iso(settings.timezone)) + timedelta(days=3)).isoformat()
    watcher = Watcher(
        settings,
        db,
        cache,
        Scheduler(settings, clock),
        FakeProviders(FakeProvider()),
        FakeHttp(),
        clock=clock,
        sleep=clock.sleep,
    )
    for offset in range(3):
        user = await db.get_or_create_user(20_000 + offset, watch_limit=10)
        await db.add_watch(
            user_id=int(user["id"]),
            provider="vox",
            branch_id="b",
            branch_name="B",
            date=date,
            movie_id="HO1",
            movie_name="Movie",
            showtime="10:45",
            hall_type="MAX",
            watch_limit=10,
        )

    await watcher.run_once(now=clock())

    target = TargetKey(provider="vox", branch_id="b", date=date, movie_id="HO1")
    item = watcher.scheduler.get(target.key)
    assert item is not None
    assert item.watchers == 3
    assert item.interval == 30.0


def test_expected_opening_for_uses_local_midnight():
    expected = expected_opening_for("2026-12-16", timezone="Africa/Cairo")
    assert expected.hour == 0
    assert expected.year == 2026 and expected.month == 12 and expected.day == 16
    assert expected.utcoffset() == timedelta(hours=2)
