"""What is bookable right now, on the creation card and when a watch is opened.

The card must show the same exact per-session booking links the alert carries:
a sold-out show, a show without a link, or a show with fewer seats than the
watch asks for never gets a button.
"""

from __future__ import annotations

from datetime import date as date_cls
from types import SimpleNamespace

import pytest

import i18n
import strings
from handlers import watches as watch_flow
from handlers.watches import (
    add,
    base,
    browse,
    confirm_add,
    confirm_follow_watch,
    confirm_window_watch,
    manage,
    payloads,
    search,
    showtimes,
    watch_settings,
)
from models import AVAILABLE, SOLD_OUT, Showtime
from timeutil import today_iso


def _patch_watch(monkeypatch, name: str, replacement) -> None:
    """Patch a UI helper in every watch submodule that imported it."""

    for module in (add, base, browse, manage, payloads, search, showtimes):
        if hasattr(module, name):
            monkeypatch.setattr(module, name, replacement)


class FakeProvider:
    def __init__(
        self,
        name: str = "vox",
        shows: list[Showtime] | None = None,
        *,
        by_branch: dict[str, list[Showtime]] | None = None,
        fail: bool = False,
    ) -> None:
        self.name = name
        self.shows = shows or []
        self.by_branch = by_branch or {}
        self.fail = fail
        self.calls: list[dict] = []

    async def get_showtimes(self, branch_id, date, movie_id=None, force_refresh=False, ttl=None):
        self.calls.append(
            {
                "branch_id": str(branch_id),
                "date": date,
                "movie_id": movie_id,
                "force_refresh": force_refresh,
            }
        )
        if self.fail:
            raise RuntimeError("cinema offline")
        if self.by_branch:
            return list(self.by_branch.get(str(branch_id), []))
        return list(self.shows)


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
        self.state = None

    async def get_data(self) -> dict:
        return dict(self.data)

    async def update_data(self, **kwargs) -> None:
        self.data.update(kwargs)

    async def set_state(self, state) -> None:
        self.state = state

    async def clear(self) -> None:
        self.data.clear()


class FakeScheduler:
    def __init__(self) -> None:
        self.added: list[tuple[object, dict]] = []

    def add(self, target, **kwargs) -> None:
        self.added.append((target, kwargs))


class FakeDB:
    def __init__(
        self,
        watch: dict | None = None,
        rows: list[dict] | None = None,
    ) -> None:
        self.watch = watch
        self.rows = rows or []
        self.saved: dict | None = None
        self.group: list[dict] | None = None

    async def get_or_create_user(self, telegram_id: int, watch_limit: int | None = None) -> dict:
        return {"id": 1, "watch_limit": 10, "is_supporter": 0}

    async def add_watch(self, **fields) -> int:
        self.saved = fields
        return 77

    async def add_watch_group(self, user_id: int, watch_limit: int, entries: list[dict]) -> list[int]:
        self.group = entries
        return list(range(101, 101 + len(entries)))

    async def find_watch_by_key(self, **fields) -> None:
        return None

    async def count_active_watches(self, user_id: int) -> int:
        return 0

    async def get_watch(self, watch_id: int) -> dict | None:
        return self.watch

    async def group_watches(self, group_id: str, user_id: int) -> list[dict]:
        return list(self.rows)


class FakeUser:
    id = 12345


class FakeCallback:
    def __init__(self, data: str = "") -> None:
        self.from_user = FakeUser()
        self.data = data


def _show(
    time: str = "18:00",
    hall: str = "MAX",
    *,
    status: str = AVAILABLE,
    seats: int | None = 4,
    url: str | None = "https://book/1",
    branch_id: str = "1",
    day: str = "2026-12-20",
    movie_id: str = "m1",
    movie_name: str = "Dune",
) -> Showtime:
    return Showtime(
        provider="vox",
        branch_id=branch_id,
        date=day,
        movie_id=movie_id,
        movie_name=movie_name,
        time=time,
        hall_type=hall,
        status=status,
        seats_available=seats,
        booking_url=url,
    )


def _movie_state(shows: list[Showtime]) -> dict:
    return {
        "provider_name": "vox",
        "branch": {"id": "1", "name": "Almaza"},
        "movie": {
            "id": "m1",
            "name": "Dune",
            "poster_url": None,
            "duration_minutes": 120,
        },
        "date": "2026-12-20",
        "showtime": {},
        "scope": "movie",
        "showtime_count": len(shows),
        "showtimes": [show.__dict__ for show in shows],
        "date_count": 1,
    }


def _day_page(day: str = "2026-12-20") -> str:
    return f"https://egy.voxcinemas.com/showtimes?c=1&d={day.replace('-', '')}"


def _urls(keyboard) -> list[str]:
    return [
        str(button.url)
        for row in keyboard.inline_keyboard
        for button in row
        if button.url
    ]


def _watch_row(**overrides) -> dict:
    row = {
        "id": 7,
        "user_id": 1,
        "active": 1,
        "provider": "vox",
        "branch_id": "1",
        "branch_name": "Almaza",
        "date": "*",
        "movie_id": "m1",
        "movie_name": "Dune",
        "showtime": "*",
        "hall_type": "*",
        "scope": "movie_all_dates",
        "alert_mode": "all",
        "required_seats": 2,
        "snoozed_until": None,
        "last_status": AVAILABLE,
        "last_seats": 10,
    }
    row.update(overrides)
    return row


@pytest.mark.asyncio
async def test_confirm_add_offers_exact_buttons_only_for_usable_sessions(
    monkeypatch, test_settings
):
    captured: dict = {}

    async def capture(callback, text, keyboard=None, photo_url=None) -> None:
        captured["text"] = text
        captured["keyboard"] = keyboard

    async def noop(*args, **kwargs) -> None:
        return None

    _patch_watch(monkeypatch, "_ack", noop)
    _patch_watch(monkeypatch, "edit", capture)

    snapshot = [_show(url="https://book/stale")]
    fresh = [
        _show("18:00", "MAX", url="https://book/ok-max"),
        _show("19:00", "GOLD", status=SOLD_OUT, url="https://book/sold"),
        _show("20:00", "STANDARD", url=None),
        _show("21:00", "VIP", seats=1, url="https://book/low"),
        _show("22:00", "IMAX", seats=5, url="https://book/ok-imax"),
    ]
    provider = FakeProvider(shows=fresh)
    state = FakeState(_movie_state(snapshot))

    await confirm_add(
        callback=FakeCallback(),
        state=state,
        db=FakeDB(),
        settings=test_settings,
        scheduler=FakeScheduler(),
        provider=FakeProvider(),
        providers=FakeProviders([provider]),
    )

    urls = _urls(captured["keyboard"])
    assert urls == [
        "https://book/ok-max",
        "https://book/low",
        "https://book/ok-imax",
        _day_page(),
    ]
    assert "المتاح دلوقتي" in captured["text"]
    assert provider.calls[0]["force_refresh"] is True
    # Two exact booking buttons share the first row.
    assert len([b for b in captured["keyboard"].inline_keyboard[0] if b.url]) == 2


@pytest.mark.asyncio
async def test_detail_open_shows_today_with_exact_buttons_and_day_page(test_settings):
    today = today_iso(test_settings.timezone)
    provider = FakeProvider(
        shows=[
            _show("18:00", "MAX", day=today, url="https://book/usable"),
            _show("19:00", "GOLD", status=SOLD_OUT, day=today, url="https://book/sold"),
            _show("20:00", "VIP", seats=1, day=today, url="https://book/low"),
            _show("21:00", "STANDARD", url=None, day=today),
        ]
    )
    watch = _watch_row()

    text, keyboard = await watch_flow._watch_detail_payload(
        watch,
        test_settings,
        None,
        None,
        providers=FakeProviders([provider]),
        with_availability=True,
    )

    assert "المتاح دلوقتي" in text
    assert "النهاردة" in text
    assert provider.calls[0]["date"] == today
    assert provider.calls[0]["branch_id"] == "1"
    assert _urls(keyboard) == [
        "https://book/usable",
        "https://book/low",
        f"https://egy.voxcinemas.com/showtimes?c=1&d={today.replace('-', '')}",
    ]
    # The watch settings themselves are still below the availability block.
    assert "Dune" in text


@pytest.mark.asyncio
async def test_detail_uses_the_stored_day_for_a_day_watch(test_settings):
    provider = FakeProvider(
        shows=[_show("18:00", "MAX", day="2026-12-20", url="https://book/day")]
    )
    watch = _watch_row(date="2026-12-20", scope="movie", showtime="*", hall_type="*")

    _, keyboard = await watch_flow._watch_detail_payload(
        watch,
        test_settings,
        None,
        None,
        providers=FakeProviders([provider]),
        with_availability=True,
    )

    assert provider.calls[0]["date"] == "2026-12-20"
    assert "https://book/day" in _urls(keyboard)


@pytest.mark.asyncio
async def test_detail_empty_today_is_honest_and_has_no_session_buttons(
    test_settings,
):
    today = today_iso(test_settings.timezone)
    provider = FakeProvider(shows=[])

    text, keyboard = await watch_flow._watch_detail_payload(
        _watch_row(),
        test_settings,
        None,
        None,
        providers=FakeProviders([provider]),
        with_availability=True,
    )

    assert strings.availability_empty(today) in text
    # Only the branch day page remains, never a fake session button.
    assert _urls(keyboard) == [
        f"https://egy.voxcinemas.com/showtimes?c=1&d={today.replace('-', '')}"
    ]


@pytest.mark.asyncio
async def test_all_days_creation_names_the_chosen_day(monkeypatch, test_settings):
    captured: dict = {}

    async def noop(*args, **kwargs) -> None:
        return None

    async def capture(callback, text, keyboard=None, photo_url=None) -> None:
        captured["text"] = text
        captured["keyboard"] = keyboard

    _patch_watch(monkeypatch, "_ack", noop)
    _patch_watch(monkeypatch, "edit", capture)

    show = _show(url="https://book/all-days")
    state = FakeState(_movie_state([show]))
    state.data["scope"] = "movie_all_dates"

    await confirm_add(
        callback=FakeCallback(),
        state=state,
        db=FakeDB(),
        settings=test_settings,
        scheduler=FakeScheduler(),
        provider=FakeProvider(),
        providers=FakeProviders([FakeProvider(shows=[show])]),
    )

    assert "20/12" in captured["text"]
    assert "https://book/all-days" in _urls(captured["keyboard"])


@pytest.mark.asyncio
async def test_deep_link_watch_open_shows_availability(monkeypatch, test_settings):
    today = today_iso(test_settings.timezone)
    provider = FakeProvider(shows=[_show(day=today, url="https://book/deep")])
    watch = _watch_row()
    captured: dict = {}

    async def capture(message, text, keyboard=None, photo_url=None) -> None:
        captured["text"] = text
        captured["keyboard"] = keyboard

    _patch_watch(monkeypatch, "send", capture)

    await watch_flow.send_watch_detail_message(
        SimpleNamespace(from_user=FakeUser()),
        FakeDB(watch=watch),
        test_settings,
        7,
        provider=FakeProvider(),
        providers=FakeProviders([provider]),
    )

    assert "المتاح دلوقتي" in captured["text"]
    assert "https://book/deep" in _urls(captured["keyboard"])


@pytest.mark.asyncio
async def test_opening_a_watch_triggers_the_availability_block(
    monkeypatch, test_settings
):
    today = today_iso(test_settings.timezone)
    provider = FakeProvider(shows=[_show(day=today, url="https://book/open")])
    watch = _watch_row()
    db = FakeDB(watch=watch)
    captured: dict = {}

    async def noop(*args, **kwargs) -> None:
        return None

    async def capture(callback, text, keyboard=None, photo_url=None) -> None:
        captured["text"] = text
        captured["keyboard"] = keyboard

    _patch_watch(monkeypatch, "_ack", noop)
    _patch_watch(monkeypatch, "edit", capture)

    await watch_settings(
        callback=FakeCallback("w:cfg:7"),
        state=FakeState({}),
        db=db,
        settings=test_settings,
        provider=FakeProvider(),
        providers=FakeProviders([provider]),
    )

    assert "المتاح دلوقتي" in captured["text"]
    assert "https://book/open" in _urls(captured["keyboard"])


@pytest.mark.asyncio
async def test_settings_rerender_does_not_fetch_availability(
    monkeypatch, test_settings
):
    async def unexpected(*args, **kwargs):
        raise AssertionError("settings re-render must not fetch availability")

    _patch_watch(monkeypatch, "_watch_availability", unexpected)
    _patch_watch(monkeypatch, "_follow_availability", unexpected)
    watch = _watch_row()
    db = FakeDB(watch=watch)
    captured: dict = {}

    async def capture(callback, text, keyboard=None, photo_url=None) -> None:
        captured["text"] = text
        captured["keyboard"] = keyboard

    _patch_watch(monkeypatch, "edit", capture)

    await watch_flow._render_watch_detail(
        FakeCallback(), watch, test_settings, None, db
    )

    assert "المتاح دلوقتي" not in captured["text"]
    assert _urls(captured["keyboard"]) == []


@pytest.mark.asyncio
async def test_new_date_watch_never_fetches_or_shows_availability(test_settings):
    provider = FakeProvider(fail=True)
    watch = _watch_row(alert_mode="new_date")

    text, keyboard = await watch_flow._watch_detail_payload(
        watch,
        test_settings,
        None,
        None,
        providers=FakeProviders([provider]),
        with_availability=True,
    )

    assert provider.calls == []
    assert "المتاح دلوقتي" not in text
    assert _urls(keyboard) == []


@pytest.mark.asyncio
async def test_follow_watch_checks_every_branch_today_without_a_day_page(
    test_settings,
):
    today = today_iso(test_settings.timezone)
    provider = FakeProvider(
        by_branch={
            "b1": [_show("18:00", "MAX", branch_id="b1", day=today, url="https://book/b1")],
            "b2": [_show("20:00", "GOLD", branch_id="b2", day=today, url="https://book/b2")],
        }
    )
    rows = [
        _watch_row(follow_all=1, group_id="g1", branch_id="b1", branch_name="Almaza"),
        _watch_row(follow_all=1, group_id="g1", branch_id="b2", branch_name="Mall of Egypt"),
    ]
    watch = rows[0]

    text, keyboard = await watch_flow._watch_detail_payload(
        watch,
        test_settings,
        None,
        FakeDB(rows=rows),
        providers=FakeProviders([provider]),
        with_availability=True,
    )

    assert {call["branch_id"] for call in provider.calls} == {"b1", "b2"}
    assert {call["date"] for call in provider.calls} == {today}
    assert _urls(keyboard) == ["https://book/b1", "https://book/b2"]
    assert "المتاح دلوقتي" in text
    for row in rows:
        assert strings.branch_short_name(
            row["provider"], row["branch_id"], row["branch_name"]
        ) in text


@pytest.mark.asyncio
async def test_follow_watch_with_unreachable_branches_has_no_buttons(test_settings):
    provider = FakeProvider(fail=True)
    rows = [
        _watch_row(follow_all=1, group_id="g1", branch_id="b1", branch_name="Almaza"),
        _watch_row(follow_all=1, group_id="g1", branch_id="b2", branch_name="Mall of Egypt"),
    ]

    text, keyboard = await watch_flow._watch_detail_payload(
        rows[0],
        test_settings,
        None,
        FakeDB(rows=rows),
        providers=FakeProviders([provider]),
        with_availability=True,
    )

    assert strings.availability_unavailable(today_iso(test_settings.timezone)) in text
    assert _urls(keyboard) == []


@pytest.mark.asyncio
async def test_follow_creation_groups_the_snapshot_by_branch(
    monkeypatch, test_settings
):
    captured: dict = {}

    async def noop(*args, **kwargs) -> None:
        return None

    async def capture(callback, text, keyboard=None, photo_url=None) -> None:
        captured["text"] = text
        captured["keyboard"] = keyboard

    _patch_watch(monkeypatch, "_ack", noop)
    _patch_watch(monkeypatch, "edit", capture)

    branches = [
        {
            "provider": "vox",
            "branch_id": "b1",
            "branch_name": "Almaza",
            "movie_id": "m1",
            "movie_name": "Dune",
            "showtimes": [_show(url="https://book/b1")],
        },
        {
            "provider": "vox",
            "branch_id": "b2",
            "branch_name": "Mall of Egypt",
            "movie_id": "m1",
            "movie_name": "Dune",
            "showtimes": [_show("20:00", "GOLD", url="https://book/b2")],
        },
    ]
    state = FakeState(
        {
            "movie_name": "Dune",
            "date": "2026-12-20",
            "required_seats": 2,
            "window_branches": branches,
        }
    )

    await confirm_follow_watch(
        callback=FakeCallback(),
        state=state,
        db=FakeDB(),
        settings=test_settings,
        provider=FakeProvider(),
        providers=FakeProviders([FakeProvider()]),
    )

    assert _urls(captured["keyboard"]) == ["https://book/b1", "https://book/b2"]
    assert "Almaza" in captured["text"]
    assert "Mall of Egypt" in captured["text"]
    assert "المتاح دلوقتي" in captured["text"]


@pytest.mark.asyncio
async def test_window_creation_offers_only_the_chosen_window(monkeypatch, test_settings):
    captured: dict = {}

    async def noop(*args, **kwargs) -> None:
        return None

    async def capture(callback, text, keyboard=None, photo_url=None) -> None:
        captured["text"] = text
        captured["keyboard"] = keyboard

    _patch_watch(monkeypatch, "_ack", noop)
    _patch_watch(monkeypatch, "edit", capture)

    branches = [
        {
            "provider": "vox",
            "branch_id": "b1",
            "branch_name": "Almaza",
            "movie_id": "m1",
            "movie_name": "Dune",
            "showtimes": [
                _show("10:00", "MAX", url="https://book/morning"),
                _show("20:00", "GOLD", status=SOLD_OUT, url="https://book/sold"),
            ],
        },
        {
            "provider": "vox",
            "branch_id": "b2",
            "branch_name": "Mall of Egypt",
            "movie_id": "m1",
            "movie_name": "Dune",
            "showtimes": [_show("21:00", "VIP", url="https://book/evening")],
        },
    ]
    state = FakeState(
        {
            "window": "evening",
            "movie_name": "Dune",
            "date": "2026-12-20",
            "required_seats": 2,
            "window_branches": branches,
        }
    )

    await confirm_window_watch(
        callback=FakeCallback(), state=state, db=FakeDB(), settings=test_settings
    )

    assert _urls(captured["keyboard"]) == ["https://book/evening"]
    assert "المتاح دلوقتي" in captured["text"]


def test_availability_payload_caps_the_buttons():
    shows = [
        _show(
            f"{index % 24:02d}:{index % 60:02d}",
            "MAX",
            seats=5,
            url=f"https://book/{index}",
        )
        for index in range(60)
    ]
    availability = watch_flow._availability_payload(
        shows,
        scope="movie",
        supports_seats=True,
    )

    assert len(availability.sessions) == watch_flow.MAX_AVAILABILITY_BUTTONS


def test_availability_copy_follows_the_language(test_settings):
    day = date_cls(2026, 12, 20).isoformat()
    i18n.set_language("en")
    try:
        assert "20/12" in strings.availability_empty(day)
    finally:
        i18n.set_language("ar")
