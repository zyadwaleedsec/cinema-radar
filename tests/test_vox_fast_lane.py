"""The VOX fast lane: overview probes and fast new-day watches."""

from __future__ import annotations

import pytest

from discovery import DiscoveryJob
from models import AVAILABLE, Branch, BranchOverview, Movie, Showtime
from providers.vox import VoxProvider


def _show(
    movie: Movie,
    date: str,
    time: str = "18:00",
    *,
    branch: Branch | None = None,
) -> Showtime:
    branch = branch or Branch("almaza", "Almaza", "vox")
    return Showtime(
        provider="vox",
        branch_id=branch.id,
        date=date,
        movie_id=movie.id,
        movie_name=movie.name,
        time=time,
        hall_type="Standard",
        status=AVAILABLE,
        booking_url=f"https://example/booking/{movie.id}-{date}-{time}",
        showtime_id=f"{movie.id}-{date}-{time}",
    )


def _overview(
    movie: Movie,
    dates: tuple[str, ...],
    *,
    branch: Branch | None = None,
) -> BranchOverview:
    branch = branch or Branch("almaza", "Almaza", "vox")
    shows = (_show(movie, dates[0], branch=branch),)
    return BranchOverview(
        branch=branch,
        dates=dates,
        movies=(movie,),
        showtimes=shows,
        fetched_date=dates[0],
    )


class FastProvider:
    name = "vox"
    probe_interval = 10.0

    def __init__(self, current: BranchOverview, days: dict[str, list[Showtime]]) -> None:
        self.current = current
        self.confirm = current
        self.days = days
        self.overview_calls = 0
        self.day_calls = 0

    async def get_branches(self, force_refresh=False):
        return [self.current.branch]

    async def get_branch_overview(self, branch_id, force_refresh=False):
        if force_refresh:
            self.overview_calls += 1
            return self.current
        return self.confirm

    async def get_day_showtimes(self, branch_id, date, force_refresh=False):
        self.day_calls += 1
        return list(self.days.get(date, []))


class FailingProbeProvider(FastProvider):
    def __init__(self, current: BranchOverview) -> None:
        super().__init__(current, {})
        self.failing = False

    async def get_branch_overview(self, branch_id, force_refresh=False):
        if self.failing and force_refresh:
            raise RuntimeError("VOX is unreachable")
        return await super().get_branch_overview(branch_id, force_refresh)


class FastProviders:
    def __init__(self, provider: FastProvider) -> None:
        self.provider = provider

    def get(self, name):
        return self.provider

    def names(self):
        return ("vox",)


class FastBroadcaster:
    def __init__(self) -> None:
        self.events = []

    async def enqueue_events(self, events):
        self.events.extend(events)


@pytest.mark.asyncio
async def test_vox_scan_interval_overrides_the_global_discovery_cadence(
    db, cache, test_settings, clock
):
    movie = Movie("HO1", "Dune", "dune")
    provider = FastProvider(_overview(movie, ("2026-12-16",)), {})
    provider.probe_interval = None
    provider.scan_interval = 120.0
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FastProviders(provider),
        clock=clock,
        sleep=clock.sleep,
    )

    assert await job.run_once(now=clock()) == 0
    assert provider.overview_calls == 1

    # The global test cadence is 100 s, but VOX's own full scan waits 120 s.
    clock.advance(119)
    assert await job.run_once(now=clock()) == 0
    assert provider.overview_calls == 1

    clock.advance(2)
    assert await job.run_once(now=clock()) == 0
    assert provider.overview_calls == 2


def test_vox_provider_uses_the_fast_intervals():
    assert VoxProvider.probe_interval == 30.0
    assert VoxProvider.scan_interval == 120.0
    assert VoxProvider.dates_refresh == 30.0


@pytest.mark.asyncio
async def test_probe_catches_a_new_date_without_waiting_for_the_full_scan(
    db, cache, test_settings, clock
):
    movie = Movie("HO1", "Dune", "dune")
    primary = "2026-12-16"
    future = "2026-12-17"
    provider = FastProvider(
        _overview(movie, (primary,)),
        {future: [_show(movie, future, "21:00")]},
    )
    broadcaster = FastBroadcaster()
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FastProviders(provider),
        broadcaster=broadcaster,
        clock=clock,
        sleep=clock.sleep,
    )

    assert await job.run_once(now=clock()) == 0
    assert provider.overview_calls == 1

    # The cinema adds the next day.  This happens well before the slow full
    # scan, so only the cheap overview probe should see it.
    provider.current = _overview(movie, (primary, future))
    provider.confirm = provider.current
    clock.advance(provider.probe_interval + 1)

    assert await job.run_once(now=clock()) == 1
    event = broadcaster.events[-1]
    assert event.kind == "NEW_DATE_OPENED"
    assert event.date == future
    # Baseline overview + probe overview; the full scan reuses the probe page.
    # The new day is read once for the alert and once for confirmation.
    assert provider.overview_calls == 2
    assert provider.day_calls == 2


@pytest.mark.asyncio
async def test_probe_does_not_read_day_pages_when_nothing_changed(
    db, cache, test_settings, clock
):
    movie = Movie("HO1", "Dune", "dune")
    primary = "2026-12-16"
    provider = FastProvider(_overview(movie, (primary,)), {})
    broadcaster = FastBroadcaster()
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FastProviders(provider),
        broadcaster=broadcaster,
        clock=clock,
        sleep=clock.sleep,
    )

    assert await job.run_once(now=clock()) == 0
    clock.advance(provider.probe_interval + 1)

    assert await job.run_once(now=clock()) == 0
    assert broadcaster.events == []
    assert provider.overview_calls == 2
    assert provider.day_calls == 0


@pytest.mark.asyncio
async def test_probe_failure_does_not_spam_the_admin(
    db, cache, test_settings, clock
):
    movie = Movie("HO1", "Dune", "dune")
    provider = FailingProbeProvider(_overview(movie, ("2026-12-16",)))
    messages: list[str] = []

    async def admin(text: str) -> None:
        messages.append(text)

    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FastProviders(provider),
        clock=clock,
        sleep=clock.sleep,
        on_admin_message=admin,
    )

    assert await job.run_once(now=clock()) == 0
    provider.failing = True
    clock.advance(provider.probe_interval + 1)

    assert await job.run_once(now=clock()) == 0
    assert messages == []
    assert job.last_error is None


@pytest.mark.asyncio
async def test_probe_never_alerts_before_the_silent_baseline(
    db, cache, test_settings, clock
):
    movie = Movie("HO1", "Dune", "dune")
    primary = "2026-12-16"
    future = "2026-12-17"
    provider = FastProvider(_overview(movie, (primary, future)), {})
    broadcaster = FastBroadcaster()
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FastProviders(provider),
        broadcaster=broadcaster,
        clock=clock,
        sleep=clock.sleep,
    )

    assert await job.run_once(now=clock()) == 0
    assert broadcaster.events == []
    assert provider.overview_calls == 1
