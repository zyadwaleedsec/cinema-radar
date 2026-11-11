"""All-cinemas movie follows: storage, group mutations, collapse and expansion."""

from __future__ import annotations

from models import Movie
from providers.base import Branch
from scheduler import Scheduler
from watcher import Watcher


class FakeProvider:
    def __init__(
        self,
        name: str,
        branches: list[Branch],
        dates: dict[str, list[str]],
        movies: dict[tuple[str, str], list[Movie]],
    ) -> None:
        self.name = name
        self.branches = branches
        self.dates = dates
        self.movies = movies

    async def get_branches(self, force_refresh: bool = False) -> list[Branch]:
        return list(self.branches)

    async def get_dates(self, branch_id: str, force_refresh: bool = False) -> list[str]:
        return list(self.dates.get(branch_id, []))

    async def get_movies(
        self, branch_id: str, date: str, force_refresh: bool = False
    ) -> list[Movie]:
        return list(self.movies.get((branch_id, date), []))


class FakeProviders:
    def __init__(self, providers: list[FakeProvider]) -> None:
        self.providers = {provider.name: provider for provider in providers}

    def names(self) -> tuple[str, ...]:
        return tuple(self.providers)

    def get(self, name: str) -> FakeProvider:
        return self.providers[name]


class FakeHttp:
    slowdown_factor = 1.0
    affected_hint = 0

    def target_multiplier(self, key: str) -> float:
        return 1.0

    async def report_failure(self, *args, **kwargs) -> None:
        return None


class FakeNotifier:
    def __init__(self) -> None:
        self.events: list[object] = []

    async def send_watch_alert(self, watch, event) -> None:
        self.events.append(event)


def _movie(name: str = "Avengers", movie_id: str = "HO1") -> Movie:
    return Movie(id=movie_id, name=name, slug=movie_id, provider="vox")


def _entries(group_id: str = "g1") -> list[dict]:
    base = {
        "date": "*",
        "movie_id": "HO1",
        "movie_name": "Avengers",
        "showtime": "*",
        "hall_type": "*",
        "scope": "movie_all_dates",
        "alert_mode": "all",
        "group_id": group_id,
        "required_seats": 1,
        "follow_all": 1,
    }
    return [
        {
            **base,
            "provider": "vox",
            "branch_id": "almaza",
            "branch_name": "Almaza",
        },
        {
            **base,
            "provider": "vox",
            "branch_id": "cfc",
            "branch_name": "CFC",
        },
    ]


async def _follow(db, group_id: str = "g1") -> tuple[dict, list[int]]:
    user = await db.get_or_create_user(950, watch_limit=2)
    ids = await db.add_watch_group(int(user["id"]), 2, _entries(group_id))
    return user, ids


async def test_follow_rows_share_one_logical_watch(db):
    user, ids = await _follow(db)
    rows = await db.group_watches("g1", int(user["id"]))

    assert len(rows) == len(ids) == 2
    assert {row["follow_all"] for row in rows} == {1}
    assert {row["scope"] for row in rows} == {"movie_all_dates"}
    assert await db.count_active_watches(int(user["id"])) == 1

    groups = await db.active_follow_groups()
    assert len(groups) == 1 and groups[0]["group_id"] == "g1"


async def test_group_mutations_reach_every_branch(db):
    user, _ids = await _follow(db)
    user_id = int(user["id"])

    assert await db.set_group_alert_mode("g1", user_id, "showtimes") == 2
    assert await db.set_group_required_seats("g1", user_id, 3) == 2
    assert await db.snooze_group("g1", user_id, "2026-12-31T20:00:00") == 2

    rows = await db.group_watches("g1", user_id)
    assert {row["alert_mode"] for row in rows} == {"showtimes"}
    assert {row["required_seats"] for row in rows} == {3}
    assert {row["snoozed_until"] for row in rows} == {"2026-12-31T20:00:00"}

    assert await db.clear_group_snooze("g1", user_id) == 2
    assert {row["snoozed_until"] for row in await db.group_watches("g1", user_id)} == {
        None
    }

    assert await db.deactivate_group("g1", user_id) == 2
    assert await db.group_watches("g1", user_id) == []
    assert await db.count_active_watches(user_id) == 0


async def test_collapse_shows_one_row_per_follow(db):
    from handlers.watches import _collapse_follows

    _, ids = await _follow(db)
    rows = [await db.get_watch(watch_id) for watch_id in ids]
    collapsed = _collapse_follows([row for row in rows if row is not None])

    assert len(collapsed) == 1
    assert collapsed[0]["provider"] == "all"
    assert collapsed[0]["id"] == ids[0]


async def test_expansion_adds_a_cinema_that_lists_the_film_later(
    db, cache, test_settings, clock
):
    date = "2026-12-20"
    first = FakeProvider(
        "vox",
        [Branch(id="almaza", name="Almaza", provider="vox")],
        {"almaza": [date]},
        {("almaza", date): [_movie()]},
    )
    second = FakeProvider(
        "premiere",
        [Branch(id="point90", name="Point 90", provider="premiere")],
        {"point90": [date]},
        {("point90", date): [_movie(movie_id="P9")]},
    )
    _user, _ids = await _follow(db)
    watcher = Watcher(
        test_settings,
        db,
        cache,
        Scheduler(test_settings, clock),
        FakeProviders([first, second]),
        FakeHttp(),
        notifier=FakeNotifier(),
        clock=clock,
        sleep=clock.sleep,
    )

    await watcher._expand_followed_movies("2026-12-01")

    rows = await db.group_watches("g1")
    assert {row["branch_id"] for row in rows} == {"almaza", "cfc", "point90"}
    premiere = next(row for row in rows if row["branch_id"] == "point90")
    assert premiere["follow_all"] == 1
    assert premiere["movie_id"] == "P9"
    assert premiere["date"] == "*"

    # A second pass within the interval must not duplicate the branch.
    await watcher._expand_followed_movies("2026-12-01")
    assert len(await db.group_watches("g1")) == 3

    # Every branch is still one logical watch.
    owner = int(rows[0]["user_id"])
    assert await db.count_active_watches(owner) == 1


async def test_expansion_ignores_a_film_the_cinema_does_not_show(
    db, cache, test_settings, clock
):
    date = "2026-12-20"
    only_vox = FakeProvider(
        "vox",
        [Branch(id="almaza", name="Almaza", provider="vox")],
        {"almaza": [date]},
        {("almaza", date): [_movie()]},
    )
    other = FakeProvider(
        "renaissance",
        [Branch(id="dandy", name="Dandy", provider="renaissance")],
        {"dandy": [date]},
        {("dandy", date): [_movie("Dune", "D1")]},
    )
    await _follow(db)
    watcher = Watcher(
        test_settings,
        db,
        cache,
        Scheduler(test_settings, clock),
        FakeProviders([only_vox, other]),
        FakeHttp(),
        notifier=FakeNotifier(),
        clock=clock,
        sleep=clock.sleep,
    )

    await watcher._expand_followed_movies("2026-12-01")

    assert {row["branch_id"] for row in await db.group_watches("g1")} == {
        "almaza",
        "cfc",
    }


async def test_follow_is_never_shortened_to_the_last_listed_date(
    db, cache, test_settings, clock
):
    date = "2026-12-20"
    provider = FakeProvider(
        "vox",
        [Branch(id="almaza", name="Almaza", provider="vox")],
        {"almaza": [date]},
        {("almaza", date): [_movie()]},
    )
    await _follow(db)
    watcher = Watcher(
        test_settings,
        db,
        cache,
        Scheduler(test_settings, clock),
        FakeProviders([provider]),
        FakeHttp(),
        notifier=FakeNotifier(),
        clock=clock,
        sleep=clock.sleep,
    )

    await watcher.sync_targets()

    for row in await db.group_watches("g1"):
        assert row["expires_at"] is None
