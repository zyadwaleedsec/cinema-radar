"""Alert messages for bookings, new dates, showtimes and seat changes."""

from __future__ import annotations

from i18n.base import esc
from models import SOLD_OUT
from ui.theme import DIVIDER

from .common import (
    _blocks,
    _count,
    _seats,
    _showtimes,
    _stack,
    _times_list,
    format_clock,
    format_label,
    format_time,
    relative_date,
)


# --------------------------------------------------------------------- alerts
def alert_booking_opened(
    movie: str,
    hall: str,
    time: str,
    branch: str,
    seats: int | None,
    date: str,
    opened_date: str | None = None,
) -> str:
    return _blocks(
        f"🎟️ <b>Booking is open</b>\n{DIVIDER}",
        f"🎬 <b>{esc(movie)}</b>",
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 {relative_date(date)}",
            f"🕐 {format_time(time)} · {esc(hall)}",
            f"🪑 {_seats(seats)} open" if seats else "",
        ),
        "Book now — before the good seats go.",
    )


def alert_seats_available(
    movie: str,
    hall: str,
    time: str,
    branch: str,
    seats: int | None,
    date: str,
    previous_status: str | None = None,
) -> str:
    came_back = previous_status == SOLD_OUT
    if came_back and seats:
        title = "🪑 <b>Seats are back</b>"
    elif came_back:
        # VOX exposes no seat count, and its listing can attach a booking link
        # to a full seat map.  Report the link honestly instead of promising
        # seats that may not exist.
        title = "🔁 <b>Booking is back</b>"
    else:
        title = "🪑 <b>Seats are available</b>"
    if came_back and seats:
        body = f"The show was full. <b>{_seats(seats)}</b> just came back.\nBook before it fills again."
    elif came_back:
        body = "The show was full and the booking link is back.\nCheck the seats before you book."
    elif seats:
        body = f"<b>{_seats(seats)}</b> open for this show.\nPick your seat below."
    else:
        body = "Seats are open for this show.\nPick yours below."
    return _blocks(
        f"{title}\n{DIVIDER}",
        f"🎬 <b>{esc(movie)}</b>",
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 {relative_date(date)}",
            f"🕐 {format_time(time)} · {esc(hall)}",
        ),
        body,
    )


def alert_movie_booking_opened(
    movie: str,
    branch: str,
    date: str,
    times: list[str],
    seats: int | None = None,
    opened_date: str | None = None,
) -> str:
    times_text = _times_list(times)
    return _blocks(
        f"🎟️ <b>Booking is open for this movie</b>\n{DIVIDER}",
        f"🎬 <b>{esc(movie)}</b>",
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 {relative_date(date)}",
            f"🕘 {times_text}" if times_text else "",
            f"🪑 {_seats(seats)} open" if seats else "",
        ),
        "Pick the show that suits you below.",
    )


def alert_movie_seats_available(
    movie: str,
    branch: str,
    date: str,
    times: list[str],
    seats: int | None = None,
    previous_status: str | None = None,
) -> str:
    times_text = _times_list(times)
    came_back = previous_status == SOLD_OUT
    if came_back and seats:
        title = "🪑 <b>Seats are back</b>"
    elif came_back:
        title = "🔁 <b>Booking is back</b>"
    else:
        title = "🪑 <b>Seats are available</b>"
    if came_back and seats:
        body = "These shows were full and the seats are back.\nPick your showtime below."
    elif came_back:
        body = "These shows were full and the booking link is back.\nCheck the seats before you book."
    else:
        body = "Seats are open for this movie.\nPick your showtime below."
    return _blocks(
        f"{title}\n{DIVIDER}",
        f"🎬 <b>{esc(movie)}</b>",
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 {relative_date(date)}",
            f"🕘 {times_text}" if times_text else "",
            f"🪑 {_seats(seats)} open" if seats else "",
        ),
        body,
    )


def _hall_heading(hall: str | None) -> str:
    label = (hall or "").strip()
    if not label or label == "*":
        return "Show"
    return format_label(label)


def _after_midnight(value: str) -> bool:
    head = (value or "").strip().split(":", 1)[0]
    return head.isdigit() and int(head) < 6


def _all_times(times: list[str] | tuple[str, ...]) -> str:
    """Every showtime of one hall, with no cap and no "and N more" tail."""

    return " · ".join(format_time(value) for value in times)


def session_button_label(time: str, hall: str | None = None) -> str:
    """One compact label for a per-showtime booking button."""

    clock = format_clock(time)
    if _after_midnight(time):
        clock = f"{clock} 🌙"
    label = (hall or "").strip()
    return f"{format_label(label)} · {clock}" if label and label != "*" else clock


def alert_new_date(
    movie: str,
    branch: str,
    date: str,
    groups: list[tuple[str | None, list[str]]],
) -> str:
    total = sum(len(times) for _, times in groups)
    summary = ""
    if len(groups) > 1:
        summary = f"🎭 {_count(len(groups), 'hall')} · 🎟️ {_showtimes(total)}"
    halls = [
        _stack(
            f"🎭 <b>{esc(_hall_heading(hall))}</b>",
            f"🕘 {_all_times(times)}" if times else "",
        )
        for hall, times in groups
    ]
    return _blocks(
        f"📅 <b>A new day just opened</b>\n{DIVIDER}",
        f"🎬 <b>{esc(movie)}</b>",
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 {relative_date(date)}",
        ),
        summary,
        *halls,
        "🎟️ Each show has its own button below. Tap the one you want.",
    )


def alert_new_showtimes(
    movie: str,
    branch: str,
    date: str,
    times: list[str],
    seats: int | None = None,
) -> str:
    times_text = _times_list(times)
    return _blocks(
        f"🕐 <b>New showtimes are up</b>\n{DIVIDER}",
        f"🎬 <b>{esc(movie)}</b>",
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 {relative_date(date)}",
            f"🕘 {times_text}" if times_text else "",
            f"🪑 {_seats(seats)} open" if seats else "",
        ),
        "Bookable now. Pick your show below.",
    )


def duration_label(minutes: int | None) -> str:
    if not minutes:
        return ""
    hours, mins = divmod(int(minutes), 60)
    if hours and mins:
        return f"{_hours_label(hours)} {mins} min"
    if hours:
        return _hours_label(hours)
    return f"{mins} min"


def _hours_label(hours: int) -> str:
    if hours == 1:
        return "1 hr"
    return f"{hours} hr"


def movie_facts(
    duration_minutes: int | None = None,
    rating: str | None = None,
    language: str | None = None,
) -> str:
    parts: list[str] = []
    duration = duration_label(duration_minutes)
    if duration:
        parts.append(f"⏱️ {duration}")
    if rating:
        parts.append(f"🔞 {esc(rating)}")
    if language:
        parts.append(f"🗣️ {esc(language)}")
    return " · ".join(parts)


def synopsis_line(text: str | None, limit: int = 220) -> str:
    """A short, readable plot line for a single-movie card."""

    value = (text or "").strip()
    if not value:
        return ""
    if len(value) > limit:
        cut = value[:limit].rsplit(" ", 1)[0].rstrip(" ,.;")
        value = f"{cut}…"
    return f"📝 <i>{esc(value)}</i>"


def alert_footer() -> str:
    return (
        "🔔 From a watch you set · "
        "Booking happens on the cinema's site."
    )


def alert_followup(previous_clock: str) -> str:
    """Say plainly that this is a newer alert about the same film."""

    return (
        "🔁 <b>Newer alert, same movie</b>\n"
        f"The last one was at {previous_clock}. This one is fresher."
    )


def alert_sent_at(clock: str) -> str:
    """One small timestamp that tells two similar cards apart."""

    return f"🕒 Sent at {clock}"
