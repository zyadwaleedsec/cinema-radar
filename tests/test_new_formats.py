"""New hall/format detection on a day that was already on sale."""

from __future__ import annotations

import json

import pytest

import i18n
import strings
from broadcaster import Broadcaster
from discovery import (
    NEW_FORMAT_OPENED,
    DiscoveryJob,
    _State,
    build_state,
    diff_states,
)
from links import branch_showtimes_url
from models import AVAILABLE, Branch, BranchOverview, DiscoveryEvent, Movie, Showtime


def _urls(keyboard) -> list[str]:
    return [button.url for row in keyboard.inline_keyboard for button in row if button.url]


def _callbacks(keyboard) -> list[str]:
    return [
        button.callback_data
        for row in keyboard.inline_keyboard
        for button in row
        if button.callback_data
    ]



def _show(
    movie: Movie,
    date: str,
    time: str,
    hall: str,
    *,
    branch: Branch | None = None,
) -> Showtime:
    branch = branch or Branch("almaza", "Almaza", "vox")
    return Showtime(
        provider=branch.provider,
        branch_id=branch.id,
        date=date,
        movie_id=movie.id,
        movie_name=movie.name,
        time=time,
        hall_type=hall,
        status=AVAILABLE,
        booking_url=f"https://example/booking/{movie.id}-{date}-{time}",
        showtime_id=f"{movie.id}-{date}-{time}",
    )


def _overview(showtimes: list[Showtime], branch: Branch | None = None) -> BranchOverview:
    branch = branch or Branch("almaza", "Almaza", "vox")
    movies: dict[str, Movie] = {}
    for show in showtimes:
        movies.setdefault(show.movie_id, Movie(show.movie_id, show.movie_name, show.movie_id))
    return BranchOverview(
        branch=branch,
        dates=tuple(sorted({show.date for show in showtimes})),
        movies=tuple(movies.values()),
        showtimes=tuple(showtimes),
        fetched_date=showtimes[0].date if showtimes else None,
    )


def _format_events(
    previous: _State,
    showtimes: list[Showtime],
    branch: Branch | None = None,
) -> list[DiscoveryEvent]:
    current_overview = _overview(showtimes, branch)
    current = build_state(current_overview)
    events, _ = diff_states(previous, current, current_overview, 1_000.0, 300.0)
    return [event for event in events if event.kind == NEW_FORMAT_OPENED]


def test_new_format_on_an_existing_day_alerts_once():
    date = "2026-12-04"
    movie = Movie("HO1", "Dune", "dune")
    previous = build_state(_overview([_show(movie, date, "18:00", "Standard")]))

    events = _format_events(
        previous,
        [
            _show(movie, date, "18:00", "Standard"),
            _show(movie, date, "21:00", "4DX"),
        ],
    )

    assert len(events) == 1
    event = events[0]
    assert event.date == date
    assert event.formats == ("4DX",)
    assert event.previous_formats == ("STANDARD",)
    assert [session.hall_type for session in event.sessions] == ["4DX"]
    assert event.event_key.endswith(":4DX")

    # The same complete schedule never alerts twice.
    assert _format_events(build_state(_overview([
        _show(movie, date, "18:00", "Standard"),
        _show(movie, date, "21:00", "4DX"),
    ])), [
        _show(movie, date, "18:00", "Standard"),
        _show(movie, date, "21:00", "4DX"),
    ]) == []


def test_first_baseline_of_a_day_stays_silent():
    date = "2026-12-04"
    movie = Movie("HO1", "Dune", "dune")
    previous = build_state(_overview([_show(movie, date, "18:00", "Standard")]))
    previous.formats = {}  # a state written before formats were tracked

    assert _format_events(
        previous,
        [
            _show(movie, date, "18:00", "Standard"),
            _show(movie, date, "21:00", "4DX"),
        ],
    ) == []


def test_a_brand_new_date_is_covered_by_its_own_card():
    old_date = "2026-12-04"
    new_date = "2026-12-05"
    movie = Movie("HO1", "Dune", "dune")
    previous = build_state(_overview([_show(movie, old_date, "18:00", "Standard")]))

    assert _format_events(
        previous,
        [
            _show(movie, old_date, "18:00", "Standard"),
            _show(movie, new_date, "21:00", "4DX"),
        ],
    ) == []


def test_a_format_that_only_arrived_with_a_new_movie_stays_silent():
    date = "2026-12-04"
    movie = Movie("HO1", "Dune", "dune")
    new_movie = Movie("HO2", "Arrival", "arrival")
    previous = build_state(_overview([_show(movie, date, "18:00", "Standard")]))

    assert _format_events(
        previous,
        [
            _show(movie, date, "18:00", "Standard"),
            _show(new_movie, date, "21:00", "4DX"),
        ],
    ) == []


def test_standard_still_counts_as_a_new_format():
    date = "2026-12-04"
    movie = Movie("HO1", "Dune", "dune")
    previous = build_state(_overview([_show(movie, date, "18:00", "MAX")]))

    events = _format_events(
        previous,
        [
            _show(movie, date, "18:00", "MAX"),
            _show(movie, date, "21:00", "Standard"),
        ],
    )

    assert len(events) == 1
    assert events[0].formats == ("STANDARD",)
    assert events[0].previous_formats == ("MAX",)


def test_renaissance_is_out_of_scope():
    date = "2026-12-04"
    branch = Branch("city", "City Stars", "renaissance")
    movie = Movie("HO1", "Dune", "dune")
    previous = build_state(
        _overview([_show(movie, date, "18:00", "Standard", branch=branch)], branch)
    )

    assert _format_events(
        previous,
        [
            _show(movie, date, "18:00", "Standard", branch=branch),
            _show(movie, date, "21:00", "VIP", branch=branch),
        ],
        branch,
    ) == []


def _format_event() -> DiscoveryEvent:
    branch = Branch("madina", "Madinaty", "vox")
    movie = Movie("m1", "Dune", "dune", "vox")
    first = _show(movie, "2026-12-16", "18:00", "4DX", branch=branch)
    late = _show(movie, "2026-12-16", "21:30", "4DX", branch=branch)
    return DiscoveryEvent(
        kind=NEW_FORMAT_OPENED,
        branch=branch,
        movie=movie,
        date="2026-12-16",
        showtime=first,
        event_key=f"{NEW_FORMAT_OPENED}:madina:2026-12-16:4DX",
        times=("18:00", "21:30"),
        sessions=(first, late),
        formats=("4DX",),
        previous_formats=("MAX", "STANDARD"),
    )


def _showtime_event() -> DiscoveryEvent:
    event = _format_event()
    return DiscoveryEvent(
        kind="NEW_SHOWTIMES",
        branch=event.branch,
        movie=event.movie,
        date=event.date,
        showtime=event.showtime,
        event_key="NEW_SHOWTIMES:madina:m1:2026-12-16",
        times=("18:00", "21:30"),
        sessions=event.sessions,
    )


def _sub(kinds: list[str]) -> dict:
    return {
        "branch_ids": "[]",
        "event_types": json.dumps(kinds),
    }


def test_format_card_replaces_the_duplicate_showtimes_card(db, test_settings):
    broadcaster = Broadcaster(test_settings, db, object())
    both = _sub(["NEW_SHOWTIMES", NEW_FORMAT_OPENED])

    filtered = broadcaster._filter_events(both, [_format_event(), _showtime_event()], [])

    assert [event.kind for event in filtered] == [NEW_FORMAT_OPENED]


def test_showtimes_still_arrive_when_the_format_card_is_off(db, test_settings):
    broadcaster = Broadcaster(test_settings, db, object())
    only_showtimes = _sub(["NEW_SHOWTIMES"])

    filtered = broadcaster._filter_events(
        only_showtimes, [_format_event(), _showtime_event()], []
    )

    assert [event.kind for event in filtered] == ["NEW_SHOWTIMES"]


@pytest.mark.asyncio
async def test_single_format_card_links_to_the_whole_day(db, test_settings):
    i18n.set_language("ar")
    broadcaster = Broadcaster(test_settings, db, object())

    text, keyboard = await broadcaster._build_message(12345, [_format_event()])

    day_url = branch_showtimes_url(_format_event().branch, "2026-12-16", "ar")
    assert day_url in _urls(keyboard)
    assert "https://egy.voxcinemas.com/movies/dune" not in _urls(keyboard)
    assert not any(callback.startswith("dw:") for callback in _callbacks(keyboard))
    assert "نوع حفلة جديد" in text
    assert "4DX" in text


def test_format_card_copy_names_both_sides():
    i18n.set_language("ar")
    text = strings.discovery_new_format(
        "مول العرب",
        "2026-12-04",
        ["4DX"],
        ["STANDARD", "MAX"],
        [("Dune", "18:30")],
        "vox",
    )

    assert "نوع حفلة جديد" in text
    assert "4DX" in text
    assert "Standard" in text and "MAX" in text
    assert "6:30 م" in text

    i18n.set_language("en")
    text = strings.discovery_new_format(
        "Mall of Arabia",
        "2026-12-04",
        ["4DX"],
        ["STANDARD", "MAX"],
        [("Dune", "18:30")],
        "vox",
    )
    assert "A new hall type just opened" in text
    assert "4DX" in text and "Standard" in text
    assert "6:30 PM" in text
    i18n.set_language("ar")


class _FakeProvider:
    name = "vox"

    def __init__(self, current: BranchOverview) -> None:
        self.current = current
        self.confirm = current
        self.calls = 0

    async def get_branches(self, force_refresh=False):
        return [self.current.branch]

    async def get_branch_overview(self, branch_id, force_refresh=False):
        if force_refresh:
            self.calls += 1
            return self.current
        return self.confirm

    async def get_day_showtimes(self, branch_id, date, force_refresh=False):
        return []


class _FakeProviders:
    def __init__(self, provider) -> None:
        self.provider = provider

    def names(self):
        return ("vox",)

    def get(self, name):
        return self.provider


class _FakeBroadcaster:
    def __init__(self) -> None:
        self.events: list[DiscoveryEvent] = []

    async def enqueue_events(self, events):
        self.events.extend(events)


@pytest.mark.asyncio
async def test_discovery_persists_a_format_baseline_before_alerting(db, cache, test_settings, clock):
    date = "2026-12-16"
    movie = Movie("HO1", "Dune", "dune")
    provider = _FakeProvider(_overview([_show(movie, date, "18:00", "Standard")]))
    broadcaster = _FakeBroadcaster()
    job = DiscoveryJob(
        test_settings,
        db,
        cache,
        _FakeProviders(provider),
        broadcaster=broadcaster,
        clock=clock,
        sleep=clock.sleep,
    )

    assert await job.run_once(now=clock()) == 0

    provider.current = _overview(
        [
            _show(movie, date, "18:00", "Standard"),
            _show(movie, date, "21:00", "4DX"),
        ]
    )
    provider.confirm = provider.current
    clock.advance(test_settings.discovery_interval + 1)

    assert await job.run_once(now=clock()) >= 1
    kinds = [event.kind for event in broadcaster.events]
    assert NEW_FORMAT_OPENED in kinds

    format_event = next(event for event in broadcaster.events if event.kind == NEW_FORMAT_OPENED)
    assert format_event.date == date
    assert format_event.formats == ("4DX",)
