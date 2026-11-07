"""The cinema chosen in the add-watch flow must be the one stored.

The handler used to save ``settings.provider`` (the default cinema) for every
manual watch, so a Premiere or Renaissance pick became a VOX watch.  The
watcher then asked VOX about foreign branch ids and got HTTP 404s.
"""

from __future__ import annotations

import pytest

import i18n
from handlers import watches as watch_flow
from handlers.watches import confirm_add
from models import AVAILABLE, Showtime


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

    async def get_data(self) -> dict:
        return dict(self.data)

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


class FakeUser:
    id = 12345


class FakeCallback:
    def __init__(self) -> None:
        self.from_user = FakeUser()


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
        "required_seats": 1,
        "showtimes": [],
        "date_count": 1,
        "showtime_count": 1,
    }


@pytest.mark.asyncio
async def test_manual_watch_keeps_the_selected_cinema(monkeypatch, test_settings):
    async def noop(*args, **kwargs) -> None:
        return None

    monkeypatch.setattr(watch_flow, "_ack", noop)
    monkeypatch.setattr(watch_flow, "edit", noop)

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


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("lang", "header", "seats", "promise"),
    [
        ("ar", "المتاح دلوقتي", "4 كراسي متاحة", "هنفضل مراقبين الحفلة دي"),
        ("en", "Available right now", "4 seats available", "I'll keep watching this showtime"),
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

    monkeypatch.setattr(watch_flow, "_ack", noop)
    monkeypatch.setattr(watch_flow, "edit", capture)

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
