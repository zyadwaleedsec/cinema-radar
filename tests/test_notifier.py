"""Poster delivery and its text fallback."""

from __future__ import annotations

from pathlib import Path

import pytest
from aiogram.types import FSInputFile

from models import AVAILABLE, Showtime, WatchEvent
from notifier import Notifier, TelegramSender


class PhotoBot:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.photos: list[dict] = []
        self.messages: list[dict] = []

    async def send_photo(self, **kwargs):
        self.photos.append(kwargs)
        if self.fail:
            raise RuntimeError("Telegram rejected the poster")
        return {"photo": True}

    async def send_message(self, **kwargs):
        self.messages.append(kwargs)
        return {"message": True}


class TextOnlyBot:
    def __init__(self) -> None:
        self.messages: list[dict] = []

    async def send_message(self, **kwargs):
        self.messages.append(kwargs)
        return {"message": True}


@pytest.mark.asyncio
async def test_sender_uses_send_photo_for_movie_poster(test_settings, clock):
    bot = PhotoBot()
    sender = TelegramSender(bot, test_settings, clock=clock, sleep=clock.sleep)

    await sender.send(1, "alert text", photo_url="https://assets.voxcinemas.com/poster.jpg")

    assert len(bot.photos) == 1
    assert bot.photos[0]["photo"] == "https://assets.voxcinemas.com/poster.jpg"
    assert bot.photos[0]["caption"] == "alert text"
    assert bot.messages == []
    assert sender.sent == 1


@pytest.mark.asyncio
async def test_sender_uploads_a_bundled_logo_from_disk(test_settings, clock):
    bot = PhotoBot()
    sender = TelegramSender(bot, test_settings, clock=clock, sleep=clock.sleep)
    logo = Path(__file__).resolve().parent.parent / "assets" / "logo-1024.png"

    await sender.send(1, "digest caption", photo_url=logo)

    assert len(bot.photos) == 1
    assert isinstance(bot.photos[0]["photo"], FSInputFile)
    assert sender.sent == 1


@pytest.mark.asyncio
async def test_sender_does_not_wrap_photo_urls_as_files(test_settings, clock):
    bot = PhotoBot()
    sender = TelegramSender(bot, test_settings, clock=clock, sleep=clock.sleep)

    await sender.send(1, "alert text", photo_url="https://assets/poster.jpg")

    assert bot.photos[0]["photo"] == "https://assets/poster.jpg"


@pytest.mark.asyncio
async def test_sender_falls_back_to_text_when_poster_is_rejected(test_settings, clock):
    bot = PhotoBot(fail=True)
    sender = TelegramSender(bot, test_settings, clock=clock, sleep=clock.sleep)

    await sender.send(1, "alert text", photo_url="https://assets/poster.jpg")

    assert len(bot.photos) == 1
    assert len(bot.messages) == 1
    assert bot.messages[0]["text"] == "alert text"
    assert sender.sent == 1


@pytest.mark.asyncio
async def test_sender_without_photo_support_still_delivers_text(test_settings, clock):
    bot = TextOnlyBot()
    sender = TelegramSender(bot, test_settings, clock=clock, sleep=clock.sleep)

    await sender.send(1, "alert text", photo_url="https://assets/poster.jpg")

    assert len(bot.messages) == 1
    assert bot.messages[0]["text"] == "alert text"

class FakePosters:
    def __init__(self, url: str | None) -> None:
        self.value = url
        self.calls: list[str] = []

    async def url(self, title: str, year: int | None = None) -> str | None:
        self.calls.append(title)
        return self.value


class RecordingSender:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def send(self, chat_id, text, reply_markup=None, photo_url=None, **kwargs):
        self.calls.append(
            {"chat_id": chat_id, "text": text, "photo_url": photo_url, "keyboard": reply_markup}
        )


async def _watch_row(db, poster_url=None):
    user = await db.get_or_create_user(700, watch_limit=5)
    watch_id = await db.add_watch(
        user_id=int(user["id"]),
        provider="vox",
        branch_id="almaza",
        branch_name="Almaza",
        date="2026-12-16",
        movie_id="HO1",
        movie_name="Dune",
        showtime="18:00",
        hall_type="MAX",
        watch_limit=5,
        poster_url=poster_url,
    )
    watch = await db.get_watch(watch_id)
    watch["telegram_id"] = 700
    watch["lang"] = "en"
    return watch_id, watch


def _booking_event() -> WatchEvent:
    return WatchEvent(
        kind="BOOKING_OPENED",
        showtime=Showtime(
            provider="vox",
            branch_id="almaza",
            date="2026-12-16",
            movie_id="HO1",
            movie_name="Dune",
            time="18:00",
            hall_type="MAX",
            status=AVAILABLE,
            seats_available=8,
            booking_url="https://example/booking/1",
        ),
        seats_available=8,
    )


@pytest.mark.asyncio
async def test_watch_alert_fetches_and_stores_a_missing_poster(db, test_settings):
    watch_id, watch = await _watch_row(db)
    posters = FakePosters("https://image.tmdb.org/t/p/w500/dune.jpg")
    sender = RecordingSender()
    notifier = Notifier(sender, db, test_settings, posters=posters)

    await notifier.send_watch_alert(watch, _booking_event())

    assert posters.calls == ["Dune"]
    assert sender.calls[0]["photo_url"] == "https://image.tmdb.org/t/p/w500/dune.jpg"
    assert (await db.get_watch(watch_id))["poster_url"] == posters.value


@pytest.mark.asyncio
async def test_watch_alert_keeps_a_stored_poster_without_a_lookup(db, test_settings):
    watch_id, watch = await _watch_row(db, poster_url="https://image.tmdb.org/p/existing.jpg")
    posters = FakePosters("https://image.tmdb.org/p/new.jpg")
    sender = RecordingSender()
    notifier = Notifier(sender, db, test_settings, posters=posters)

    await notifier.send_watch_alert(watch, _booking_event())

    assert posters.calls == []
    assert sender.calls[0]["photo_url"] == "https://image.tmdb.org/p/existing.jpg"
    assert (await db.get_watch(watch_id))["poster_url"] == "https://image.tmdb.org/p/existing.jpg"


@pytest.mark.asyncio
async def test_watch_alert_caption_stays_under_the_photo_limit(db, test_settings):
    _watch_id, watch = await _watch_row(db)
    watch["movie_name"] = "Dune " * 400
    sender = RecordingSender()
    notifier = Notifier(
        sender, db, test_settings, posters=FakePosters("https://image.tmdb.org/p/dune.jpg")
    )

    await notifier.send_watch_alert(watch, _booking_event())

    assert sender.calls[0]["photo_url"] == "https://image.tmdb.org/p/dune.jpg"
    assert len(sender.calls[0]["text"]) <= 1000


@pytest.mark.asyncio
async def test_long_new_day_card_goes_out_as_text_and_is_never_clipped(db, test_settings):
    _watch_id, watch = await _watch_row(db)
    halls = ("MAX", "Standard", "GOLD", "4DX", "IMAX", "Dolby", "ONYX", "Premium")
    sessions = [
        Showtime(
            provider="vox",
            branch_id="almaza",
            date="2026-12-16",
            movie_id="HO1",
            movie_name="Dune",
            time=f"{hour:02d}:00",
            hall_type=hall,
            status=AVAILABLE,
            booking_url=f"https://example/booking/{hall}-{hour}",
        )
        for hall in halls
        for hour in range(10, 22)
    ]
    event = WatchEvent(
        kind="NEW_DATE_OPENED",
        showtime=sessions[0],
        times=tuple(session.time for session in sessions),
        sessions=tuple(sessions),
    )
    sender = RecordingSender()
    notifier = Notifier(
        sender, db, test_settings, posters=FakePosters("https://image.tmdb.org/p/dune.jpg")
    )

    await notifier.send_watch_alert(watch, event)

    call = sender.calls[0]
    # The poster is dropped rather than clipping the list to a caption.
    assert call["photo_url"] is None
    assert "Premium" in call["text"]
    # Telegram's keyboard ceiling: 48 showtime links plus the day page.
    booking_buttons = [
        button
        for row in call["keyboard"].inline_keyboard
        for button in row
        if button.url and "/booking/" in button.url
    ]
    assert len(booking_buttons) == 48
