"""The cinema chosen in the add-watch flow must be the one stored.

The handler used to save ``settings.provider`` (the default cinema) for every
manual watch, so a Premiere or Renaissance pick became a VOX watch.  The
watcher then asked VOX about foreign branch ids and got HTTP 404s.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

import i18n
import strings
from db import DuplicateWatch
from handlers import watches as watch_flow
from handlers.watches import (
    AddWatch,
    add,
    base,
    browse,
    confirm_add,
    manage,
    movie_chosen,
    new_day_start,
    payloads,
    search,
    showtimes,
)
from models import AVAILABLE, Showtime


def _patch_watch(monkeypatch, name: str, replacement) -> None:
    """Patch a UI helper in every watch submodule that imported it."""

    for module in (add, base, browse, manage, payloads, search, showtimes):
        if hasattr(module, name):
            monkeypatch.setattr(module, name, replacement)


class FakeProvider:
    def __init__(self, name: str) -> None:
        self.name = name


class FakeProviders:
    def __init__(self, providers: list[FakeProvider]) -> None:
        self._items = {provider.name: provider for provider in providers}

    def get(self, name: str) -> FakeProvider | None:
        return self._items.get(name)

    def names(self) -> list[str]:
        return list(self._items)


class FakeState:
    def __init__(self, data: dict) -> None:
        self.data = dict(data)
        self.cleared = False
        self.state = None

    async def get_data(self) -> dict:
        return dict(self.data)

    async def update_data(self, **kwargs) -> None:
        self.data.update(kwargs)

    async def set_state(self, state) -> None:
        self.state = state

    async def clear(self) -> None:
        self.cleared = True
        self.data.clear()


class FakeScheduler:
    def __init__(self) -> None:
        self.added: list[tuple[object, dict]] = []

    def add(self, target, **kwargs) -> None:
        self.added.append((target, kwargs))


class FakeDB:
    def __init__(self) -> None:
        self.saved: dict | None = None

    async def get_or_create_user(self, telegram_id: int, watch_limit: int | None = None) -> dict:
        return {"id": 1, "watch_limit": 2, "is_supporter": 0}

    async def add_watch(self, **fields) -> int:
        self.saved = fields
        return 77

    async def find_watch_by_key(self, **fields) -> None:
        return None

    async def count_active_watches(self, user_id: int) -> int:
        return 0


class DuplicateFakeDB(FakeDB):
    def __init__(self, active: int = 1) -> None:
        super().__init__()
        self.active = active
        self.converted: tuple | None = None

    async def add_watch(self, **fields) -> int:
        raise DuplicateWatch

    async def find_watch_by_key(self, **fields) -> dict:
        return {"id": 55, "active": self.active}

    async def convert_to_new_day(
        self, watch_id: int, user_id: int, required_seats: int, reset_baseline: bool = False
    ) -> bool:
        self.converted = (watch_id, user_id, required_seats, reset_baseline)
        return True


class LimitFakeDB(FakeDB):
    """A user at the watch limit who already owns the every-date watch."""

    def __init__(self) -> None:
        super().__init__()
        self.converted: tuple | None = None

    async def add_watch(self, **fields) -> int:
        raise AssertionError("add_watch must not run when a conversion is possible")

    async def find_watch_by_key(self, **fields) -> dict:
        return {"id": 55, "active": 1}

    async def convert_to_new_day(
        self, watch_id: int, user_id: int, required_seats: int, reset_baseline: bool = False
    ) -> bool:
        self.converted = (watch_id, user_id, required_seats, reset_baseline)
        return True


class InactiveAtLimitFakeDB(FakeDB):
    """The matching every-date watch is inactive and the user is at the limit."""

    def __init__(self) -> None:
        super().__init__()
        self.converted: tuple | None = None

    async def find_watch_by_key(self, **fields) -> dict:
        assert fields["hall_type"] is None
        return {"id": 55, "active": 0}

    async def count_active_watches(self, user_id: int) -> int:
        return 2

    async def convert_to_new_day(self, *args, **kwargs) -> bool:
        self.converted = args
        return True


class FormattedFakeDB(FakeDB):
    """An every-date watch stored with a format filter instead of ``*``."""

    def __init__(self) -> None:
        super().__init__()
        self.found_fields: dict | None = None
        self.converted: tuple | None = None

    async def find_watch_by_key(self, **fields) -> dict:
        self.found_fields = fields
        return {"id": 55, "active": 1, "hall_type": "IMAX"}

    async def convert_to_new_day(
        self, watch_id: int, user_id: int, required_seats: int, reset_baseline: bool = False
    ) -> bool:
        self.converted = (watch_id, user_id, required_seats, reset_baseline)
        return True


class ModeFakeDB:
    """Just enough of the database for the watch-settings handler."""

    def __init__(self, watch: dict) -> None:
        self.watch = watch
        self.mode_set: str | None = None

    async def get_or_create_user(self, telegram_id: int, watch_limit: int | None = None) -> dict:
        return {"id": 1}

    async def get_watch(self, watch_id: int) -> dict:
        return self.watch

    async def set_watch_alert_mode(self, watch_id: int, user_id: int, mode: str) -> None:
        self.mode_set = mode


class FakeUser:
    id = 12345


class FakeCallback:
    def __init__(self, data: str = "") -> None:
        self.from_user = FakeUser()
        self.data = data


def _state_data(provider_name: str, branch_id: str, branch_name: str) -> dict:
    return {
        "provider_name": provider_name,
        "branch": {"id": branch_id, "name": branch_name},
        "movie": {
            "id": "5180.855",
            "name": "Avengers: Doomsday",
            "poster_url": None,
            "duration_minutes": 120,
            "rating": None,
            "language": None,
            "synopsis": None,
            "trailer_url": None,
        },
        "date": "2026-12-17",
        "showtime": {
            "time": "18:15",
            "hall_type": "2D",
            "booking_url": "https://example.test/book",
            "status": "open",
        },
        "scope": "showtime",
        "showtimes": [],
        "date_count": 1,
        "showtime_count": 1,
    }


@pytest.mark.asyncio
async def test_manual_watch_keeps_the_selected_cinema(monkeypatch, test_settings):
    async def noop(*args, **kwargs) -> None:
        return None

    _patch_watch(monkeypatch, "_ack", noop)
    _patch_watch(monkeypatch, "edit", noop)

    db = FakeDB()
    scheduler = FakeScheduler()
    state = FakeState(_state_data("premiere", "2", "Premiere Plaza"))

    i18n.set_language("en")
    try:
        await confirm_add(
            callback=FakeCallback(),
            state=state,
            db=db,
            settings=test_settings,
            scheduler=scheduler,
            provider=FakeProvider("vox"),
            providers=FakeProviders([FakeProvider("vox"), FakeProvider("premiere")]),
        )
    finally:
        i18n.set_language("ar")

    assert db.saved is not None
    assert db.saved["provider"] == "premiere"
    assert db.saved["branch_id"] == "2"
    assert scheduler.added[0][0].provider == "premiere"
    assert state.cleared is True


class FakeShowtimeProvider(FakeProvider):
    def __init__(self, name: str, showtimes: list[Showtime]) -> None:
        super().__init__(name)
        self.showtimes = showtimes

    async def get_showtimes(
        self, branch_id, date, movie_id=None, force_refresh=False, ttl=None
    ) -> list[Showtime]:
        return list(self.showtimes)


class FakeMovieProvider(FakeProvider):
    def __init__(self, name: str, movies: list) -> None:
        super().__init__(name)
        self.movies = movies
        self.showtime_calls = 0

    async def get_movies(self, branch_id, date) -> list:
        return list(self.movies)

    async def get_showtimes(self, *args, **kwargs) -> list:
        self.showtime_calls += 1
        raise AssertionError("showtimes must not be fetched in the new-day flow")


class FakeBranchMovieProvider(FakeMovieProvider):
    """The branch-wide list carries pre-sale titles missing from the first day."""

    def __init__(self, name: str, day_movies: list, branch_movies: list) -> None:
        super().__init__(name, day_movies)
        self.branch_movies = branch_movies

    async def get_branch_movies(self, branch_id, force_refresh: bool = False) -> list:
        return list(self.branch_movies)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("lang", "header", "seats", "promise"),
    [
        ("ar", "المتاح دلوقتي", "4 كراسي متاحة", "هفضل مراقب الحفلة دي"),
        ("en", "Available right now", "4 seats available", "I'll keep an eye on this show"),
    ],
)
async def test_watch_created_shows_current_availability(
    monkeypatch, test_settings, lang, header, seats, promise
):
    async def noop(*args, **kwargs) -> None:
        return None

    captured: dict[str, str] = {}

    async def capture(callback, text, keyboard=None, photo_url=None) -> None:
        captured["text"] = text

    _patch_watch(monkeypatch, "_ack", noop)
    _patch_watch(monkeypatch, "edit", capture)

    showtime = Showtime(
        provider="premiere",
        branch_id="2",
        date="2026-12-17",
        movie_id="5180.855",
        movie_name="Avengers: Doomsday",
        time="18:15",
        hall_type="2D",
        status=AVAILABLE,
        seats_available=4,
    )
    provider = FakeShowtimeProvider("premiere", [showtime])
    state = FakeState(_state_data("premiere", "2", "Premiere Plaza"))

    i18n.set_language(lang)
    try:
        await confirm_add(
            callback=FakeCallback(),
            state=state,
            db=FakeDB(),
            settings=test_settings,
            scheduler=FakeScheduler(),
            provider=FakeProvider("vox"),
            providers=FakeProviders([FakeProvider("vox"), provider]),
        )
    finally:
        i18n.set_language("ar")

    text = captured["text"]
    assert header in text
    assert seats in text
    assert promise in text


def _new_day_state() -> dict:
    return {
        "provider_name": "vox",
        "branch": {"id": "1", "name": "Almaza"},
        "movie": {"id": "m1", "name": "Dune", "poster_url": None},
        "date": "2026-12-17",
        "showtime": {},
        "scope": "movie_all_dates",
        "new_day": True,
        "showtimes": [],
        "date_count": 2,
    }


@pytest.mark.asyncio
async def test_new_day_button_starts_movie_picker(monkeypatch, test_settings):
    async def noop(*args, **kwargs) -> None:
        return None

    captured: dict[str, str] = {}

    async def capture(callback, text, keyboard=None, photo_url=None) -> None:
        captured["text"] = text

    _patch_watch(monkeypatch, "_ack", noop)
    _patch_watch(monkeypatch, "edit", capture)

    provider = FakeMovieProvider("vox", [SimpleNamespace(id="m1", name="Dune")])
    state = FakeState(
        {
            "provider_name": "vox",
            "branch": {"id": "1", "name": "Almaza"},
            "dates": ["2026-12-17", "2026-12-18"],
        }
    )

    i18n.set_language("en")
    try:
        await new_day_start(
            callback=FakeCallback("nd:start"),
            state=state,
            cache=None,
            settings=test_settings,
            provider=FakeProvider("vox"),
            providers=FakeProviders([FakeProvider("vox"), provider]),
        )
    finally:
        i18n.set_language("ar")

    assert state.data["new_day"] is True
    assert state.data["date"] == "2026-12-17"
    assert state.data["movies"][0]["name"] == "Dune"
    assert state.state is AddWatch.movie
    assert "Pick a movie" in captured["text"]
    assert provider.showtime_calls == 0


@pytest.mark.asyncio
async def test_new_day_picker_lists_pre_sale_movies(monkeypatch, test_settings):
    async def noop(*args, **kwargs) -> None:
        return None

    captured: dict[str, str] = {}

    async def capture(callback, text, keyboard=None, photo_url=None) -> None:
        captured["text"] = text

    _patch_watch(monkeypatch, "_ack", noop)
    _patch_watch(monkeypatch, "edit", capture)

    provider = FakeBranchMovieProvider(
        "vox",
        [SimpleNamespace(id="hadoota-arabic", name="Hadoota")],
        [
            SimpleNamespace(id="hadoota-arabic", name="Hadoota"),
            SimpleNamespace(id="dune-part-three", name="Dune: Part Three"),
            SimpleNamespace(id="avengers-doomsday", name="Avengers: Doomsday"),
        ],
    )
    state = FakeState(
        {
            "provider_name": "vox",
            "branch": {"id": "1", "name": "Almaza"},
            "dates": ["2026-11-12", "2026-12-17", "2026-12-18"],
        }
    )

    i18n.set_language("en")
    try:
        await new_day_start(
            callback=FakeCallback("nd:start"),
            state=state,
            cache=None,
            settings=test_settings,
            provider=FakeProvider("vox"),
            providers=FakeProviders([FakeProvider("vox"), provider]),
        )
    finally:
        i18n.set_language("ar")

    names = {movie["name"] for movie in state.data["movies"]}
    assert names == {"Hadoota", "Dune: Part Three", "Avengers: Doomsday"}
    assert provider.showtime_calls == 0


@pytest.mark.asyncio
async def test_new_day_movie_choice_skips_showtimes(monkeypatch, test_settings):
    async def noop(*args, **kwargs) -> None:
        return None

    captured: dict[str, str] = {}

    async def capture(callback, text, keyboard=None, photo_url=None) -> None:
        captured["text"] = text

    _patch_watch(monkeypatch, "_ack", noop)
    _patch_watch(monkeypatch, "edit", capture)

    provider = FakeMovieProvider("vox", [])
    state = FakeState(
        {
            "new_day": True,
            "provider_name": "vox",
            "branch": {"id": "1", "name": "Almaza"},
            "date": "2026-12-17",
            "dates": ["2026-12-17", "2026-12-18"],
            "movies": [{"id": "m1", "name": "Dune"}],
            "movie_view": None,
        }
    )

    i18n.set_language("en")
    try:
        await movie_chosen(
            callback=FakeCallback("mv:0"),
            state=state,
            cache=None,
            settings=test_settings,
            provider=FakeProvider("vox"),
            db=FakeDB(),
            imax=None,
            providers=FakeProviders([FakeProvider("vox"), provider]),
        )
    finally:
        i18n.set_language("ar")

    assert state.state is AddWatch.showtime
    assert state.data["scope"] == "movie_all_dates"
    assert state.data["showtime"] == {}
    assert "required_seats" not in state.data
    assert provider.showtime_calls == 0
    assert "Review your new-day watch" in captured["text"]
    assert "🪑" not in captured["text"]


@pytest.mark.asyncio
async def test_new_day_watch_is_open_ended_and_skips_availability(monkeypatch, test_settings):
    async def noop(*args, **kwargs) -> None:
        return None

    captured: dict[str, str] = {}

    async def capture(callback, text, keyboard=None, photo_url=None) -> None:
        captured["text"] = text

    _patch_watch(monkeypatch, "_ack", noop)
    _patch_watch(monkeypatch, "edit", capture)

    db = FakeDB()
    scheduler = FakeScheduler()
    state = FakeState(_new_day_state())

    i18n.set_language("en")
    try:
        await confirm_add(
            callback=FakeCallback(),
            state=state,
            db=db,
            settings=test_settings,
            scheduler=scheduler,
            provider=FakeProvider("vox"),
            providers=FakeProviders([FakeProvider("vox")]),
        )
    finally:
        i18n.set_language("ar")

    assert db.saved is not None
    assert db.saved["scope"] == "movie_all_dates"
    assert db.saved["date"] == "*"
    assert db.saved["showtime"] == "*"
    assert db.saved["hall_type"] == "*"
    assert db.saved["alert_mode"] == "new_date"
    assert db.saved["expires_at"] is None
    # The flow no longer sends a seat threshold; the database default keeps
    # older rows readable without asking anyone for a number again.
    assert "required_seats" not in db.saved
    assert scheduler.added == []
    assert state.cleared is True
    assert "New-day watch active" in captured["text"]
    assert "Available right now" not in captured["text"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("active", "reset"), [(1, False), (0, True)])
async def test_new_day_duplicate_converts_the_existing_watch(
    monkeypatch, test_settings, active, reset
):
    async def noop(*args, **kwargs) -> None:
        return None

    captured: dict[str, str] = {}

    async def capture(callback, text, keyboard=None, photo_url=None) -> None:
        captured["text"] = text

    _patch_watch(monkeypatch, "_ack", noop)
    _patch_watch(monkeypatch, "edit", capture)

    db = DuplicateFakeDB(active=active)
    state = FakeState(_new_day_state())

    i18n.set_language("en")
    try:
        await confirm_add(
            callback=FakeCallback(),
            state=state,
            db=db,
            settings=test_settings,
            scheduler=FakeScheduler(),
            provider=FakeProvider("vox"),
            providers=FakeProviders([FakeProvider("vox")]),
        )
    finally:
        i18n.set_language("ar")

    assert db.converted == (55, 1, 1, reset)
    assert state.cleared is True
    assert "Switched to a new-day watch" in captured["text"]


@pytest.mark.asyncio
async def test_new_day_conversion_runs_before_the_watch_limit(monkeypatch, test_settings):
    async def noop(*args, **kwargs) -> None:
        return None

    captured: dict[str, str] = {}

    async def capture(callback, text, keyboard=None, photo_url=None) -> None:
        captured["text"] = text

    _patch_watch(monkeypatch, "_ack", noop)
    _patch_watch(monkeypatch, "edit", capture)

    db = LimitFakeDB()
    state = FakeState(_new_day_state())

    i18n.set_language("en")
    try:
        await confirm_add(
            callback=FakeCallback(),
            state=state,
            db=db,
            settings=test_settings,
            scheduler=FakeScheduler(),
            provider=FakeProvider("vox"),
            providers=FakeProviders([FakeProvider("vox")]),
        )
    finally:
        i18n.set_language("ar")

    assert db.converted == (55, 1, 1, False)
    assert state.cleared is True
    assert "Switched to a new-day watch" in captured["text"]


@pytest.mark.asyncio
async def test_new_day_reactivation_respects_the_watch_limit(monkeypatch, test_settings):
    async def noop(*args, **kwargs) -> None:
        return None

    captured: dict[str, str] = {}

    async def capture(callback, text, keyboard=None, photo_url=None) -> None:
        captured["text"] = text

    _patch_watch(monkeypatch, "_ack", noop)
    _patch_watch(monkeypatch, "edit", capture)

    db = InactiveAtLimitFakeDB()
    state = FakeState(_new_day_state())

    i18n.set_language("en")
    try:
        await confirm_add(
            callback=FakeCallback(),
            state=state,
            db=db,
            settings=test_settings,
            scheduler=FakeScheduler(),
            provider=FakeProvider("vox"),
            providers=FakeProviders([FakeProvider("vox")]),
        )
    finally:
        i18n.set_language("ar")

    assert db.converted is None
    assert state.cleared is True
    assert "free limit" in captured["text"]


@pytest.mark.asyncio
async def test_new_day_conversion_ignores_the_stored_format(monkeypatch, test_settings):
    async def noop(*args, **kwargs) -> None:
        return None

    captured: dict[str, str] = {}

    async def capture(callback, text, keyboard=None, photo_url=None) -> None:
        captured["text"] = text

    _patch_watch(monkeypatch, "_ack", noop)
    _patch_watch(monkeypatch, "edit", capture)

    db = FormattedFakeDB()
    state = FakeState(_new_day_state())

    i18n.set_language("en")
    try:
        await confirm_add(
            callback=FakeCallback(),
            state=state,
            db=db,
            settings=test_settings,
            scheduler=FakeScheduler(),
            provider=FakeProvider("vox"),
            providers=FakeProviders([FakeProvider("vox")]),
        )
    finally:
        i18n.set_language("ar")

    assert db.found_fields is not None and db.found_fields["hall_type"] is None
    assert db.converted == (55, 1, 1, False)
    assert "Switched to a new-day watch" in captured["text"]


@pytest.mark.asyncio
async def test_new_day_mode_is_rejected_on_a_showtime_watch(monkeypatch, test_settings):
    answers: list[str] = []

    async def capture_answer(callback, text="", alert=False) -> None:
        answers.append(text)

    async def fail_edit(*args, **kwargs) -> None:
        raise AssertionError("the screen must not change")

    _patch_watch(monkeypatch, "answer", capture_answer)
    _patch_watch(monkeypatch, "edit", fail_edit)

    db = ModeFakeDB({"id": 5, "user_id": 1, "active": 1, "scope": "showtime", "alert_mode": "all"})
    i18n.set_language("en")
    expected = strings.error_generic()
    try:
        await watch_flow.watch_alert_mode(
            callback=FakeCallback("w:mode:5:new_date"),
            db=db,
            settings=test_settings,
        )
    finally:
        i18n.set_language("ar")

    assert db.mode_set is None
    assert answers == [expected]
