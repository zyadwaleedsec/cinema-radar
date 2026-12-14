"""Alert layout and links: one fact per line, one link per card."""

from __future__ import annotations

import i18n
import strings
from models import AVAILABLE, Showtime, WatchEvent
from notifier import Notifier
from ui.theme import DIVIDER


def _showtime(time: str, booking_url: str | None = "https://example/booking/1") -> Showtime:
    return Showtime(
        provider="vox",
        branch_id="madina",
        date="2026-12-16",
        movie_id="dune",
        movie_name="Dune",
        time=time,
        hall_type="MAX",
        status=AVAILABLE,
        booking_url=booking_url,
    )


def _session(time: str, hall: str, booking_url: str | None) -> Showtime:
    return Showtime(
        provider="vox",
        branch_id="madina",
        date="2026-12-16",
        movie_id="dune",
        movie_name="Dune",
        time=time,
        hall_type=hall,
        status=AVAILABLE,
        booking_url=booking_url,
    )


def _watch() -> dict:
    return {
        "id": 7,
        "telegram_id": 12345,
        "provider": "vox",
        "branch_id": "madina",
        "branch_name": "Madinaty",
        "movie_id": "dune",
        "movie_name": "Dune",
        "scope": "movie",
        "poster_url": None,
        "trailer_url": None,
        "duration_minutes": 155,
        "rating": "+12",
        "language": "English",
        "imax_status": None,
    }


def _urls_by_label(keyboard) -> dict[str, str]:
    return {
        button.text: button.url
        for row in keyboard.inline_keyboard
        for button in row
        if getattr(button, "url", None)
    }


def test_multi_showtime_watch_alert_opens_every_showtime(test_settings):
    # One specific session's link would hide the other sessions the alert
    # covers, so the card opens the branch's day page with an explicit label.
    i18n.set_language("ar")
    notifier = Notifier(None, None, test_settings)
    event = WatchEvent(
        kind="NEW_SHOWTIMES",
        showtime=_showtime("18:00"),
        times=("18:00", "21:30"),
    )

    _, keyboard = notifier._watch_alert_payload(
        {**_watch(), "date": "2026-12-16"}, event
    )
    urls = _urls_by_label(keyboard)

    assert (
        urls[strings.BTN_ALL_SHOWTIMES_LINK]
        == "https://egy.voxcinemas.com/showtimes?c=madina&d=20261216"
    )
    assert "https://example/booking/1" not in urls.values()


def test_single_showtime_watch_alert_keeps_the_exact_session_link(test_settings):
    i18n.set_language("ar")
    notifier = Notifier(None, None, test_settings)
    event = WatchEvent(kind="BOOKING_OPENED", showtime=_showtime("18:00"))
    watch = {**_watch(), "scope": "showtime", "showtime": "18:00"}

    _, keyboard = notifier._watch_alert_payload(watch, event)
    urls = _urls_by_label(keyboard)

    assert urls[strings.BTN_OPEN_BOOKING] == "https://example/booking/1"


def test_movie_watch_with_one_session_keeps_the_exact_session_link(test_settings):
    # The card names one showtime; the button must open that showtime, not a
    # generic movie page that may default to a different (full) day.
    i18n.set_language("ar")
    notifier = Notifier(None, None, test_settings)
    event = WatchEvent(
        kind="BOOKING_OPENED",
        showtime=_showtime("18:00"),
        times=("18:00",),
    )

    _, keyboard = notifier._watch_alert_payload(_watch(), event)
    urls = _urls_by_label(keyboard)

    assert urls[strings.BTN_OPEN_BOOKING] == "https://example/booking/1"


def test_all_dates_multi_session_alert_opens_the_event_day(test_settings):
    # A movie-wide watch stores date="*"; the day link must still be the day
    # named on the card, not the movie page.
    i18n.set_language("ar")
    notifier = Notifier(None, None, test_settings)
    event = WatchEvent(
        kind="BOOKING_OPENED",
        showtime=_showtime("18:00"),
        times=("18:00", "21:30"),
    )

    _, keyboard = notifier._watch_alert_payload({**_watch(), "date": "*"}, event)
    urls = _urls_by_label(keyboard)

    assert (
        urls[strings.BTN_ALL_SHOWTIMES_LINK]
        == "https://egy.voxcinemas.com/showtimes?c=madina&d=20261216"
    )


def test_multi_session_alert_offers_each_exact_session(test_settings):
    # The card names each screening, so each one must be one tap away.  The
    # day page stays as the fallback for anything not named on the card.
    i18n.set_language("ar")
    notifier = Notifier(None, None, test_settings)
    early = _session("18:00", "MAX", "https://example/booking/max-1800")
    late = _session("21:30", "Standard", "https://example/booking/std-2130")
    event = WatchEvent(
        kind="BOOKING_OPENED",
        showtime=early,
        times=("18:00", "21:30"),
        sessions=(early, late),
    )

    _, keyboard = notifier._watch_alert_payload({**_watch(), "date": "*"}, event)
    urls = _urls_by_label(keyboard)

    assert (
        urls[strings.session_button_label("18:00", "MAX")]
        == "https://example/booking/max-1800"
    )
    assert (
        urls[strings.session_button_label("21:30", "Standard")]
        == "https://example/booking/std-2130"
    )
    assert (
        urls[strings.BTN_ALL_SHOWTIMES_LINK]
        == "https://egy.voxcinemas.com/showtimes?c=madina&d=20261216"
    )


def test_big_alert_caps_the_times_and_names_the_rest(test_settings):
    i18n.set_language("ar")
    notifier = Notifier(None, None, test_settings)
    event = WatchEvent(
        kind="SEATS_AVAILABLE",
        showtime=_showtime("12:00"),
        times=tuple(f"{hour:02d}:00" for hour in range(12, 20)),
    )

    text, keyboard = notifier._watch_alert_payload(_watch(), event)
    labels = [button.text for row in keyboard.inline_keyboard for button in row if button.url]

    assert "و4 حفلات كمان" in text
    assert strings.BTN_ALL_SHOWTIMES_LINK in labels


def test_watch_alert_puts_each_fact_on_its_own_line(test_settings):
    i18n.set_language("ar")
    notifier = Notifier(None, None, test_settings)
    event = WatchEvent(kind="BOOKING_OPENED", showtime=_showtime("18:00"))

    text, _ = notifier._watch_alert_payload(_watch(), event)
    lines = text.splitlines()

    assert "" in lines
    # One blank line separates sections, so each block stays readable.
    title_row = next(index for index, line in enumerate(lines) if "Dune" in line)
    assert lines[title_row - 1] == ""
    assert lines[title_row - 2].startswith(DIVIDER)
    assert lines[title_row + 1] == ""
    assert "Madinaty" in lines[title_row + 2]
    assert any("📅" in line and "🕐" not in line for line in lines)
    assert not any("الحجز فتح:" in line for line in lines)
    assert any("🕐" in line and "MAX" in line for line in lines)
    i18n.set_language("ar")


def test_reopened_watch_alert_without_a_count_reports_the_link(test_settings):
    i18n.set_language("ar")
    notifier = Notifier(None, None, test_settings)
    event = WatchEvent(
        kind="BOOKING_OPENED",
        showtime=_showtime("18:00"),
        previous_status="SOLD_OUT",
        reopened=True,
    )

    text, _ = notifier._watch_alert_payload(_watch(), event)

    assert "الحجز رجع متاح" in text
    assert "كانت كاملة" in text
    assert "اتأكد إن فيه كراسي" in text
    assert "كراسي رجعت" not in text
    assert "الحجز فتح" not in text


def test_reopened_watch_alert_keeps_the_seat_claim_when_a_count_is_known(test_settings):
    i18n.set_language("ar")
    notifier = Notifier(None, None, test_settings)
    event = WatchEvent(
        kind="BOOKING_OPENED",
        showtime=_showtime("18:00"),
        previous_status="SOLD_OUT",
        seats_available=8,
        reopened=True,
    )

    text, _ = notifier._watch_alert_payload(_watch(), event)

    assert "كراسي رجعت" in text
    assert "8" in text


def test_new_date_alert_is_about_booking_not_seats():
    i18n.set_language("en")
    date_text = strings.alert_new_date(
        "Dune", "Madinaty", "2026-12-16", [("MAX", ["18:00"])]
    )
    assert "A new day just opened" in date_text
    assert "🪑" not in date_text
    assert "seat" not in date_text.lower()

    show_text = strings.alert_new_showtimes(
        "Dune", "Madinaty", "2026-12-16", ["18:00"], 3
    )
    assert "🪑 3 seats open" in show_text
    assert "🪑" not in strings.alert_new_showtimes(
        "Dune", "Madinaty", "2026-12-16", ["18:00"]
    )

    i18n.set_language("ar")
    arabic = strings.alert_new_date(
        "Dune", "Madinaty", "2026-12-16", [("MAX", ["18:00"])]
    )
    assert "يوم جديد فتح للحجز" in arabic
    assert "🪑" not in arabic
    assert "كرسي" not in arabic
    i18n.set_language("ar")


def test_new_day_alert_lists_every_hall_and_every_showtime():
    i18n.set_language("ar")
    groups = [
        ("MAX", ["18:00", "21:30"]),
        ("Standard", [f"{hour:02d}:00" for hour in range(10, 22)]),
        ("GOLD", ["23:15"]),
    ]

    text = strings.alert_new_date("Dune", "الماظة", "2026-12-16", groups)

    assert "🎭 3 قاعات" in text
    headings = [line for line in text.splitlines() if "🎭 <b>" in line]
    assert any("MAX" in line for line in headings)
    assert any("Standard" in line for line in headings)
    assert any("Gold" in line for line in headings)
    for hour in range(10, 22):
        assert f"{hour % 12 or 12}:00" in text
    # No cap and no "and N more" tail: the whole day is on the card.
    assert "وحفلة كمان" not in text
    assert "حفلات كمان" not in text
    # Mixed Latin halls and Arabic times stay readable: every line is RTL and
    # the times live in an LTR isolate.
    assert all(
        line.startswith("\u200f")
        for line in text.splitlines()
        if line.strip() and not line.startswith("━")
    )
    assert "\u2066" in text
    i18n.set_language("ar")


def test_new_day_alert_orders_halls_max_then_standard_then_gold(test_settings):
    i18n.set_language("ar")
    notifier = Notifier(None, None, test_settings)
    sessions = (
        _session("18:00", "Standard", "https://example/booking/1"),
        _session("21:30", "4DX", "https://example/booking/2"),
        _session("23:15", "GOLD", "https://example/booking/3"),
        _session("22:00", "MAX", "https://example/booking/4"),
    )
    event = WatchEvent(
        kind="NEW_DATE_OPENED",
        showtime=sessions[0],
        times=("18:00", "21:30", "22:00", "23:15"),
        sessions=sessions,
    )

    text, _ = notifier._watch_alert_payload(_watch(), event)

    assert (
        text.index("MAX")
        < text.index("Standard")
        < text.index("Gold")
        < text.index("4DX")
    )
    i18n.set_language("ar")


def test_new_day_alert_has_a_button_for_every_showtime(test_settings):
    i18n.set_language("ar")
    notifier = Notifier(None, None, test_settings)
    sessions = (
        _session("18:00", "Standard", "https://example/booking/1"),
        _session("21:30", "MAX", "https://example/booking/2"),
        _session("23:45", "MAX", None),
    )
    event = WatchEvent(
        kind="NEW_DATE_OPENED",
        showtime=sessions[0],
        times=("18:00", "21:30", "23:45"),
        sessions=sessions,
    )

    # An all-days watch stores date="*", yet the day link must be the opened
    # day, not the movie page.
    _, keyboard = notifier._watch_alert_payload({**_watch(), "date": "*"}, event)
    buttons = [button for row in keyboard.inline_keyboard for button in row]
    urls = {button.url for button in buttons if getattr(button, "url", None)}

    assert {"https://example/booking/1", "https://example/booking/2"} <= urls
    # A session without a booking link gets no dead button.
    assert len([url for url in urls if "/booking/" in url]) == 2
    # The day page stays as the safety net and uses the event date.
    assert "https://egy.voxcinemas.com/showtimes?c=madina&d=20261216" in urls
    labels = [button.text for button in buttons if getattr(button, "url", None)]
    assert any("MAX" in label and "9:30 م" in label for label in labels)
    i18n.set_language("ar")


def test_seat_alert_distinguishes_comeback_from_first_availability():
    from models import SOLD_OUT

    i18n.set_language("en")
    back = strings.alert_seats_available(
        "Dune", "MAX", "18:00", "Madinaty", 12, "2026-12-16", previous_status=SOLD_OUT
    )
    assert "Seats are back" in back
    assert "12 seats" in back

    fresh = strings.alert_seats_available(
        "Dune", "MAX", "18:00", "Madinaty", 4, "2026-12-16", previous_status="AVAILABLE"
    )
    assert "Seats are available" in fresh
    assert "came back" not in fresh
    assert "4 seats" in fresh

    movie_back = strings.alert_movie_seats_available(
        "Dune", "Madinaty", "2026-12-16", ["18:00"], 8, previous_status=SOLD_OUT
    )
    assert "Seats are back" in movie_back

    i18n.set_language("ar")
    arabic = strings.alert_seats_available(
        "Dune", "MAX", "18:00", "Madinaty", 12, "2026-12-16", previous_status=SOLD_OUT
    )
    assert "كراسي رجعت" in arabic
    assert "يوم جديد" not in arabic
    i18n.set_language("ar")


def test_showtime_alerts_leave_a_blank_line_between_sections():
    i18n.set_language("ar")
    text = strings.alert_new_showtimes("Dune", "Madinaty", "2026-12-16", ["18:00", "21:30"])
    lines = text.splitlines()

    assert "" in lines
    title_row = next(index for index, line in enumerate(lines) if "Dune" in line)
    assert lines[title_row - 1] == ""
    assert lines[title_row - 2].startswith(DIVIDER)
    assert lines[title_row + 1] == ""
    assert "Madinaty" in lines[title_row + 2]
    assert any("📅" in line for line in lines)
    assert any("🕘" in line and "9:30 م" in line for line in lines)

    i18n.set_language("en")
    english = strings.alert_new_showtimes("Dune", "Madinaty", "2026-12-16", ["18:00", "21:30"])
    english_lines = english.splitlines()
    assert "" in english_lines
    assert any("🏢 Madinaty" in line for line in english_lines)
    assert any("🕘" in line for line in english_lines)
    i18n.set_language("ar")
