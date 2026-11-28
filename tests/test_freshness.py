"""Stale upstream data must be attributed to the cinema that failed."""

from __future__ import annotations

import pytest

import freshness
from http_client import HttpClient, UpstreamError


class Response:
    def __init__(self, status_code: int, text: str = "") -> None:
        self.status_code = status_code
        self.text = text
        self.headers: dict[str, str] = {}


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)

    async def get(self, url, headers=None, timeout=None):
        if self.responses:
            return self.responses.pop(0)
        return Response(200, "<html>ok</html>")


@pytest.mark.asyncio
async def test_stale_menu_read_names_the_cinema_and_its_age(
    db, cache, test_settings, clock
):
    freshness.begin()
    session = FakeSession([Response(200, "<html>fresh</html>")])
    client = HttpClient(test_settings, cache, session=session, clock=clock, sleep=clock.sleep)

    await client.get(
        "https://vox.test/showtimes",
        "vox:menu",
        ttl=100,
        target_key="vox:almaza:2026-12-16",
    )
    clock.advance(200)
    session.responses = [Response(500) for _ in range(3)]

    stale = await client.get(
        "https://vox.test/showtimes",
        "vox:menu",
        ttl=100,
        target_key="vox:almaza:2026-12-16",
        allow_stale=True,
    )

    assert stale.stale is True
    assert freshness.stale() == [("vox", 3)]


@pytest.mark.asyncio
async def test_strict_fetch_never_pretends_stale_data_is_fresh(
    db, cache, test_settings, clock
):
    freshness.begin()
    session = FakeSession([Response(200, "<html>fresh</html>")])
    client = HttpClient(test_settings, cache, session=session, clock=clock, sleep=clock.sleep)

    await client.get(
        "https://premiere.test/api",
        "premiere:menu",
        ttl=100,
        target_key="premiere:1:2026-12-16",
    )
    clock.advance(200)
    session.responses = [Response(500) for _ in range(3)]

    with pytest.raises(UpstreamError):
        await client.get(
            "https://premiere.test/api",
            "premiere:menu",
            ttl=100,
            target_key="premiere:1:2026-12-16",
            allow_stale=False,
        )

    assert freshness.stale() == []


def test_the_oldest_age_wins_and_unknown_names_are_ignored():
    freshness.begin()
    freshness.note("renaissance", 60)
    freshness.note("renaissance", 600)
    freshness.note("", 900)

    assert freshness.stale() == [("renaissance", 10)]


def test_no_record_means_no_notice():
    freshness.begin()
    assert freshness.stale() == []


@pytest.mark.asyncio
async def test_cached_copy_is_reused_while_it_is_still_fresh(
    db, cache, test_settings, clock
):
    freshness.begin()
    session = FakeSession([Response(200, "<html>fresh</html>")])
    client = HttpClient(test_settings, cache, session=session, clock=clock, sleep=clock.sleep)

    first = await client.get("https://vox.test/menu", "vox:menu", ttl=100)
    clock.advance(30)
    second = await client.get("https://vox.test/menu", "vox:menu", ttl=100)

    assert first.from_cache is False
    assert second.from_cache is True
    assert second.text == "<html>fresh</html>"
    assert freshness.stale() == []


@pytest.mark.asyncio
async def test_provider_fallback_names_the_cinema_and_its_age(cache, clock):
    freshness.begin()
    await cache.put_json("vox:movies", [{"id": 1}], ttl=10)

    clock.advance(600)
    data = await cache.get_stale_json("vox:movies", "vox")

    assert data == [{"id": 1}]
    assert freshness.stale() == [("vox", 10)]


@pytest.mark.asyncio
async def test_provider_fallback_within_ttl_is_not_flagged(cache, clock):
    freshness.begin()
    await cache.put_json("vox:movies", [{"id": 1}], ttl=600)

    clock.advance(10)
    assert await cache.get_stale_json("vox:movies", "vox") == [{"id": 1}]
    assert freshness.stale() == []
