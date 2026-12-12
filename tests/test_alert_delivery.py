"""Delivery modes, deferred discovery digests and cross-branch movie openings."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime

import i18n
from broadcaster import Broadcaster
from models import Branch, DiscoveryEvent, Movie, Showtime
from timeutil import expiry_iso, local_date, resolve_timezone


class Sender:
    def __init__(self) -> None:
        self.sent: list[dict[str, object]] = []

    async def send(self, chat_id, text, reply_markup=None, photo_url=None) -> None:
        self.sent.append(
            {
                "chat_id": chat_id,
                "text": text,
                "keyboard": reply_markup,
                "photo_url": photo_url,
            }
        )


def _event(
    kind: str,
    branch: Branch,
    movie: Movie,
    date: str = "2026-12-16",
) -> DiscoveryEvent:
    return DiscoveryEvent(
        kind=kind,
        branch=branch,
        movie=movie,
        date=date,
        showtime=Showtime(
            provider=branch.provider,
            branch_id=branch.id,
            date=date,
            movie_id=movie.id,
            movie_name=movie.name,
            time="18:00",
            hall_type="MAX",
            status="AVAILABLE",
        ),
    )


async def _subscriber(db, settings, telegram_id: int, delivery: str = "instant") -> dict:
    user = await db.get_or_create_user(telegram_id, watch_limit=settings.free_watch_limit)
    await db.upsert_subscription(int(user["id"]), [], [], None, True, delivery=delivery)
    sub = await db.get_subscription(int(user["id"])) or {}
    return {**sub, "telegram_id": telegram_id, "lang": "ar"}


def test_discovery_event_survives_a_json_round_trip():
    event = replace(
        _event(
            "NEW_MOVIE",
            Branch("madina", "Madinaty", "vox"),
            Movie("m1", "Dune", "dune", "vox", duration_minutes=155),
        ),
        detected_at=1234.5,
        reopened=True,
    )

    restored = DiscoveryEvent.from_dict(event.to_dict())

    assert restored.kind == event.kind
    assert restored.branch == event.branch
    assert restored.movie == event.movie
    assert restored.showtime == event.showtime
    assert restored.date == event.date
    assert restored.detected_at == 1234.5
    assert restored.reopened is True


async def test_instant_new_movie_waits_then_names_every_branch(db, test_settings, clock):
    i18n.set_language("ar")
    await _subscriber(db, test_settings, 4101)
    sender = Sender()
    broadcaster = Broadcaster(test_settings, db, sender, clock=clock)
    movie = Movie("m1", "Dune", "dune", "vox")
    events = [
        _event("NEW_MOVIE", Branch("madina", "Madinaty", "vox"), movie),
        _event("NEW_MOVIE", Branch("almaza", "Almaza", "vox"), movie),
    ]

    assert await broadcaster.process(events, now=clock()) == 0
    assert sender.sent == []

    clock.advance(test_settings.movie_open_group_seconds + 1)
    assert await broadcaster.flush_due(now=clock()) == 1

    text = str(sender.sent[0]["text"])
    assert "Madinaty" in text and "Almaza" in text
    assert "2 فرعين" in text or "فرعين" in text
    assert "Dune" in text
    i18n.set_language("ar")


async def test_hourly_delivery_holds_then_flushes_once(db, test_settings, clock):
    i18n.set_language("ar")
    await _subscriber(db, test_settings, 4102, delivery="hourly")
    sender = Sender()
    broadcaster = Broadcaster(test_settings, db, sender, clock=clock)
    branch = Branch("madina", "Madinaty", "vox")
    movie = Movie("m1", "Dune", "dune", "vox")

    await broadcaster.process(
        [_event("NEW_DATE_OPENED", branch, movie)], now=clock()
    )
    assert sender.sent == []

    # The first queued batch goes out on the next check.
    assert await broadcaster.flush_due(now=clock() + 10) == 1
    assert len(sender.sent) == 1

    await broadcaster.process(
        [_event("NEW_SHOWTIMES", branch, movie, date="2026-12-17")],
        now=clock() + 20,
    )
    # Inside the hour: still held.
    assert await broadcaster.flush_due(now=clock() + 30) == 0
    # An hour after the previous digest: delivered.
    assert await broadcaster.flush_due(now=clock() + 3700) == 1
    assert len(sender.sent) == 2
    i18n.set_language("ar")


async def test_daily_delivery_waits_for_the_digest_hour(db, test_settings, clock):
    i18n.set_language("ar")
    await _subscriber(db, test_settings, 4103, delivery="daily")
    sender = Sender()
    broadcaster = Broadcaster(test_settings, db, sender, clock=clock)
    branch = Branch("madina", "Madinaty", "vox")
    movie = Movie("m1", "Dune", "dune", "vox")

    await broadcaster.process([_event("NEW_DATE_OPENED", branch, movie)], now=clock())

    local = datetime.fromtimestamp(
        clock(), tz=resolve_timezone(test_settings.timezone)
    )
    before = local.replace(hour=max(0, test_settings.discovery_digest_hour - 1))
    assert await broadcaster.flush_due(now=before.timestamp()) == 0

    after = local.replace(hour=min(23, test_settings.discovery_digest_hour))
    assert await broadcaster.flush_due(now=after.timestamp()) == 1
    i18n.set_language("ar")


async def test_disabled_provider_events_are_never_delivered(db, test_settings, clock):
    vox_only = replace(test_settings, providers=("vox",))
    subscriber = await _subscriber(db, vox_only, 4110, delivery="hourly")
    sender = Sender()
    broadcaster = Broadcaster(vox_only, db, sender, clock=clock)
    premiere_event = _event(
        "NEW_DATE_OPENED",
        Branch("1", "Premiere Plaza", "premiere"),
        Movie("p1", "Dune", "dune", "premiere"),
    )

    # A live event for a provider that is no longer enabled is ignored.
    assert await broadcaster.process([premiere_event], now=clock()) == 0
    assert sender.sent == []

    # A payload queued before the switch is dropped instead of sent later.
    await db.enqueue_discovery_events(
        int(subscriber["id"]),
        [json.dumps(premiere_event.to_dict(), ensure_ascii=False)],
        due_at=0.0,
    )
    assert await broadcaster.flush_due(now=clock()) == 0
    assert sender.sent == []
    assert await db.pending_discovery_queue() == []


async def test_a_movie_is_not_repeated_beyond_the_daily_limit(db, test_settings, clock):
    i18n.set_language("ar")
    await _subscriber(db, test_settings, 4104)
    branch = Branch("madina", "Madinaty", "vox")
    movie = Movie("m1", "Dune", "dune", "vox")
    day = local_date(clock(), test_settings.timezone).isoformat()
    since = expiry_iso(day, "00:00", test_settings.timezone) or ""
    for _ in range(test_settings.movie_alert_daily_limit):
        await db.record_alert(4104, "vox", "m1", "Dune", "NEW_SHOWTIMES", at=since)

    sender = Sender()
    broadcaster = Broadcaster(test_settings, db, sender, clock=clock)
    sub = await _subscriber(db, test_settings, 4104)
    sent = await broadcaster._send_subscriber(
        sub,
        [_event("NEW_SHOWTIMES", branch, movie)],
        clock(),
    )

    assert sent == 0
    assert sender.sent == []
    i18n.set_language("ar")


async def test_new_subscription_defaults_to_instant(db):
    user = await db.get_or_create_user(4106)
    await db.upsert_subscription(int(user["id"]), [], [], None, True)

    sub = await db.get_subscription(int(user["id"]))
    assert sub is not None
    assert sub["delivery"] == "instant"


async def test_default_migration_is_one_time(db):
    user = await db.get_or_create_user(4107)
    await db.upsert_subscription(int(user["id"]), [], [], None, True, delivery="instant")
    await db.execute("DELETE FROM bot_meta WHERE key = 'delivery_hourly_default'")

    await db.init_schema()

    sub = await db.get_subscription(int(user["id"]))
    assert sub is not None
    assert sub["delivery"] == "hourly"

    # A deliberate choice made later is not rewritten on the next start.
    await db.set_subscription_delivery(int(user["id"]), "instant")
    await db.init_schema()
    sub = await db.get_subscription(int(user["id"]))
    assert sub is not None
    assert sub["delivery"] == "instant"


async def test_single_card_adds_synopsis_and_trailer(db, test_settings, clock):
    i18n.set_language("ar")
    await _subscriber(db, test_settings, 4108)
    sender = Sender()
    broadcaster = Broadcaster(test_settings, db, sender, clock=clock)
    movie = Movie(
        "m1",
        "Dune",
        "dune",
        "vox",
        synopsis="A young heir travels to a desert planet to protect his family.",
        trailer_url="https://video.example/dune",
        duration_minutes=155,
    )
    event = _event("NEW_DATE_OPENED", Branch("madina", "Madinaty", "vox"), movie)

    assert await broadcaster.process([event], now=clock()) == 1

    text = str(sender.sent[0]["text"])
    assert "📝" in text and "desert planet" in text
    urls = [
        button.url
        for row in sender.sent[0]["keyboard"].inline_keyboard
        for button in row
        if button.url
    ]
    assert "https://video.example/dune" in urls
    i18n.set_language("ar")


async def test_switching_delivery_never_turns_alerts_on(db):
    user = await db.get_or_create_user(4105)
    await db.upsert_subscription(int(user["id"]), [], [], None, False)
    await db.set_subscription_delivery(int(user["id"]), "hourly")

    sub = await db.get_subscription(int(user["id"]))
    assert sub is not None
    assert sub["delivery"] == "hourly"
    assert sub["active"] == 0

    # Saving a filter keeps the chosen delivery and the off switch.
    from handlers.settings import _subscription_values

    values = _subscription_values(sub, branch_ids=["vox:madina"])
    await db.upsert_subscription(int(user["id"]), **values)
    refreshed = await db.get_subscription(int(user["id"]))
    assert refreshed is not None
    assert refreshed["delivery"] == "hourly"
    assert refreshed["active"] == 0


def test_settings_offer_two_delivery_modes_under_advanced():
    i18n.set_language("ar")
    try:
        from keyboards import advanced_settings_keyboard, delivery_keyboard, settings_keyboard

        sub = {"active": 1, "delivery": "hourly", "branch_ids": "[]", "event_types": "[]"}
        settings_callbacks = [
            button.callback_data
            for row in settings_keyboard(True).inline_keyboard
            for button in row
            if button.callback_data
        ]
        assert "set:advanced" in settings_callbacks
        assert "set:delivery" not in settings_callbacks

        advanced_callbacks = [
            button.callback_data
            for row in advanced_settings_keyboard(sub).inline_keyboard
            for button in row
            if button.callback_data
        ]
        assert "set:delivery" in advanced_callbacks

        delivery_callbacks = [
            button.callback_data
            for row in delivery_keyboard("hourly").inline_keyboard
            for button in row
            if button.callback_data
        ]
        assert {"dl:instant", "dl:hourly"} <= set(delivery_callbacks)
        assert "dl:daily" not in delivery_callbacks
        screens = (
            i18n.for_language("ar").delivery_text("hourly"),
            i18n.for_language("ar").advanced_settings_text(0, "instant"),
            i18n.for_language("ar").settings_text(True),
        )
        assert all("{DIVIDER}" not in screen for screen in screens)
        assert "ملخص كل ساعة" in screens[0]
    finally:
        i18n.set_language("ar")
