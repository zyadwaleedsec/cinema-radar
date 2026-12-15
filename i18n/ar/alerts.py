"""Alert messages for bookings, new dates, showtimes and seat changes."""

from __future__ import annotations

from i18n.base import esc
from models import SOLD_OUT
from ui.theme import DIVIDER

from .common import (
    _LRI,
    _PDI,
    _RLM,
    _blocks,
    _count,
    _ltr,
    _ltr_time,
    _rtl,
    _seats_state,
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
        _rtl(f"🎟️ <b>الحجز فتح</b>\n{DIVIDER}"),
        _rtl(f"🎬 <b>{esc(movie)}</b>"),
        _stack(
            _rtl(f"🏢 {_ltr(branch)}"),
            _rtl(f"📅 {relative_date(date)}"),
            _rtl(f"🕐 {format_time(time)} · {_ltr(hall)}"),
            _rtl(f"🪑 {_seats_state(seats)}") if seats else "",
        ),
        _rtl("احجز دلوقتي — قبل ما الكراسي الحلوة تخلص."),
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
        title = "🪑 <b>كراسي رجعت</b>"
    elif came_back:
        # VOX exposes no seat count, and its listing can attach a booking link
        # to a full seat map.  Report the link honestly instead of promising
        # seats that may not exist.
        title = "🔁 <b>الحجز رجع متاح</b>"
    else:
        title = "🪑 <b>كراسي متاحة</b>"
    if came_back and seats:
        body = f"الحفلة كانت كاملة. و<b>{_seats_state(seats)}</b> رجعت.\nاحجز قبل ما تتقفل تاني."
    elif came_back:
        body = "الحفلة كانت كاملة، ورابط الحجز رجع.\nاتأكد إن فيه كراسي متاحة قبل ما تحجز."
    elif seats:
        body = f"<b>{_seats_state(seats)}</b> للحفلة دي.\nاختار كرسيك من تحت."
    else:
        body = "الكراسي متاحة للحفلة دي.\nاختار كرسيك من تحت."
    return _blocks(
        _rtl(f"{title}\n{DIVIDER}"),
        _rtl(f"🎬 <b>{esc(movie)}</b>"),
        _stack(
            _rtl(f"🏢 {_ltr(branch)}"),
            _rtl(f"📅 {relative_date(date)}"),
            _rtl(f"🕐 {format_time(time)} · {_ltr(hall)}"),
        ),
        _rtl(body),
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
        _rtl(f"🎟️ <b>الحجز فتح للفيلم</b>\n{DIVIDER}"),
        _rtl(f"🎬 <b>{esc(movie)}</b>"),
        _stack(
            _rtl(f"🏢 {_ltr(branch)}"),
            _rtl(f"📅 {relative_date(date)}"),
            _rtl(f"🕘 {times_text}") if times_text else "",
            _rtl(f"🪑 {_seats_state(seats)}") if seats else "",
        ),
        _rtl("اختار الحفلة اللي تناسبك من تحت."),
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
        title = "🪑 <b>كراسي رجعت</b>"
    elif came_back:
        title = "🔁 <b>الحجز رجع متاح</b>"
    else:
        title = "🪑 <b>كراسي متاحة</b>"
    if came_back and seats:
        body = "الحفلات كانت كاملة، والكراسي رجعت.\nاختار حفلتك من تحت."
    elif came_back:
        body = "الحفلات كانت كاملة، ورابط الحجز رجع.\nاتأكد إن فيه كراسي متاحة قبل ما تحجز."
    else:
        body = "الكراسي متاحة للفيلم ده.\nاختار حفلتك من تحت."
    return _blocks(
        _rtl(f"{title}\n{DIVIDER}"),
        _rtl(f"🎬 <b>{esc(movie)}</b>"),
        _stack(
            _rtl(f"🏢 {_ltr(branch)}"),
            _rtl(f"📅 {relative_date(date)}"),
            _rtl(f"🕘 {times_text}") if times_text else "",
            _rtl(f"🪑 {_seats_state(seats)}") if seats else "",
        ),
        _rtl(body),
    )


def _hall_heading(hall: str | None) -> str:
    label = (hall or "").strip()
    if not label or label == "*":
        return "العرض"
    return format_label(label)


def _after_midnight(value: str) -> bool:
    head = (value or "").strip().split(":", 1)[0]
    return head.isdigit() and int(head) < 6


def _all_times(times: list[str] | tuple[str, ...]) -> str:
    """Every showtime of one hall, with no cap and no "and N more" tail."""

    return f" {_RLM}·{_RLM} ".join(_ltr_time(value) for value in times)


def session_button_label(time: str, hall: str | None = None) -> str:
    """One compact, direction-safe label for a per-showtime booking button."""

    clock = format_clock(time)
    if _after_midnight(time):
        clock = f"{clock} 🌙"
    label = (hall or "").strip()
    text = f"{format_label(label)} · {clock}" if label and label != "*" else clock
    return f"{_LRI}{text}{_PDI}"


def alert_new_date(
    movie: str,
    branch: str,
    date: str,
    groups: list[tuple[str | None, list[str]]],
) -> str:
    total = sum(len(times) for _, times in groups)
    summary = ""
    if len(groups) > 1:
        summary = _rtl(
            f"🎭 {_count(len(groups), 'قاعة', 'قاعتين', 'قاعات', 'قاعة')}"
            f" · 🎟️ {_showtimes(total)}"
        )
    halls = [
        _stack(
            _rtl(f"🎭 <b>{_ltr(_hall_heading(hall))}</b>"),
            _rtl(f"🕘 {_all_times(times)}") if times else "",
        )
        for hall, times in groups
    ]
    return _blocks(
        _rtl(f"📅 <b>يوم جديد فتح للحجز</b>\n{DIVIDER}"),
        _rtl(f"🎬 <b>{esc(movie)}</b>"),
        _stack(
            _rtl(f"🏢 {_ltr(branch)}"),
            _rtl(f"📅 {relative_date(date)}"),
        ),
        summary,
        *halls,
        _rtl("🎟️ كل حفلة ليها زرارها تحت. دوس على الميعاد اللي يعجبك."),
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
        _rtl(f"🕐 <b>حفلات جديدة نزلت</b>\n{DIVIDER}"),
        _rtl(f"🎬 <b>{esc(movie)}</b>"),
        _stack(
            _rtl(f"🏢 {_ltr(branch)}"),
            _rtl(f"📅 {relative_date(date)}"),
            _rtl(f"🕘 {times_text}") if times_text else "",
            _rtl(f"🪑 {_seats_state(seats)}") if seats else "",
        ),
        _rtl("متاحة للحجز. اختار حفلتك من تحت."),
    )


def duration_label(minutes: int | None) -> str:
    if not minutes:
        return ""
    hours, mins = divmod(int(minutes), 60)
    if hours and mins:
        return f"{_hours_label(hours)} و{mins} دقيقة"
    if hours:
        return _hours_label(hours)
    return f"{mins} دقيقة"


def _hours_label(hours: int) -> str:
    if hours == 1:
        return "ساعة"
    if hours == 2:
        return "ساعتين"
    if 3 <= hours <= 10:
        return f"{hours} ساعات"
    return f"{hours} ساعة"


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
        cut = value[:limit].rsplit(" ", 1)[0].rstrip(" ,.;،")
        value = f"{cut}…"
    return f"📝 <i>{esc(value)}</i>"


def alert_footer() -> str:
    return _rtl("🔔 من مراقبة طلبتها · الحجز بيتم على موقع السينما.")


def alert_followup(previous_clock: str) -> str:
    """Say plainly that this is a newer alert about the same film."""

    return _rtl(
        "🔁 <b>إشعار أحدث، نفس الفيلم</b>\n"
        f"اللي قبله كان الساعة {previous_clock}. وده أحدث."
    )


def alert_sent_at(clock: str) -> str:
    """One small timestamp that tells two similar cards apart."""

    return _rtl(f"🕒 اتبعت الساعة {clock}")
