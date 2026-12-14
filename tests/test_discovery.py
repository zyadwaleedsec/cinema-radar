"""Discovery baselines, flap handling and Coming Soon releases."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from broadcaster import Broadcaster
from db import utc_now_iso
from discovery import DiscoveryJob, _State
from models import (
    AVAILABLE,
    SOLD_OUT,
    Branch,
    BranchOverview,
    DiscoveryEvent,
    Movie,
    Showtime,
)
from notifier import TelegramSender


def make_overview(movies, date="2026-12-16", branch=None) -> BranchOverview:
    branch = branch or Branch("almaza", "Almaza", "vox")
    shows = tuple(
        Showtime(
            provider="vox",
            branch_id=branch.id,
            date=date,
            movie_id=m.id,
            movie_name=m.name,
            time="10:45",
            hall_type="MAX",
            status=AVAILABLE,
            booking_url=f"https://example/booking/{m.id}",
            showtime_id=f"{m.id}-1",
        )
        for m in movies
    )
    return BranchOverview(
        branch=branch,
        dates=(date,),
        movies=tuple(movies),
        showtimes=shows,
        fetched_date=date,
    )


class FakeProvider:
    name = "vox"

    def __init__(self, current: BranchOverview) -> None:
        self.current = current
        self.confirm = current
        self.calls = 0
        self.days: dict[str, list[Showtime]] = {}
        self.day_calls = 0

    async def get_branches(self, force_refresh=False):
        return [self.current.branch]

    async def get_branch_overview(self, branch_id, force_refresh=False):
        if force_refresh:
            self.calls += 1
            return self.current
        return self.confirm

    async def get_day_showtimes(self, branch_id, date, force_refresh=False):
        self.day_calls += 1
        return list(self.days.get(date, []))


class FakeProviders:
    def __init__(self, provider):
        self.provider = provider

    def get(self, name):
        return self.provider

    def names(self):
        return ("vox",)


class FakeBroadcaster:
    def __init__(self) -> None:
        self.events: list[DiscoveryEvent] = []

    async def enqueue_events(self, events):
        self.events.extend(events)


@pytest.mark.asyncio
async def test_discovery_baseline_new_movie_once_and_no_flap(db, cache, test_settings, clock):
    a = Movie("HO1", "Movie A", "movie-a")
    b = Movie("HO2", "Movie B", "movie-b")
    c = Movie("HO3", "Movie C", "movie-c")
    provider = FakeProvider(make_overview([a]))
    broadcaster = FakeBroadcaster()
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FakeProviders(provider),
        broadcaster=broadcaster,
        clock=clock,
        sleep=clock.sleep,
    )

    assert await job.run_once(now=clock()) == 0
    assert provider.calls == 1
    assert broadcaster.events == []

    # Same interval: no upstream request.
    assert await job.run_once(now=clock()) == 0
    assert provider.calls == 1

    # A new movie appears -> exactly one NEW_MOVIE.
    clock.advance(101)
    provider.current = make_overview([a, b])
    provider.confirm = provider.current
    assert await job.run_once(now=clock()) == 1
    assert provider.calls == 2
    assert len(broadcaster.events) == 1
    assert broadcaster.events[0].kind == "NEW_MOVIE"
    assert broadcaster.events[0].movie.id == "HO2"

    # The same event is never published twice.
    clock.advance(101)
    assert await job.run_once(now=clock()) == 0
    assert provider.calls == 3
    assert len(broadcaster.events) == 1

    # Flapping: C appears in the first read but is gone on confirmation.
    clock.advance(101)
    provider.current = make_overview([a, b, c])
    provider.confirm = make_overview([a, b])
    assert await job.run_once(now=clock()) == 0
    assert len(broadcaster.events) == 1

    # Within the flap window it is ignored.
    clock.advance(101)
    provider.current = make_overview([a, b, c])
    provider.confirm = provider.current
    assert await job.run_once(now=clock()) == 0
    assert len(broadcaster.events) == 1

    # After the flap window it is a real event again.
    clock.advance(test_settings.discovery_flap_window + 1)
    assert await job.run_once(now=clock()) == 1
    assert len(broadcaster.events) == 2


@pytest.mark.asyncio
async def test_flapping_new_showtime_is_not_committed(db, cache, test_settings, clock):
    a = Movie("HO1", "Movie A", "movie-a")
    base = make_overview([a])
    late = Showtime(
        provider="vox",
        branch_id="almaza",
        date="2026-12-16",
        movie_id=a.id,
        movie_name=a.name,
        time="12:00",
        hall_type="MAX",
        status=AVAILABLE,
        booking_url="https://example/late",
        showtime_id="HO1-late",
    )
    flapping = replace(base, showtimes=(*base.showtimes, late))
    provider = FakeProvider(base)
    broadcaster = FakeBroadcaster()
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FakeProviders(provider),
        broadcaster=broadcaster,
        clock=clock,
        sleep=clock.sleep,
    )

    assert await job.run_once(now=clock()) == 0

    # Seen in the first read, gone on confirmation.
    clock.advance(101)
    provider.current = flapping
    provider.confirm = base
    assert await job.run_once(now=clock()) == 0

    # It comes back inside the flap window: ignored *and* not committed, so it
    # must still alert once the window expires.
    clock.advance(101)
    provider.current = flapping
    provider.confirm = flapping
    assert await job.run_once(now=clock()) == 0
    assert broadcaster.events == []

    clock.advance(test_settings.discovery_flap_window + 1)
    assert await job.run_once(now=clock()) == 1
    assert broadcaster.events[0].kind == "NEW_SHOWTIMES"
    assert broadcaster.events[0].times == ("12:00",)


@pytest.mark.asyncio
async def test_cached_confirmation_does_not_delay_the_alert(db, cache, test_settings, clock):
    """The default confirmation reads the cache; waiting would only add lag."""

    settings = replace(
        test_settings,
        discovery_confirm_delay=30.0,
        discovery_confirm_network=False,
    )
    a = Movie("HO1", "Movie A", "movie-a")
    b = Movie("HO2", "Movie B", "movie-b")
    provider = FakeProvider(make_overview([a]))
    broadcaster = FakeBroadcaster()
    sleeps: list[float] = []

    async def record_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    job = DiscoveryJob(
        settings,
        db,
        cache,
        FakeProviders(provider),
        broadcaster=broadcaster,
        clock=clock,
        sleep=record_sleep,
    )

    assert await job.run_once(now=clock()) == 0
    clock.advance(settings.discovery_interval + 1)
    provider.current = make_overview([a, b])
    provider.confirm = provider.current

    assert await job.run_once(now=clock()) == 1
    assert sleeps == []


@pytest.mark.asyncio
async def test_enrichment_fetches_each_new_movie_once_concurrently(
    db, cache, test_settings, clock
):
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FakeProviders(FakeProvider(make_overview([]))),
        clock=clock,
        sleep=clock.sleep,
    )
    first = Movie("HO1", "Movie A", "movie-a")
    second = Movie("HO2", "Movie B", "movie-b")
    branch = Branch("almaza", "Almaza", "vox")

    class SlowProvider:
        def __init__(self) -> None:
            self.started: list[str] = []
            self.release = asyncio.Event()

        async def get_movie_details(self, movie, force_refresh=False):
            self.started.append(movie.id)
            await self.release.wait()
            return replace(movie, duration_minutes=100)

    provider = SlowProvider()
    events = [
        DiscoveryEvent(kind="NEW_MOVIE", branch=branch, movie=first),
        DiscoveryEvent(kind="NEW_MOVIE", branch=branch, movie=first),
        DiscoveryEvent(kind="NEW_MOVIE", branch=branch, movie=second),
    ]

    task = asyncio.create_task(job._enrich(provider, events))
    for _ in range(10):
        await asyncio.sleep(0)

    # Both pages are in flight before either one is allowed to finish, and the
    # duplicate update did not trigger a third fetch.
    assert sorted(provider.started) == ["HO1", "HO2"]

    provider.release.set()
    enriched = await task

    assert [event.movie.id for event in enriched] == ["HO1", "HO1", "HO2"]
    assert all(event.movie.duration_minutes == 100 for event in enriched)


class FakeUpcomingProvider(FakeProvider):
    def __init__(self, current, coming):
        super().__init__(current)
        self.coming = list(coming)

    async def get_coming_soon(self, force_refresh=False):
        return list(self.coming)

    async def get_movie_details(self, movie, force_refresh=False):
        return movie


@pytest.mark.asyncio
async def test_coming_soon_release_is_one_upcoming_event(db, cache, test_settings, clock):
    a = Movie("HO1", "Movie A", "movie-a")
    soon = Movie(
        "HO2",
        "Coming B",
        "coming-b",
        poster_url="https://assets/coming-b.jpg",
        duration_minutes=120,
        rating="PG",
        language="English",
    )
    provider = FakeUpcomingProvider(make_overview([a]), [soon])
    broadcaster = FakeBroadcaster()
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FakeProviders(provider),
        broadcaster=broadcaster,
        clock=clock,
        sleep=clock.sleep,
    )

    # First pass stores the branch and Coming Soon baselines.
    assert await job.run_once(now=clock()) == 0
    assert broadcaster.events == []

    # The upcoming title gets real showtimes -> release alert instead of a
    # second NEW_MOVIE alert for the same film.
    clock.advance(test_settings.coming_soon_interval + 1)
    clock.advance(test_settings.discovery_interval + 1)
    provider.current = make_overview([a, soon])
    provider.confirm = provider.current
    assert await job.run_once(now=clock()) == 1
    assert [event.kind for event in broadcaster.events] == ["UPCOMING_MOVIE"]
    event = broadcaster.events[0]
    assert event.movie.id == "HO2"
    assert event.movie.duration_minutes == 120
    assert event.event_key == "UPCOMING_MOVIE:HO2"

    # Already released -> never repeat.
    clock.advance(test_settings.coming_soon_interval + 1)
    clock.advance(test_settings.discovery_interval + 1)
    assert await job.run_once(now=clock()) == 0
    assert len(broadcaster.events) == 1


@pytest.mark.asyncio
async def test_coming_soon_title_already_showing_is_not_a_release(db, cache, test_settings, clock):
    soon = Movie("HO2", "Already Showing", "already-showing")
    provider = FakeUpcomingProvider(make_overview([soon]), [soon])
    broadcaster = FakeBroadcaster()
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FakeProviders(provider),
        broadcaster=broadcaster,
        clock=clock,
        sleep=clock.sleep,
    )

    assert await job.run_once(now=clock()) == 0
    clock.advance(test_settings.coming_soon_interval + 1)
    clock.advance(test_settings.discovery_interval + 1)
    assert await job.run_once(now=clock()) == 0
    assert broadcaster.events == []


@pytest.mark.asyncio
async def test_watch_stores_movie_details(db):
    user = await db.get_or_create_user(903)
    watch_id = await db.add_watch(
        user_id=int(user["id"]),
        provider="vox",
        branch_id="almaza",
        branch_name="Almaza",
        date="2026-12-16",
        movie_id="HO1",
        movie_name="Avengers",
        showtime="10:45",
        hall_type="MAX",
        watch_limit=10,
        poster_url="https://assets/avengers.jpg",
        duration_minutes=150,
        rating="PG-13",
        language="English",
    )
    row = await db.get_watch(watch_id)
    assert row is not None
    assert row["poster_url"] == "https://assets/avengers.jpg"
    assert row["duration_minutes"] == 150
    assert row["rating"] == "PG-13"
    assert row["language"] == "English"


class FakeBot:
    def __init__(self, clock):
        self.clock = clock
        self.times: list[float] = []

    async def send_message(self, **kwargs):
        self.times.append(self.clock())
        return None


@pytest.mark.asyncio
async def test_5000_subscribers_respect_telegram_rate(db, test_settings, clock):
    now = utc_now_iso()
    await db.executemany(
        "INSERT INTO users (telegram_id, watch_limit, created_at) VALUES (?, 10, ?)",
        [(20_000 + i, now) for i in range(5000)],
    )
    await db.executemany(
        """
        INSERT INTO subscriptions (user_id, branch_ids, event_types, hall_type, active, created_at)
        VALUES (?, '[]', '["NEW_MOVIE"]', NULL, 1, ?)
        """,
        [(i + 1, now) for i in range(5000)],
    )
    bot = FakeBot(clock)
    sender = TelegramSender(bot, test_settings, clock=clock, sleep=clock.sleep)
    broadcaster = Broadcaster(test_settings, db, sender, clock=clock)
    event = DiscoveryEvent(
        kind="NEW_MOVIE",
        branch=Branch("almaza", "Almaza", "vox"),
        movie=Movie("HO9", "New Movie", "new-movie"),
        date="2026-12-16",
        event_key="NEW_MOVIE:almaza:HO9",
    )
    sent = await broadcaster.process([event], now=clock())
    # A new-movie card waits briefly so branches listing it in the same pass
    # are summarised in one card; the queued card then goes out on the flush.
    assert sent == 0
    clock.advance(test_settings.movie_open_group_seconds + 1)
    sent = await broadcaster.flush_due(now=clock())
    assert sent == 5000
    assert len(bot.times) == 5000

    # No one-second window contains more than 25 sends.
    start = 0
    for end in range(len(bot.times)):
        while bot.times[end] - bot.times[start] >= 1.0:
            start += 1
        assert end - start + 1 <= 25


async def test_existing_all_types_subscription_is_upgraded(db):
    old = '["NEW_MOVIE","NEW_DATE_OPENED","NEW_SHOWTIMES"]'
    user = await db.get_or_create_user(904)
    await db.upsert_subscription(int(user["id"]), [], [], None, True, delivery="instant")
    await db.execute(
        "UPDATE subscriptions SET event_types = ? WHERE user_id = ?",
        (old, user["id"]),
    )

    await db.init_schema()

    sub = await db.get_subscription(int(user["id"]))
    assert sub is not None
    assert "UPCOMING_MOVIE" in json.loads(sub["event_types"])


async def test_deliberate_subset_is_not_upgraded(db):
    await db.get_or_create_user(905)
    user = await db.get_user(905)
    assert user is not None
    await db.upsert_subscription(int(user["id"]), [], ["NEW_MOVIE", "NEW_SHOWTIMES"], None, True, delivery="instant")

    await db.init_schema()

    sub = await db.get_subscription(int(user["id"]))
    assert sub is not None
    assert "UPCOMING_MOVIE" not in json.loads(sub["event_types"])


def _day_showtime(movie: Movie, date: str, time: str, hall: str) -> Showtime:
    return Showtime(
        provider="vox",
        branch_id="almaza",
        date=date,
        movie_id=movie.id,
        movie_name=movie.name,
        time=time,
        hall_type=hall,
        status=AVAILABLE,
        booking_url=f"https://example/booking/{movie.id}-{date}-{time}",
        showtime_id=f"{movie.id}-{date}-{time}",
    )


def _overview_with_dates(
    movies: list[Movie], dates: tuple[str, ...], primary: str
) -> BranchOverview:
    return BranchOverview(
        branch=Branch("almaza", "Almaza", "vox"),
        dates=dates,
        movies=tuple(movies),
        showtimes=tuple(_day_showtime(movie, primary, "10:45", "MAX") for movie in movies),
        fetched_date=primary,
    )


@pytest.mark.asyncio
async def test_future_date_is_baselined_before_its_sessions_alert(db, cache, test_settings, clock):
    # The pre-fix state listed future dates but only ever recorded the primary
    # day.  Discovering the pre-sale sessions on a later date must be silent
    # (they are not new), while a session published afterwards must alert.
    movie = Movie("HO1", "Avengers: Doomsday", "avengers-doomsday")
    primary = "2026-12-16"
    future = "2026-12-18"
    provider = FakeProvider(_overview_with_dates([movie], (primary,), primary))
    provider.current = _overview_with_dates([movie], (primary, future), primary)
    provider.confirm = provider.current
    provider.days[future] = [_day_showtime(movie, future, "10:45", "Standard")]
    broadcaster = FakeBroadcaster()
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FakeProviders(provider),
        broadcaster=broadcaster,
        clock=clock,
        sleep=clock.sleep,
    )
    await db.set_known_state(
        "vox:almaza",
        json.dumps(
            {
                "movies": [movie.id],
                "dates": [primary, future],
                "pairs": [f"{movie.id}|{primary}"],
                "showtimes": [f"{movie.id}|{primary}|10:45|MAX"],
                "flap": {},
            }
        ),
        clock(),
    )

    assert await job.run_once(now=clock()) == 0
    assert broadcaster.events == []

    provider.days[future].append(_day_showtime(movie, future, "12:00", "MAX"))
    clock.advance(test_settings.discovery_interval + 1)
    # Both the format card and the per-movie showtimes card are generated; the
    # broadcaster keeps only one per subscriber, depending on their toggles.
    assert await job.run_once(now=clock()) == 2
    event = next(e for e in broadcaster.events if e.kind == "NEW_FORMAT_OPENED")
    assert event.date == future
    assert event.formats == ("MAX",)
    assert event.previous_formats == ("STANDARD",)
    assert [session.hall_type for session in event.sessions] == ["MAX"]

    # The same sessions never alert twice.
    clock.advance(test_settings.discovery_interval + 1)
    assert await job.run_once(now=clock()) == 0


@pytest.mark.asyncio
async def test_new_future_date_alerts_on_its_first_scan(db, cache, test_settings, clock):
    movie = Movie("HO1", "Movie A", "movie-a")
    primary = "2026-12-16"
    future = "2026-12-20"
    provider = FakeProvider(_overview_with_dates([movie], (primary,), primary))
    broadcaster = FakeBroadcaster()
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FakeProviders(provider),
        broadcaster=broadcaster,
        clock=clock,
        sleep=clock.sleep,
    )

    assert await job.run_once(now=clock()) == 0

    provider.current = _overview_with_dates([movie], (primary, future), primary)
    provider.confirm = provider.current
    provider.days[future] = [_day_showtime(movie, future, "18:15", "Standard")]
    clock.advance(test_settings.discovery_interval + 1)

    assert await job.run_once(now=clock()) == 1
    event = broadcaster.events[0]
    assert event.kind == "NEW_DATE_OPENED"
    assert event.date == future
    assert [session.date for session in event.sessions] == [future]


@pytest.mark.asyncio
async def test_movie_schedule_waves_do_not_repeat_for_one_cinema(
    db, cache, test_settings, clock
):
    """One movie at one cinema must not produce a card per schedule wave."""

    movie = Movie("HO1", "Movie A", "movie-a")
    other = Movie("HO2", "Movie B", "movie-b")
    primary = "2026-12-16"
    future = "2026-12-20"
    provider = FakeProvider(_overview_with_dates([movie], (primary,), primary))
    broadcaster = FakeBroadcaster()
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FakeProviders(provider),
        broadcaster=broadcaster,
        clock=clock,
        sleep=clock.sleep,
    )

    assert await job.run_once(now=clock()) == 0

    # A new booking day opens -> one card.
    provider.current = _overview_with_dates([movie], (primary, future), primary)
    provider.confirm = provider.current
    provider.days[future] = [_day_showtime(movie, future, "18:15", "Standard")]
    clock.advance(test_settings.discovery_interval + 1)
    assert await job.run_once(now=clock()) == 1
    assert broadcaster.events[-1].movie.id == movie.id

    # The cinema publishes the rest of that day minutes later.  It is the same
    # film at the same cinema, so the earlier card already covers it.
    provider.days[future].append(_day_showtime(movie, future, "21:30", "Standard"))
    clock.advance(test_settings.discovery_interval + 1)
    assert await job.run_once(now=clock()) == 0

    # A different film at the same cinema is real news and still alerts.
    provider.current = _overview_with_dates([movie, other], (primary, future), primary)
    provider.confirm = provider.current
    provider.days[future].append(_day_showtime(other, future, "19:00", "MAX"))
    clock.advance(test_settings.discovery_interval + 1)
    assert await job.run_once(now=clock()) == 1
    assert broadcaster.events[-1].movie.id == other.id

    # Once the window expires, a genuinely new session for the first film is
    # announced again.
    provider.days[future].append(_day_showtime(movie, future, "23:00", "MAX"))
    clock.advance(test_settings.discovery_movie_cooldown + 1)
    assert await job.run_once(now=clock()) == 1
    assert broadcaster.events[-1].kind == "NEW_SHOWTIMES"
    assert broadcaster.events[-1].movie.id == movie.id

    assert [event.movie.id for event in broadcaster.events] == [
        movie.id,
        other.id,
        movie.id,
    ]


def _placeholder_session(
    movie: Movie, date: str, time: str = "22:00", hall: str = "GOLD", *, bookable: bool = False
) -> Showtime:
    """A pre-sale session: grey and unbookable until the link appears."""

    return Showtime(
        provider="vox",
        branch_id="almaza",
        date=date,
        movie_id=movie.id,
        movie_name=movie.name,
        time=time,
        hall_type=hall,
        status=AVAILABLE if bookable else SOLD_OUT,
        booking_url=(f"https://example/booking/{movie.id}-{date}-{time}" if bookable else None),
        showtime_id=f"{movie.id}-{date}-{time}",
    )


def _single_day_overview(movie: Movie, date: str, sessions) -> BranchOverview:
    return BranchOverview(
        branch=Branch("almaza", "Almaza", "vox"),
        dates=(date,),
        movies=(movie,),
        showtimes=tuple(sessions),
        fetched_date=date,
    )


@pytest.mark.asyncio
async def test_session_gaining_a_booking_link_alerts_once(db, cache, test_settings, clock):
    """A pre-sale placeholder that becomes bookable must alert immediately."""

    movie = Movie("HO1", "Avengers: Doomsday", "avengers-doomsday")
    date = "2026-12-21"
    placeholder = _placeholder_session(movie, date)
    overview = _single_day_overview(movie, date, [placeholder])
    provider = FakeProvider(overview)
    broadcaster = FakeBroadcaster()
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FakeProviders(provider),
        broadcaster=broadcaster,
        clock=clock,
        sleep=clock.sleep,
    )

    # The first pass only stores the baseline; a listed-but-unbookable session
    # is not news.
    assert await job.run_once(now=clock()) == 0
    assert broadcaster.events == []

    # The session gains a real booking link and turns AVAILABLE.
    bookable = replace(
        placeholder,
        booking_url="https://example/booking/HO1-2212",
        status=AVAILABLE,
    )
    provider.current = _single_day_overview(movie, date, [bookable])
    provider.confirm = provider.current
    clock.advance(test_settings.discovery_interval + 1)

    assert await job.run_once(now=clock()) == 1
    event = broadcaster.events[0]
    assert event.kind == "BOOKING_OPENED"
    assert event.reopened is False
    assert event.date == date
    assert event.movie.id == movie.id
    assert event.times == ("22:00",)

    # The same opening is never announced twice.
    clock.advance(test_settings.discovery_interval + 1)
    assert await job.run_once(now=clock()) == 0
    assert len(broadcaster.events) == 1


@pytest.mark.asyncio
async def test_sold_out_session_with_a_link_waits_for_availability(
    db, cache, test_settings, clock
):
    """A link on a full session is not a booking-opened card."""

    movie = Movie("HO1", "Avengers: Doomsday", "avengers-doomsday")
    date = "2026-12-21"
    placeholder = _placeholder_session(movie, date)
    provider = FakeProvider(_single_day_overview(movie, date, [placeholder]))
    broadcaster = FakeBroadcaster()
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FakeProviders(provider),
        broadcaster=broadcaster,
        clock=clock,
        sleep=clock.sleep,
    )

    assert await job.run_once(now=clock()) == 0

    # VOX attaches the booking link while still calling the session sold out.
    link = "https://example/booking/HO1-2212"
    sold_out_with_link = replace(placeholder, booking_url=link)
    provider.current = _single_day_overview(movie, date, [sold_out_with_link])
    provider.confirm = provider.current
    clock.advance(test_settings.discovery_interval + 1)

    assert await job.run_once(now=clock()) == 0
    assert broadcaster.events == []

    # Only the status change makes the seats usable.
    available = replace(sold_out_with_link, status=AVAILABLE)
    provider.current = _single_day_overview(movie, date, [available])
    provider.confirm = provider.current
    clock.advance(test_settings.discovery_interval + 1)

    assert await job.run_once(now=clock()) == 1
    event = broadcaster.events[-1]
    assert event.kind == "BOOKING_OPENED"
    assert event.reopened is True


@pytest.mark.asyncio
async def test_refunded_seats_are_not_announced_as_a_new_booking(
    db, cache, test_settings, clock
):
    """A link that comes back after a sell-out is a refund, not an opening."""

    movie = Movie("HO1", "Avengers: Doomsday", "avengers-doomsday")
    date = "2026-12-21"
    bookable = _placeholder_session(movie, date, bookable=True)
    overview = _single_day_overview(movie, date, [bookable])
    provider = FakeProvider(overview)
    broadcaster = FakeBroadcaster()
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FakeProviders(provider),
        broadcaster=broadcaster,
        clock=clock,
        sleep=clock.sleep,
    )

    # Baseline: the session is already bookable, so nothing is announced.
    assert await job.run_once(now=clock()) == 0

    # It sells out and VOX marks it unavailable and drops the link; no alert
    # for that either.
    sold_out = replace(bookable, booking_url=None, status=SOLD_OUT)
    provider.current = _single_day_overview(movie, date, [sold_out])
    provider.confirm = provider.current
    clock.advance(test_settings.discovery_interval + 1)
    assert await job.run_once(now=clock()) == 0

    # Refunded seats bring the link back.  This must be a "seats came back"
    # event, not a first-time booking-opened card.
    provider.current = overview
    provider.confirm = overview
    clock.advance(test_settings.discovery_interval + 1)
    assert await job.run_once(now=clock()) == 1
    event = broadcaster.events[-1]
    assert event.kind == "BOOKING_OPENED"
    assert event.reopened is True

    # It is only announced once.
    clock.advance(test_settings.discovery_interval + 1)
    assert await job.run_once(now=clock()) == 0


@pytest.mark.asyncio
async def test_legacy_state_baselines_bookability_silently(db, cache, test_settings, clock):
    """An upgraded install must not flood subscribers on its first pass."""

    movie = Movie("HO1", "Avengers: Doomsday", "avengers-doomsday")
    date = "2026-12-21"
    session = _placeholder_session(movie, date, bookable=True)
    overview = _single_day_overview(movie, date, [session])
    provider = FakeProvider(overview)
    broadcaster = FakeBroadcaster()
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        FakeProviders(provider),
        broadcaster=broadcaster,
        clock=clock,
        sleep=clock.sleep,
    )
    # Payload written before bookability was tracked: no ``bookable`` keys.
    await db.set_known_state(
        "vox:almaza",
        json.dumps(
            {
                "movies": [movie.id],
                "dates": [date],
                "pairs": [f"{movie.id}|{date}"],
                "showtimes": [f"{movie.id}|{date}|22:00|GOLD"],
                "flap": {},
            }
        ),
        clock(),
    )

    assert await job.run_once(now=clock()) == 0
    assert broadcaster.events == []

    # The link disappears and comes back: the session had already been
    # bookable, so this is refunded seats rather than a new opening.
    provider.current = _single_day_overview(
        movie, date, [replace(session, booking_url=None, status=SOLD_OUT)]
    )
    provider.confirm = provider.current
    clock.advance(test_settings.discovery_interval + 1)
    assert await job.run_once(now=clock()) == 0

    provider.current = overview
    provider.confirm = overview
    clock.advance(test_settings.discovery_interval + 1)
    assert await job.run_once(now=clock()) == 1
    assert broadcaster.events[-1].kind == "BOOKING_OPENED"
    assert broadcaster.events[-1].reopened is True

@pytest.mark.asyncio
async def test_future_scan_prefers_unbookable_dates(db, cache, test_settings, clock):
    settings = replace(test_settings, discovery_future_dates=2)
    job = DiscoveryJob(
        settings,
        db,
        cache,
        FakeProviders(FakeProvider(make_overview([]))),
        clock=clock,
        sleep=clock.sleep,
    )
    movie = Movie("HO1", "Movie A", "movie-a")
    primary = "2026-12-16"
    ready = "2026-12-17"
    waiting = ("2026-12-18", "2026-12-19", "2026-12-20")
    overview = _overview_with_dates([movie], (primary, ready, *waiting), primary)
    previous = _State(
        movies={movie.id},
        dates={primary, ready, *waiting},
        pairs=set(),
        showtimes=set(),
        flap={},
        scanned={primary, ready, *waiting},
        cursor=0,
        bookable={f"{movie.id}|{ready}|10:45|MAX"},
        bookable_dates={ready, *waiting},
    )

    now = datetime(2026, 12, 16, 9, tzinfo=UTC).timestamp()
    plan = job._future_scan_plan(overview, previous, now)

    # One slot is reserved for a fully bookable date so normal rescans do not
    # starve while unbookable dates are prioritised.
    assert len(plan.dates) == 2
    assert plan.dates[0] in waiting
    assert ready in plan.dates
    assert plan.baseline_dates == frozenset()
