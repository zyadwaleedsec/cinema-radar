"""The Cairo movie list, exact movie matching and grouped new-day watches."""

from __future__ import annotations

import pytest

from handlers.watches import (
    _cairo_movie_catalog,
    _collect_movie_showtimes,
    _merge_cairo_group,
)
from i18n import ar, en
from keyboards import cairo_movie_keyboard, date_keyboard
from models import Branch, Movie, Showtime, format_key
from scheduler import Scheduler
from watcher import Watcher

VOX_BRANCHES = [
    Branch("city-centre-almaza", "City Centre Almaza"),
    Branch("mall-of-egypt", "Mall of Egypt"),
    Branch("city-centre-alexandria", "City Centre Alexandria"),
]

ALMAZA = "city-centre-almaza"
MALL = "mall-of-egypt"
ALEX = "city-centre-alexandria"


class _FakeProvider:
    name = "vox"

    def __init__(self, branches, dates, movies=None, showtimes=None):
        self._branches = branches
        self._dates = dates
        self._movies = movies or {}
        self._showtimes = showtimes or {}

    async def get_branches(self, force_refresh: bool = False):
        return list(self._branches)

    async def get_dates(self, branch_id, force_refresh: bool = False):
        value = self._dates.get(branch_id, [])
        if isinstance(value, Exception):
            raise value
        return list(value)

    async def get_branch_movies(self, branch_id, force_refresh: bool = False):
        return list(self._movies.get(branch_id, []))

    async def get_movies(self, branch_id, date, force_refresh: bool = False):
        return list(self._movies.get(branch_id, []))

    async def get_showtimes(
        self, branch_id, date, movie_id=None, force_refresh=False, ttl=None
    ):
        return list(self._showtimes.get(branch_id, []))


class _FakeProviders:
    def __init__(self, provider):
        self._provider = provider

    def names(self):
        return (self._provider.name,)

    def get(self, name):
        return self._provider


def _movie(movie_id: str, name: str) -> Movie:
    return Movie(id=movie_id, name=name, slug=movie_id, provider="vox")


def _show(movie: Movie, branch_id: str, time: str = "18:00") -> Showtime:
    return Showtime(
        provider="vox",
        branch_id=branch_id,
        date="2026-12-12",
        movie_id=movie.id,
        movie_name=movie.name,
        time=time,
        hall_type="MAX",
        status="AVAILABLE",
    )


def _callbacks(markup) -> list[str]:
    return [
        button.callback_data
        for row in markup.inline_keyboard
        for button in row
        if button.callback_data
    ]


def _texts(markup) -> list[str]:
    return [button.text for row in markup.inline_keyboard for button in row]


@pytest.mark.asyncio
async def test_catalog_merges_the_two_cairo_branches_and_skips_alexandria():
    dune = _movie("d1", "Dune")
    oppenheimer = _movie("o1", "Oppenheimer")
    wonka = _movie("w1", "Wonka")
    alex_only = _movie("a1", "Alexandria Only")
    provider = _FakeProvider(
        VOX_BRANCHES,
        {ALMAZA: ["2026-12-12"], MALL: ["2026-12-12"], ALEX: ["2026-12-12"]},
        {
            ALMAZA: [dune, oppenheimer],
            MALL: [dune, wonka],
            ALEX: [dune, alex_only],
        },
    )
    providers = _FakeProviders(provider)

    movies, unreachable, complete = await _cairo_movie_catalog(providers, provider)

    assert complete and unreachable == []
    by_name = {item["movie"]["name"]: item for item in movies}
    assert set(by_name) == {"Dune", "Oppenheimer", "Wonka"}
    assert by_name["Dune"]["branch_names"] == ["الماظة", "مول مصر"]
    assert by_name["Dune"]["button_label"] == "Dune"
    assert "مول مصر بس" in by_name["Wonka"]["button_label"]
    assert "الماظة بس" in by_name["Oppenheimer"]["button_label"]
    assert "Alexandria Only" not in by_name


@pytest.mark.asyncio
async def test_catalog_names_an_unreachable_branch_instead_of_claiming_one_branch():
    dune = _movie("d1", "Dune")
    provider = _FakeProvider(
        VOX_BRANCHES,
        {ALMAZA: ["2026-12-12"], MALL: [], ALEX: []},
        {ALMAZA: [dune], MALL: [], ALEX: []},
    )
    providers = _FakeProviders(provider)

    movies, unreachable, complete = await _cairo_movie_catalog(providers, provider)

    assert complete is False
    assert unreachable == ["مول مصر"]
    assert [item["movie"]["name"] for item in movies] == ["Dune"]
    # No "only in Almaza" claim while Mall of Egypt is down.
    assert "بس" not in movies[0]["button_label"]


@pytest.mark.asyncio
async def test_exact_movie_showtimes_stay_inside_cairo():
    dune = _movie("d1", "Dune")
    other = _movie("o1", "Dune Part Two")
    provider = _FakeProvider(
        VOX_BRANCHES,
        {ALMAZA: ["2026-12-12"], MALL: ["2026-12-12"], ALEX: ["2026-12-12"]},
        {
            ALMAZA: [dune],
            MALL: [dune],
            ALEX: [other],
        },
        {
            ALMAZA: [_show(dune, ALMAZA)],
            MALL: [_show(dune, MALL)],
            ALEX: [_show(other, ALEX)],
        },
    )
    providers = _FakeProviders(provider)

    grouped = await _collect_movie_showtimes(
        providers, provider, "2026-12-12", dune.__dict__, "cairo"
    )

    assert [item["branch_id"] for item in grouped] == [ALMAZA, MALL]
    assert {item["movie_id"] for item in grouped} == {"d1"}


def test_cairo_movie_keyboard_uses_its_own_callback_namespace():
    movies = [
        {
            "movie": {"name": "Dune"},
            "button_label": "Dune",
        },
        {
            "movie": {"name": "Wonka"},
            "button_label": "Wonka · مول مصر بس ⚠️",
        },
    ]
    callbacks = _callbacks(cairo_movie_keyboard(movies))
    texts = _texts(cairo_movie_keyboard(movies))

    assert "wm:0" in callbacks and "wm:1" in callbacks
    assert all("mv:" not in callback for callback in callbacks)
    assert texts[0] == "Dune"
    assert "مول مصر بس" in texts[1]


def test_cairo_dates_offer_the_group_new_day_button():
    callbacks = _callbacks(
        date_keyboard(
            ["2026-12-12"], back_cb="wm_back", new_day_cb="nd:cairo"
        )
    )
    assert "nd:cairo" in callbacks
    assert "nd:start" not in callbacks


def test_availability_copy_is_honest_about_missing_branches():
    assert "بس" in ar.cairo_availability(["مول مصر"], True)
    assert "بس" not in ar.cairo_availability(["مول مصر"], False)
    assert "مفيش بيانات" in ar.cairo_availability([], False, ["مول مصر"])
    assert "only" in en.cairo_availability(["Mall of Egypt"], True)
    assert "only" not in en.cairo_availability(["Mall of Egypt"], False)


@pytest.mark.asyncio
async def test_group_rows_keep_the_cairo_scope_and_new_day_mode(db):
    user = await db.get_or_create_user(1, watch_limit=2)
    entries = []
    for branch_id, name in ((ALMAZA, "Almaza"), (MALL, "Mall of Egypt")):
        entries.append(
            {
                "provider": "vox",
                "branch_id": branch_id,
                "branch_name": name,
                "date": "*",
                "movie_id": "d1",
                "movie_name": "Dune",
                "showtime": "*",
                "hall_type": "*",
                "scope": "movie_all_dates",
                "alert_mode": "new_date",
                "group_id": "cg",
                "group_scope": "cairo",
                "required_seats": 1,
                "follow_all": 1,
            }
        )

    ids = await db.add_watch_group(int(user["id"]), 2, entries)
    rows = await db.group_watches("cg", int(user["id"]))

    assert len(ids) == 2
    assert {row["group_scope"] for row in rows} == {"cairo"}
    assert {row["alert_mode"] for row in rows} == {"new_date"}
    assert await db.count_active_watches(int(user["id"])) == 1


@pytest.mark.asyncio
async def test_existing_single_branch_watch_joins_the_cairo_group(db):
    user = await db.get_or_create_user(2, watch_limit=2)
    user_id = int(user["id"])
    watch_id = await db.add_watch(
        user_id,
        "vox",
        ALMAZA,
        "Almaza",
        "*",
        "d1",
        "Dune",
        "*",
        "*",
        2,
        alert_mode="new_date",
        scope="movie_all_dates",
    )
    entries = [
        {
            "provider": "vox",
            "branch_id": ALMAZA,
            "branch_name": "Almaza",
            "date": "*",
            "movie_id": "d1",
            "movie_name": "Dune",
            "showtime": "*",
            "hall_type": "*",
            "group_scope": "cairo",
            "required_seats": 1,
        },
        {
            "provider": "vox",
            "branch_id": MALL,
            "branch_name": "Mall of Egypt",
            "date": "*",
            "movie_id": "d1",
            "movie_name": "Dune",
            "showtime": "*",
            "hall_type": "*",
            "group_scope": "cairo",
            "required_seats": 1,
        },
    ]

    ids = await _merge_cairo_group(db, user_id, 2, entries, "cg")

    rows = await db.group_watches("cg", user_id)
    assert set(ids) == {watch_id} | {row["id"] for row in rows}
    assert {row["branch_id"] for row in rows} == {ALMAZA, MALL}
    assert {row["alert_mode"] for row in rows} == {"new_date"}
    assert {row["group_scope"] for row in rows} == {"cairo"}
    assert await db.count_active_watches(user_id) == 1


class _ExpandProvider:
    name = "vox"

    def __init__(self, branches, dates, movies):
        self.branches = branches
        self.dates = dates
        self.movies = movies

    async def get_branches(self, force_refresh: bool = False):
        return list(self.branches)

    async def get_dates(self, branch_id, force_refresh: bool = False):
        return list(self.dates.get(branch_id, []))

    async def get_movies(self, branch_id, date, force_refresh: bool = False):
        return list(self.movies.get(branch_id, []))


class _ExpandProviders:
    def __init__(self, provider):
        self.provider = provider

    def names(self):
        return ("vox",)

    def get(self, name):
        return self.provider


class _FakeHttp:
    slowdown_factor = 1.0
    affected_hint = 0

    def target_multiplier(self, key: str) -> float:
        return 1.0

    async def report_failure(self, *args, **kwargs):
        return None


@pytest.mark.asyncio
async def test_watcher_expansion_respects_the_cairo_group_scope(
    db, cache, test_settings, clock
):
    user = await db.get_or_create_user(3, watch_limit=2)
    await db.add_watch_group(
        int(user["id"]),
        2,
        [
            {
                "provider": "vox",
                "branch_id": ALMAZA,
                "branch_name": "Almaza",
                "date": "*",
                "movie_id": "d1",
                "movie_name": "Dune",
                "showtime": "*",
                "hall_type": "*",
                "scope": "movie_all_dates",
                "alert_mode": "new_date",
                "group_id": "cg",
                "group_scope": "cairo",
                "required_seats": 1,
                "follow_all": 1,
            }
        ],
    )
    dune = _movie("d1", "Dune")
    provider = _ExpandProvider(
        VOX_BRANCHES,
        {ALMAZA: ["2026-12-12"], MALL: ["2026-12-12"], ALEX: ["2026-12-12"]},
        {ALMAZA: [dune], MALL: [dune], ALEX: [dune]},
    )
    watcher = Watcher(
        test_settings,
        db,
        cache,
        Scheduler(test_settings, clock),
        _ExpandProviders(provider),
        _FakeHttp(),
        notifier=None,
        clock=clock,
        sleep=clock.sleep,
    )

    await watcher._expand_followed_movies("2026-12-01")

    rows = await db.group_watches("cg", int(user["id"]))
    assert {row["branch_id"] for row in rows} == {ALMAZA, MALL}
    assert {row["alert_mode"] for row in rows} == {"new_date"}
    assert {row["group_scope"] for row in rows} == {"cairo"}
    assert {format_key(row["hall_type"]) for row in rows} == {"*"}
