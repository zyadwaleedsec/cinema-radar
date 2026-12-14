"""Discovery alerts: poster, cinema brand and a readable card layout."""

from __future__ import annotations

import json
import time
from dataclasses import replace

import i18n
import strings
from broadcaster import (
    DIGEST_LOGO_PATH,
    MAX_DIGEST_CHARS,
    MAX_DIGEST_EVENTS,
    Broadcaster,
    _digest_page,
    _event_line,
    _event_text,
)
from links import cinema_page_url, movie_page_url
from models import Branch, DiscoveryEvent, Movie, Showtime


class _Posters:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def url(self, title: str, year: int | None = None) -> str:
        self.calls.append(title)
        return f"https://image.tmdb.org/t/p/w500/{title}.jpg"


class _Sender:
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


def test_showtimes_card_names_the_cinema_brand_and_branch():
    i18n.set_language("ar")
    text = strings.discovery_new_showtimes(
        "ولا كان عبال", "Madinaty", "2026-11-05", ["21:30", "23:45"], "vox"
    )

    assert "حفلات جديدة نزلت" in text
    assert "ولا كان عبال" in text
    assert "فوكس" in text and "Madinaty" in text
    assert "9:30 م" in text and "11:45 م" in text
    assert "<b>" in text and "<i>" in text


def test_cards_leave_a_blank_line_between_blocks():
    i18n.set_language("ar")
    text = strings.discovery_new_showtimes(
        "ولا كان عبال", "Madinaty", "2026-11-05", ["21:30"], "vox"
    )

    assert "\n\n" in text
    assert text.splitlines()[1] == ""


def test_arabic_cards_are_explicitly_rtl_and_isolate_latin_branches():
    i18n.set_language("ar")
    text = strings.discovery_new_showtimes(
        "ولا كان عبال", "Madinaty", "2026-11-05", ["21:30"], "vox"
    )

    # Every Arabic line starts with RLM, and the Latin branch sits inside an
    # LTR isolate so it cannot flip the surrounding Arabic punctuation.
    assert text.startswith("\u200f")
    assert "\u2066Madinaty\u2069" in text


def test_alert_uses_the_renaissance_brand():
    i18n.set_language("ar")
    text = strings.discovery_new_movie("Dune", "City Stars", None, None, "renaissance")

    assert "رينيسانس" in text
    assert "City Stars" in text


def test_digest_escapes_the_branch_and_keeps_the_brand():
    i18n.set_language("ar")
    text = strings.discovery_digest("<b>Madinaty</b>", 2, ["a", "b"], "vox")

    assert "&lt;b&gt;Madinaty&lt;/b&gt;" in text
    assert "فوكس" in text
    assert "تحديثين جديدين" in text


def test_english_card_uses_the_same_structure():
    i18n.set_language("en")
    text = strings.discovery_new_showtimes("Dune", "Madinaty", "2026-11-05", ["21:30"], "vox")

    assert "New showtimes just dropped" in text
    assert "VOX" in text and "Madinaty" in text
    assert "9:30 PM" in text
    i18n.set_language("ar")


def test_event_text_shows_known_seat_counts():
    i18n.set_language("en")
    show = Showtime(
        provider="vox",
        branch_id="city-stars",
        date="2026-11-05",
        movie_id="m1",
        movie_name="Dune",
        time="21:30",
        hall_type="MAX",
        status="AVAILABLE",
        seats_available=42,
        booking_url="https://example/booking/1",
    )
    event = DiscoveryEvent(
        kind="NEW_SHOWTIMES",
        branch=Branch("city-stars", "City Stars", "vox"),
        movie=Movie("m1", "Dune", "dune"),
        date="2026-11-05",
        showtime=show,
        times=("21:30",),
    )

    text = _event_text(event)
    assert "🪑 42 seats open at the earliest show" in text
    assert "🪑" not in _event_text(replace(event, showtime=replace(show, seats_available=None)))
    i18n.set_language("ar")


def test_event_text_uses_the_branch_provider():
    i18n.set_language("ar")
    event = DiscoveryEvent(
        kind="NEW_SHOWTIMES",
        branch=Branch("city-stars", "City Stars", "renaissance"),
        movie=Movie("m1", "Dune", "dune"),
        date="2026-11-05",
        times=("21:30",),
    )

    assert "رينيسانس" in _event_text(event)


def test_booking_opened_card_has_its_own_copy():
    event = DiscoveryEvent(
        kind="BOOKING_OPENED",
        branch=Branch("madina", "Madinaty", "vox"),
        movie=Movie("m1", "Dune", "dune"),
        date="2026-12-16",
        times=("21:30", "23:45"),
    )

    i18n.set_language("en")
    english = _event_text(event, opened_date="2026-11-09")
    assert "Booking just opened" in english
    assert "Booking opened:" not in english and "Nov 9" not in english
    assert "9:30 PM" in english and "11:45 PM" in english

    i18n.set_language("ar")
    arabic = _event_text(event, opened_date="2026-11-09")
    assert "الحجز فتح" in arabic
    assert "09/11" not in arabic
    assert "9:30 م" in arabic

    line = _event_line(event, opened_date="2026-11-09", multiline=True)
    assert "🎟️" in line
    assert "09/11" not in line
    assert "12/16" in line or "16/12" in line


def test_reopened_card_does_not_promise_seats_without_a_count():
    event = DiscoveryEvent(
        kind="BOOKING_OPENED",
        branch=Branch("madina", "Madinaty", "vox"),
        movie=Movie("m1", "Dune", "dune"),
        date="2026-12-16",
        times=("21:30",),
        reopened=True,
    )

    i18n.set_language("en")
    english = _event_text(event)
    assert "Booking is back" in english
    assert "check the seats" in english
    assert "Seats came back" not in english
    assert "Booking just opened" not in english
    assert "Wednesday 16/12" in english

    i18n.set_language("ar")
    arabic = _event_text(event)
    assert "الحجز رجع متاح" in arabic
    assert "اتأكد إن فيه كراسي" in arabic
    assert "الحجز فتح دلوقتي" not in arabic

    line = _event_line(event, multiline=True)
    assert "🔁" in line
    assert "🪑" not in line
    assert "🎟️" not in line


async def test_new_showtimes_subscribers_also_hear_when_booking_opens(db, test_settings):
    user = await db.get_or_create_user(953, watch_limit=test_settings.free_watch_limit)
    await db.set_user_language(953, "en")
    await db.upsert_subscription(int(user["id"]), [], ["NEW_SHOWTIMES"], None, True, delivery="instant")

    sender = _Sender()
    broadcaster = Broadcaster(test_settings, db, sender)
    event = DiscoveryEvent(
        kind="BOOKING_OPENED",
        branch=Branch("madina", "Madinaty", "vox"),
        movie=Movie("m1", "Dune", "dune"),
        date="2026-12-16",
        times=("21:30",),
        event_key="BOOKING_OPENED:madina:m1:2026-12-16:21:30",
    )

    assert await broadcaster.process([event]) == 1
    assert sender.sent
    assert "Booking just opened" in str(sender.sent[0]["text"])


async def test_one_broken_subscriber_does_not_block_the_rest(db, test_settings):
    for telegram_id in (961, 962):
        user = await db.get_or_create_user(telegram_id, watch_limit=test_settings.free_watch_limit)
        await db.set_user_language(telegram_id, "ar")
        await db.upsert_subscription(int(user["id"]), [], ["NEW_SHOWTIMES"], None, True, delivery="instant")

    sender = _Sender()
    broadcaster = Broadcaster(test_settings, db, sender)
    original = broadcaster._build_message

    async def flaky(telegram_id, events, titles=None, now=None, **kwargs):
        if telegram_id == 961:
            raise RuntimeError("broken preference row")
        return await original(telegram_id, events, titles=titles, now=now, **kwargs)

    broadcaster._build_message = flaky
    event = DiscoveryEvent(
        kind="NEW_SHOWTIMES",
        branch=Branch("madina", "Madinaty", "vox"),
        movie=Movie("m1", "Dune", "dune"),
        date="2026-12-16",
        times=("21:30",),
        event_key="NEW_SHOWTIMES:madina:m1:2026-12-16",
    )

    sent = await broadcaster.process([event])

    assert sent == 1
    assert len(sender.sent) == 1
    assert sender.sent[0]["chat_id"] == 962


async def test_broadcast_resolves_and_sends_the_tmdb_poster(db, test_settings):
    user = await db.get_or_create_user(950, watch_limit=test_settings.free_watch_limit)
    await db.set_user_language(950, "ar")
    await db.upsert_subscription(int(user["id"]), [], ["NEW_SHOWTIMES"], None, True, delivery="instant")

    sender = _Sender()
    posters = _Posters()
    broadcaster = Broadcaster(test_settings, db, sender, posters=posters)
    event = DiscoveryEvent(
        kind="NEW_SHOWTIMES",
        branch=Branch("madina", "Madinaty", "vox"),
        movie=Movie("m1", "Dune", "dune"),
        date="2026-12-16",
        times=("21:30",),
        event_key="NEW_SHOWTIMES:madina:m1:2026-12-16",
    )

    sent = await broadcaster.process([event])

    assert sent == 1
    assert posters.calls == ["Dune"]
    assert sender.sent[0]["photo_url"] == "https://image.tmdb.org/t/p/w500/Dune.jpg"
    assert "فوكس" in str(sender.sent[0]["text"])
    assert "Madinaty" in str(sender.sent[0]["text"])


async def test_multi_movie_digest_uses_the_bot_logo(db, test_settings):
    """One film's poster on a several-film digest misleads the reader."""

    user = await db.get_or_create_user(952, watch_limit=test_settings.free_watch_limit)
    await db.set_user_language(952, "ar")
    await db.upsert_subscription(int(user["id"]), [], [], None, True, delivery="instant")

    sender = _Sender()
    posters = _Posters()
    broadcaster = Broadcaster(test_settings, db, sender, posters=posters)
    branch = Branch("madina", "Madinaty", "vox")
    events = [
        DiscoveryEvent(
            kind="NEW_DATE_OPENED",
            branch=branch,
            movie=Movie("m1", "Dune", "dune", "vox", poster_url="https://assets/1.jpg"),
            date="2026-12-16",
        ),
        DiscoveryEvent(
            kind="NEW_DATE_OPENED",
            branch=branch,
            movie=Movie("m2", "Arrival", "arrival", "vox", poster_url="https://assets/2.jpg"),
            date="2026-12-16",
        ),
    ]

    sent = await broadcaster.process(events)

    assert sent == 1
    assert sender.sent[0]["photo_url"] == DIGEST_LOGO_PATH
    assert DIGEST_LOGO_PATH.is_file()
    assert posters.calls == []


async def test_many_updates_about_one_movie_keep_its_poster(db, test_settings):
    user = await db.get_or_create_user(953, watch_limit=test_settings.free_watch_limit)
    await db.set_user_language(953, "ar")
    await db.upsert_subscription(int(user["id"]), [], [], None, True, delivery="instant")

    sender = _Sender()
    posters = _Posters()
    broadcaster = Broadcaster(test_settings, db, sender, posters=posters)
    branch = Branch("madina", "Madinaty", "vox")
    movie = Movie("m1", "Dune", "dune", "vox", poster_url="https://assets/1.jpg")
    events = [
        DiscoveryEvent(kind="NEW_DATE_OPENED", branch=branch, movie=movie, date="2026-12-16"),
        DiscoveryEvent(
            kind="NEW_SHOWTIMES",
            branch=branch,
            movie=movie,
            date="2026-12-16",
            times=("21:30",),
        ),
    ]

    sent = await broadcaster.process(events)

    assert sent == 1
    assert sender.sent[0]["photo_url"] == "https://assets/1.jpg"
    assert posters.calls == []


def _urls(keyboard) -> list[str]:
    return [button.url for row in keyboard.inline_keyboard for button in row if button.url]


def _callbacks(keyboard) -> list[str]:
    return [
        button.callback_data
        for row in keyboard.inline_keyboard
        for button in row
        if button.callback_data
    ]


def test_movie_page_urls_follow_each_provider():
    assert (
        movie_page_url(Movie("m1", "Dune", "dune", "vox"))
        == "https://egy.voxcinemas.com/movies/dune"
    )
    assert (
        movie_page_url(Movie("dune", "Dune", "dune", "renaissance"))
        == "https://rnscinemas.com/en/movie/dune"
    )
    assert (
        movie_page_url(Movie("dune", "Dune", "dune", "renaissance"), "ar")
        == "https://rnscinemas.com/ar/movie/dune"
    )
    assert (
        movie_page_url(Movie("7651.499", "Ramayana", "7651.499", "premiere"), "ar")
        == "https://www.premiere-cinemas.com/ar/movie-details/7651.499"
    )


def test_cinema_page_falls_back_to_the_provider_listing():
    branch = Branch("5", "Cima Arkan", "premiere")
    assert cinema_page_url(branch, "ar") == ("https://www.premiere-cinemas.com/ar/now-showing")
    vox = Branch("madina", "Madinaty", "vox", "https://egy.voxcinemas.com/cinemas/madina")
    assert cinema_page_url(vox) == "https://egy.voxcinemas.com/cinemas/madina"


def test_stored_renaissance_branch_urls_are_localized():
    branch = Branch(
        "city-stars",
        "City Stars",
        "renaissance",
        "https://rnscinemas.com/en/cinemas/city-stars",
    )

    assert cinema_page_url(branch, "ar") == "https://rnscinemas.com/ar/cinemas/city-stars"
    assert cinema_page_url(branch, "en") == "https://rnscinemas.com/en/cinemas/city-stars"


async def test_single_event_alert_links_to_the_movie_page(db, test_settings):
    i18n.set_language("ar")
    broadcaster = Broadcaster(test_settings, db, _Sender())
    event = DiscoveryEvent(
        kind="NEW_MOVIE",
        branch=Branch("madina", "Madinaty", "vox"),
        movie=Movie("m1", "Dune", "dune", "vox"),
        date="2026-12-16",
    )

    _, keyboard = await broadcaster._build_message(12345, [event])

    assert "https://egy.voxcinemas.com/movies/dune" in _urls(keyboard)
    assert any(callback.startswith("dw:") for callback in _callbacks(keyboard))
    assert "ds:stop" in _callbacks(keyboard)


async def test_multi_showtime_alert_links_to_the_cinemas_day_page(db, test_settings):
    """Several screenings are covered: one session link would hide the rest."""

    i18n.set_language("ar")
    broadcaster = Broadcaster(test_settings, db, _Sender())
    first = Showtime(
        provider="vox",
        branch_id="madina",
        date="2026-12-16",
        movie_id="dune",
        movie_name="Dune",
        time="18:00",
        hall_type="MAX",
        status="AVAILABLE",
        booking_url="https://example/booking/18",
    )
    late = replace(first, time="21:30", booking_url="https://example/booking/21")
    event = DiscoveryEvent(
        kind="NEW_SHOWTIMES",
        branch=Branch("madina", "Madinaty", "vox"),
        movie=Movie("m1", "Dune", "dune", "vox"),
        date="2026-12-16",
        showtime=first,
        booking_url="https://example/booking/18",
        times=("18:00", "21:30"),
        sessions=(first, late),
    )

    _, keyboard = await broadcaster._build_message(12345, [event])
    urls = _urls(keyboard)

    assert "https://egy.voxcinemas.com/showtimes?c=madina&d=20261216" in urls
    assert "https://example/booking/18" not in urls
    labels = [button.text for row in keyboard.inline_keyboard for button in row if button.url]
    assert strings.BTN_ALL_SHOWTIMES_LINK in labels


async def test_vox_card_links_never_leave_the_branch_provider(db, test_settings):
    """A stale movie provider must not send a VOX alert to another cinema."""

    i18n.set_language("ar")
    broadcaster = Broadcaster(test_settings, db, _Sender())
    first = Showtime(
        provider="vox",
        branch_id="madina",
        date="2026-12-16",
        movie_id="dune",
        movie_name="Dune",
        time="18:00",
        hall_type="MAX",
        status="AVAILABLE",
        booking_url="https://example/booking/18",
    )
    late = replace(first, time="21:30", booking_url="https://example/booking/21")
    event = DiscoveryEvent(
        kind="NEW_SHOWTIMES",
        branch=Branch("madina", "Madinaty", "vox"),
        movie=Movie("m1", "Dune", "dune", "renaissance"),
        date="2026-12-16",
        showtime=first,
        booking_url="https://example/booking/18",
        times=("18:00", "21:30"),
        sessions=(first, late),
    )

    _, keyboard = await broadcaster._build_message(12345, [event])
    urls = _urls(keyboard)

    assert urls
    assert all("rnscinemas.com" not in url for url in urls)
    assert "https://egy.voxcinemas.com/showtimes?c=madina&d=20261216" in urls


async def test_digest_alert_links_to_the_cinema_page(db, test_settings):
    i18n.set_language("ar")
    broadcaster = Broadcaster(test_settings, db, _Sender())
    branch = Branch("madina", "Madinaty", "vox", "https://egy.voxcinemas.com/cinemas/madina")
    events = [
        DiscoveryEvent(
            kind="NEW_MOVIE",
            branch=branch,
            movie=Movie("m1", "Dune", "dune", "vox"),
            date="2026-12-16",
        ),
        DiscoveryEvent(
            kind="NEW_MOVIE",
            branch=branch,
            movie=Movie("m2", "Arrival", "arrival", "vox"),
            date="2026-12-16",
        ),
    ]

    _, keyboard = await broadcaster._build_message(12345, events)

    assert "https://egy.voxcinemas.com/cinemas/madina" in _urls(keyboard)
    assert "https://egy.voxcinemas.com/movies/dune" not in _urls(keyboard)


async def _subscribe(db, test_settings, telegram_id: int, kinds: list[str]) -> dict:
    user = await db.get_or_create_user(telegram_id, watch_limit=test_settings.free_watch_limit)
    await db.set_user_language(telegram_id, "ar")
    await db.upsert_subscription(int(user["id"]), [], kinds, None, True, delivery="instant")
    return user


async def test_active_watch_suppresses_the_duplicate_discovery_card(db, test_settings):
    user = await _subscribe(db, test_settings, 971, ["NEW_SHOWTIMES"])
    await db.add_watch(
        user_id=int(user["id"]),
        provider="vox",
        branch_id="madina",
        branch_name="Madinaty",
        date="2026-12-16",
        movie_id="m1",
        movie_name="Dune",
        showtime="*",
        hall_type="*",
        watch_limit=10,
        scope="movie",
    )
    broadcaster = Broadcaster(test_settings, db, _Sender())
    event = DiscoveryEvent(
        kind="NEW_SHOWTIMES",
        branch=Branch("madina", "Madinaty", "vox"),
        movie=Movie("m1", "Dune", "dune", "vox"),
        date="2026-12-16",
        times=("21:30",),
    )

    assert await broadcaster.process([event]) == 0


async def test_a_watch_does_not_hide_a_booking_opened_card(db, test_settings):
    user = await _subscribe(db, test_settings, 975, ["NEW_SHOWTIMES"])
    await db.add_watch(
        user_id=int(user["id"]),
        provider="vox",
        branch_id="madina",
        branch_name="Madinaty",
        date="*",
        movie_id="m1",
        movie_name="Dune",
        showtime="*",
        hall_type="*",
        watch_limit=10,
        scope="movie_all_dates",
    )
    broadcaster = Broadcaster(test_settings, db, _Sender())
    event = DiscoveryEvent(
        kind="BOOKING_OPENED",
        branch=Branch("madina", "Madinaty", "vox"),
        movie=Movie("m1", "Dune", "dune"),
        date="2026-12-23",
        times=("22:00",),
        event_key="BOOKING_OPENED:madina:m1:2026-12-23:22:00",
    )

    assert await broadcaster.process([event]) == 1


async def test_a_seats_only_watch_does_not_hide_new_movie_news(db, test_settings):
    user = await _subscribe(db, test_settings, 972, ["NEW_SHOWTIMES"])
    await db.add_watch(
        user_id=int(user["id"]),
        provider="vox",
        branch_id="madina",
        branch_name="Madinaty",
        date="2026-12-16",
        movie_id="m1",
        movie_name="Dune",
        showtime="*",
        hall_type="*",
        watch_limit=10,
        scope="movie",
        alert_mode="seats",
    )
    broadcaster = Broadcaster(test_settings, db, _Sender())
    event = DiscoveryEvent(
        kind="NEW_SHOWTIMES",
        branch=Branch("madina", "Madinaty", "vox"),
        movie=Movie("m1", "Dune", "dune", "vox"),
        date="2026-12-16",
        times=("21:30",),
    )

    assert await broadcaster.process([event]) == 1


async def test_a_watch_for_another_date_does_not_suppress_the_card(db, test_settings):
    user = await _subscribe(db, test_settings, 973, ["NEW_SHOWTIMES"])
    await db.add_watch(
        user_id=int(user["id"]),
        provider="vox",
        branch_id="madina",
        branch_name="Madinaty",
        date="2026-12-17",
        movie_id="m1",
        movie_name="Dune",
        showtime="*",
        hall_type="*",
        watch_limit=10,
        scope="movie",
    )
    broadcaster = Broadcaster(test_settings, db, _Sender())
    event = DiscoveryEvent(
        kind="NEW_SHOWTIMES",
        branch=Branch("madina", "Madinaty", "vox"),
        movie=Movie("m1", "Dune", "dune", "vox"),
        date="2026-12-16",
        times=("21:30",),
    )

    assert await broadcaster.process([event]) == 1


async def test_all_dates_watch_covers_any_discovery_date(db, test_settings):
    user = await _subscribe(db, test_settings, 974, ["NEW_DATE_OPENED"])
    await db.add_watch(
        user_id=int(user["id"]),
        provider="vox",
        branch_id="madina",
        branch_name="Madinaty",
        date="*",
        movie_id="m1",
        movie_name="Dune",
        showtime="*",
        hall_type="*",
        watch_limit=10,
        scope="movie_all_dates",
    )
    broadcaster = Broadcaster(test_settings, db, _Sender())
    event = DiscoveryEvent(
        kind="NEW_DATE_OPENED",
        branch=Branch("madina", "Madinaty", "vox"),
        movie=Movie("m1", "Dune", "dune", "vox"),
        date="2026-12-20",
    )

    assert await broadcaster.process([event]) == 0


async def test_digest_caps_lines_and_summarises_the_rest(db, test_settings):
    i18n.set_language("ar")
    broadcaster = Broadcaster(test_settings, db, _Sender())
    branch = Branch("madina", "Madinaty", "vox")
    events = [
        DiscoveryEvent(
            kind="NEW_MOVIE",
            branch=branch,
            movie=Movie(f"m{index}", f"Movie {index}", f"m{index}", "vox"),
            date="2026-12-16",
        )
        for index in range(15)
    ]

    text, keyboard = await broadcaster._build_message(12345, events)

    assert "15 تحديث جديد" in text
    assert f"و{len(events) - MAX_DIGEST_EVENTS} تحديثات جديدة كمان" in text
    assert "Movie 0" in text
    assert f"Movie {MAX_DIGEST_EVENTS}" not in text
    token = next(cb for cb in _callbacks(keyboard) if cb.startswith("dw:")).split(":", 1)[1]
    action = await db.get_discovery_action(token)
    assert action is not None
    assert len(json.loads(action["payload"])) == MAX_DIGEST_EVENTS


async def test_large_digest_is_split_so_every_update_is_visible(db, test_settings):
    i18n.set_language("ar")
    broadcaster = Broadcaster(test_settings, db, _Sender())
    branch = Branch("madina", "Madinaty", "vox")
    events = [
        DiscoveryEvent(
            kind="NEW_MOVIE",
            branch=branch,
            movie=Movie(f"m{index}", f"Movie {index:02d}", f"m{index}", "vox"),
            date="2026-12-16",
        )
        for index in range(15)
    ]

    messages = await broadcaster._build_messages(12345, events)

    assert len(messages) >= 2
    texts = [text for text, _ in messages]
    # Each update appears exactly once across the pages, with nothing hidden.
    for index in range(15):
        name = f"Movie {index:02d}"
        assert sum(name in text for text in texts) == 1
    assert all("كمان" not in text for text in texts)
    assert "15 تحديث" in texts[0]
    assert f"صفحة 1 من {len(messages)}" in texts[0]
    assert f"صفحة {len(messages)} من {len(messages)}" in texts[-1]
    # Only the non-final pages point to the message that follows.
    assert "الرسالة اللي بعدها" in texts[0]
    assert "الرسالة اللي بعدها" not in texts[-1]


async def test_fair_order_gives_the_quietest_cinemas_the_next_slots(db, test_settings):
    user = await db.get_or_create_user(970, watch_limit=test_settings.free_watch_limit)
    for index in range(5):
        await db.add_discovery_action(
            f"fair-{index}",
            970,
            "downtown",
            "DownTown",
            "2026-11-16",
            f"m{index}",
            f"Movie {index}",
            "renaissance",
        )

    def group(provider: str, branch_id: str) -> list[DiscoveryEvent]:
        return [
            DiscoveryEvent(
                kind="NEW_DATE_OPENED",
                branch=Branch(branch_id, branch_id, provider),
                movie=Movie(f"{provider}-movie", "Dune", "dune"),
                date="2026-11-20",
            )
        ]

    groups = {
        ("renaissance", "downtown"): group("renaissance", "downtown"),
        ("vox", "almaza"): group("vox", "almaza"),
        ("premiere", "3"): group("premiere", "3"),
    }
    broadcaster = Broadcaster(test_settings, db, _Sender())
    ordered = await broadcaster._fair_branch_order(
        {"telegram_id": 970, "user_id": int(user["id"])}, groups, time.time()
    )

    assert [events[0].branch.provider for events in ordered] == [
        "premiere",
        "vox",
        "renaissance",
    ]


async def test_provider_cap_reserves_slots_for_the_other_cinemas(db, test_settings):
    user = await db.get_or_create_user(972, watch_limit=test_settings.free_watch_limit)
    sub = {
        "user_id": int(user["id"]),
        "telegram_id": 972,
        "lang": "ar",
        "branch_ids": "[]",
        "event_types": "[]",
        "hall_type": None,
        "active": 1,
    }
    for index in range(test_settings.discovery_provider_cap):
        await db.add_discovery_action(
            f"cap-{index}",
            972,
            "downtown",
            "DownTown",
            "2026-11-16",
            f"m{index}",
            f"M{index}",
            "renaissance",
        )
    events = [
        DiscoveryEvent(
            kind="NEW_DATE_OPENED",
            branch=Branch("downtown", "DownTown", "renaissance"),
            movie=Movie("r", "R", "r"),
            date="2026-11-20",
        ),
        DiscoveryEvent(
            kind="NEW_DATE_OPENED",
            branch=Branch("almaza", "Almaza", "vox"),
            movie=Movie("v", "V", "v"),
            date="2026-11-20",
        ),
    ]
    sender = _Sender()
    broadcaster = Broadcaster(test_settings, db, sender)

    sent = await broadcaster._send_subscriber(sub, events, time.time())

    assert sent == 1
    assert "فوكس" in str(sender.sent[0]["text"])


def test_showtime_lines_cap_the_visible_times():
    i18n.set_language("ar")
    line = strings.discovery_line_new_showtimes(
        "Dune", tuple(f"{hour:02d}:00" for hour in range(9, 18))
    )

    assert "كمان" in line
    assert line.count("—") == 1


def _showtime(movie: str, date: str, time: str, hall: str) -> Showtime:
    return Showtime("vox", "b1", date, movie, movie, time, hall, "AVAILABLE")


def test_digest_line_names_the_two_best_screen_formats():
    i18n.set_language("ar")
    event = DiscoveryEvent(
        kind="NEW_DATE_OPENED",
        branch=Branch("b1", "Almaza", "vox"),
        movie=Movie("m1", "Dune", "dune"),
        date="2026-12-17",
        sessions=(
            _showtime("Dune", "2026-12-17", "14:00", "Standard"),
            _showtime("Dune", "2026-12-17", "18:00", "MAX"),
            _showtime("Dune", "2026-12-17", "21:00", "IMAX"),
        ),
    )

    line = _event_line(event)

    assert line.startswith("📅")
    assert "Dune" in line
    assert "IMAX" in line and "MAX" in line
    assert "Standard" not in line
    assert "…" in line


def test_single_new_date_card_shows_the_format_next_to_the_date():
    i18n.set_language("en")
    try:
        text = strings.discovery_new_date(
            "Dune", "Almaza", "2026-12-17", "vox", "IMAX"
        )
    finally:
        i18n.set_language("ar")

    assert "🎭 IMAX" in text
    assert "Dune" in text


def test_digest_stops_before_the_photo_caption_limit():
    i18n.set_language("ar")
    branch = Branch("madina", "Madinaty", "vox")
    events = [
        DiscoveryEvent(
            kind="NEW_SHOWTIMES",
            branch=branch,
            movie=Movie(f"m{index}", f"Movie {index} With A Very Long Title", f"m{index}"),
            date="2026-12-16",
            times=("13:00", "15:00", "17:00", "19:00", "21:00", "23:00"),
        )
        for index in range(15)
    ]

    visible, lines = _digest_page(events, {})

    assert 0 < len(visible) <= MAX_DIGEST_EVENTS
    assert sum(len(line) + 4 for line in lines) <= MAX_DIGEST_CHARS
