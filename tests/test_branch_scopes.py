"""Cairo / all-VOX shortcuts in the watch and settings pickers."""

from __future__ import annotations

import pytest

from branch_scopes import (
    CAIRO_BRANCH_IDS,
    CAIRO_BRANCH_KEYS,
    branch_in_scope,
    cairo_keys,
    in_cairo,
    key_in_scope,
)
from handlers.watches import _all_cinemas_dates, _collect_window_showtimes
from keyboards import (
    branch_keyboard,
    branches_filter_keyboard,
    cinema_keyboard,
    window_keyboard,
)
from models import Branch, Movie, Showtime

VOX_BRANCHES = [
    Branch("city-centre-almaza", "City Centre Almaza"),
    Branch("mall-of-egypt", "Mall of Egypt"),
    Branch("city-centre-alexandria", "City Centre Alexandria"),
]


def _texts(markup) -> list[str]:
    return [row[0].text for row in markup.inline_keyboard]


def _callbacks(markup) -> list[str]:
    return [button.callback_data for row in markup.inline_keyboard for button in row]


def test_cairo_group_contains_the_two_cairo_branches_only():
    assert CAIRO_BRANCH_IDS == ("city-centre-almaza", "mall-of-egypt")
    assert CAIRO_BRANCH_KEYS == ("vox:city-centre-almaza", "vox:mall-of-egypt")
    assert in_cairo("vox", "city-centre-almaza")
    assert in_cairo("vox", "mall-of-egypt")
    assert not in_cairo("vox", "city-centre-alexandria")
    assert not in_cairo("renaissance", "mall-of-egypt")


def test_scope_helpers_default_to_every_branch():
    for provider, branch_id in (("vox", "city-centre-alexandria"), ("renaissance", "madinty")):
        assert branch_in_scope(provider, branch_id, None)
        assert branch_in_scope(provider, branch_id, "all")
        assert key_in_scope(f"{provider}:{branch_id}", None)

    assert branch_in_scope("vox", "mall-of-egypt", "cairo")
    assert key_in_scope("vox:mall-of-egypt", "cairo")
    assert not branch_in_scope("vox", "city-centre-alexandria", "cairo")
    assert not key_in_scope("vox:city-centre-alexandria", "cairo")


def test_cairo_keys_only_returns_branches_that_exist():
    branches = [*VOX_BRANCHES[:2], {"id": "madinty", "provider": "renaissance"}]
    assert cairo_keys(branches) == ["vox:city-centre-almaza", "vox:mall-of-egypt"]
    assert cairo_keys([{"id": "madinty", "provider": "renaissance"}]) == []


def test_cinema_keyboard_offers_the_cairo_shortcut_before_all():
    callbacks = _callbacks(cinema_keyboard(["vox"]))
    assert callbacks.index("pr:cairo") < callbacks.index("pr:all")
    assert "pr:cairo" in callbacks
    assert "pr:cairo" not in _callbacks(cinema_keyboard(["renaissance"]))


def test_branch_keyboard_lists_branches_then_groups():
    callbacks = _callbacks(branch_keyboard(VOX_BRANCHES, show_groups=True))
    assert callbacks[:3] == ["br:0", "br:1", "br:2"]
    assert callbacks[3] == "bg:cairo"
    assert callbacks[4] == "bg:all"

    # Non-VOX providers never get the VOX-only shortcuts.
    assert "bg:cairo" not in _callbacks(branch_keyboard(VOX_BRANCHES))


def test_branch_keyboard_localizes_known_vox_names():
    texts = _texts(branch_keyboard(VOX_BRANCHES))
    assert texts[:3] == ["سيتي سنتر الماظة", "مول مصر", "سيتي سنتر اسكندرية"]


def test_settings_picker_shows_the_two_presets_first():
    markup = branches_filter_keyboard([b.__dict__ for b in VOX_BRANCHES], [])
    callbacks = _callbacks(markup)
    assert callbacks[:2] == ["fb:all", "fb:cairo"]
    # An empty selection means every branch, so the all row is ticked.
    assert _texts(markup)[0].startswith("✅")

    cairo_only = branches_filter_keyboard(
        [b.__dict__ for b in VOX_BRANCHES], list(CAIRO_BRANCH_KEYS)
    )
    assert _texts(cairo_only)[1].startswith("✅")


def test_settings_picker_hides_cairo_when_no_cairo_branch_exists():
    branches = [{"id": "madinty", "name": "Madinaty", "provider": "renaissance"}]
    assert "fb:cairo" not in _callbacks(branches_filter_keyboard(branches, []))


def test_window_keyboard_uses_the_cairo_follow_label():
    cairo_labels = _texts(window_keyboard(0, 0, 2, scope="cairo"))
    all_labels = _texts(window_keyboard(0, 0, 2))
    assert "فرعين القاهرة" in cairo_labels[0]
    assert "كل فروع فوكس" in all_labels[0]


class _FakeProvider:
    name = "vox"

    def __init__(self, branches, dates=None, showtimes=None):
        self._branches = branches
        self._dates = dates or {}
        self._showtimes = showtimes or {}

    async def get_branches(self):
        return list(self._branches)

    async def get_dates(self, branch_id):
        return list(self._dates.get(branch_id, []))

    async def get_movies(self, branch_id, date):
        return [Movie("m1", "Dune", "dune")]

    async def get_showtimes(self, branch_id, date, movie_id=None, **kwargs):
        return list(self._showtimes.get(branch_id, []))


class _FakeProviders:
    def __init__(self, provider):
        self._provider = provider

    def names(self):
        return (self._provider.name,)

    def get(self, name):
        return self._provider


@pytest.mark.asyncio
async def test_all_cinemas_dates_skips_alexandria_for_cairo_scope():
    provider = _FakeProvider(
        VOX_BRANCHES,
        dates={
            "city-centre-almaza": ["2026-12-12"],
            "mall-of-egypt": ["2026-12-13"],
            "city-centre-alexandria": ["2026-12-14"],
        },
    )
    providers = _FakeProviders(provider)

    assert await _all_cinemas_dates(providers, provider, "cairo") == [
        "2026-12-12",
        "2026-12-13",
    ]
    assert await _all_cinemas_dates(providers, provider, "all") == [
        "2026-12-12",
        "2026-12-13",
        "2026-12-14",
    ]


@pytest.mark.asyncio
async def test_window_showtimes_are_scoped_to_cairo():
    show = Showtime(
        provider="vox",
        branch_id="city-centre-almaza",
        date="2026-12-12",
        movie_id="m1",
        movie_name="Dune",
        time="18:00",
        hall_type="MAX",
        status="AVAILABLE",
    )
    provider = _FakeProvider(
        VOX_BRANCHES,
        showtimes={
            "city-centre-almaza": [show],
            "city-centre-alexandria": [show],
        },
    )
    providers = _FakeProviders(provider)

    cairo = await _collect_window_showtimes(
        providers, provider, "2026-12-12", "Dune", "cairo"
    )
    every = await _collect_window_showtimes(
        providers, provider, "2026-12-12", "Dune", "all"
    )

    assert [item["branch_id"] for item in cairo] == ["city-centre-almaza"]
    assert {item["branch_id"] for item in every} == {
        "city-centre-almaza",
        "city-centre-alexandria",
    }
