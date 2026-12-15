"""My-watches list, watch detail and management copy."""

from __future__ import annotations

from i18n.base import esc
from ui.theme import DIVIDER

from .common import (
    STATUS_LABELS_EN,
    _blocks,
    _count,
    _seats,
    _stack,
    cinema_name,
    format_time,
    relative_date,
)


# ------------------------------------------------------------------- my watches
def no_watches() -> str:
    return _blocks(
        f"🍿 <b>No watches yet</b>\n{DIVIDER}",
        "A fresh start.",
        "Add your first watch and I'll keep an eye on it.",
        "Booking opens or a seat comes back — you'll hear from me.",
        "Tap <b>🎯 Add a watch</b> below.",
    )


def watches_retention_note(days: int) -> str:
    return (
        f"<i>🧹 Watches clear themselves "
        f"{_count(days, 'day')} after the show starts.</i>"
    )


def watches_group(date: str) -> str:
    if date == "*":
        return "📅 <b>Every available date</b>"
    return f"📅 <b>{relative_date(date)}</b>"


def confirm_delete_all(count: int) -> str:
    return _blocks(
        f"🗑️ <b>Are you sure?</b>\n{DIVIDER}",
        f"I'll delete <b>{_count(count, 'active watch', 'active watches')}</b>.",
        "There's no undo.",
    )


def confirm_remove_watch(movie: str, when: str) -> str:
    return _blocks(
        f"❌ <b>Remove this watch?</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(when)}",
        "No more alerts for it.",
    )


def watches_page_title(count: int) -> str:
    return f"🎟️ <b>My watches</b> · {_count(count, 'active watch', 'active watches')}"


def watch_mode_label(mode: str | None) -> str:
    return {
        "seats": "Seats open up or come back",
        "showtimes": "A new showtime appears",
        "opening": "Booking opens",
        "new_date": "A new day opens",
    }.get(mode or "all", "All alerts")


def watch_mode_hint(mode: str | None) -> str:
    return {
        "seats": "the moment a seat frees up or comes back.",
        "showtimes": "the moment a new time is added.",
        "opening": "the moment a listed show becomes bookable.",
        "new_date": "the moment a whole new day opens.",
    }.get(mode or "all", "everything above.")


def seat_data_note(provider: str | None = None) -> str:
    """Explain what seat information this cinema actually publishes."""

    code = (provider or "").strip().lower()
    if code == "vox":
        return (
            "VOX doesn't publish a live seat count.\n"
            "Seat alerts fire when a sold-out show becomes bookable again."
        )
    if code == "all":
        return (
            "Most cinemas only confirm availability.\n"
            "A seat alert means a sold-out show became bookable again."
        )
    if code == "renaissance":
        return (
            "Renaissance tells us when a show is available again,\n"
            "but not how many seats are left."
        )
    return "This cinema shares no seat data, so alerts cover shows and booking only."


def seat_data_summary() -> str:
    return (
        "• <b>VOX</b>: booking openings and sold-out shows becoming bookable again.\n"
        "  There is no live seat count to filter by."
    )


def watch_row(
    branch: str,
    date: str,
    movie: str,
    time: str,
    hall: str,
    status: str,
    seats: int | None,
    mode: str | None = "all",
    snoozed_until: str | None = None,
    scope: str | None = "showtime",
    provider: str = "vox",
) -> str:
    state = STATUS_LABELS_EN.get(str(status or "").upper(), "Unknown")
    if seats not in (None, ""):
        state = f"{state} · {_seats(int(seats))}"
    scope = scope or "showtime"
    format_text = f" · {esc(hall)}" if hall and hall != "*" else ""
    if scope == "movie_all_dates" and (mode or "all") == "new_date":
        ticket = "🆕 New-day watch"
    elif scope == "movie_all_dates":
        ticket = f"📅 Every date · all shows{format_text}"
    elif scope == "movie":
        ticket = f"🎟️ All shows{format_text} · {esc(state)}"
    else:
        ticket = f"🕐 {format_time(time)}{format_text} · {esc(state)}"
    mode_text = watch_mode_label(mode)
    lines = [
        f"🎬 <b>{esc(movie)}</b>",
        f"🏢 {cinema_name(provider)} · {esc(branch)} · {relative_date(date)}",
        ticket,
        f"🔔 {mode_text}",
    ]
    if snoozed_until:
        lines.append("⏸️ Alerts are snoozed")
    return _stack(*lines)


def watch_detail(
    branch: str,
    date: str,
    movie: str,
    time: str,
    hall: str,
    mode: str | None,
    snoozed_until_text: str | None = None,
    scope: str | None = "showtime",
    provider: str = "vox",
) -> str:
    snooze = (
        f"⏸️ Snoozed until {esc(snoozed_until_text)}"
        if snoozed_until_text
        else "⏰ Not snoozed"
    )
    scope = scope or "showtime"
    format_text = f" · {esc(hall)}" if hall and hall != "*" else ""
    if scope == "movie_all_dates" and (mode or "all") == "new_date":
        ticket = "🆕 New-day watch"
    elif scope == "movie_all_dates":
        ticket = f"📅 Every available date · all shows{format_text}"
    elif scope == "movie":
        ticket = f"🎟️ All shows{format_text}"
    else:
        ticket = f"🕐 {format_time(time)}{format_text}"
    return _blocks(
        f"⚙️ <b>Watch settings</b>\n{DIVIDER}",
        _stack(
            f"🎬 <b>{esc(movie)}</b>",
            f"🏢 {cinema_name(provider)} · {esc(branch)} · {relative_date(date)}",
            ticket,
        ),
        _stack(
            f"🔔 Alerts: <b>{watch_mode_label(mode)}</b>",
            snooze,
        ),
        "Pick an option below.",
    )


def watch_modes(
    movie: str,
    branch: str,
    date: str,
    scope: str | None = "showtime",
    supports_seats: bool = True,
    seat_note: str = "",
) -> str:
    """Explain the alert types before the user picks one."""

    lines = [
        f"🔔 <b>Alert type</b>\n{DIVIDER}",
        _stack(f"<b>{esc(movie)}</b>", f"{esc(branch)} · {relative_date(date)}"),
    ]
    types = ["Pick what you want to hear about:"]
    if supports_seats:
        types.append(f"🪑 <b>Seats open up or come back</b> — {watch_mode_hint('seats')}")
    if seat_note:
        types.append(f"ℹ️ <i>{esc(seat_note)}</i>")
    types.extend(
        [
            f"🕐 <b>A new showtime appears</b> — {watch_mode_hint('showtimes')}",
            f"🎫 <b>Booking opens</b> — {watch_mode_hint('opening')}",
        ]
    )
    if (scope or "showtime") == "movie_all_dates":
        types.append(f"📅 <b>A new day opens</b> — {watch_mode_hint('new_date')}")
    types.append(f"🔔 <b>All alerts</b> — {watch_mode_hint('all')}")
    lines.append(_stack(*types))
    return _blocks(*lines)


def watch_reminder(
    movie: str,
    branch: str,
    date: str,
    time: str,
    hall: str,
    status: str,
    seats: int | None,
    scope: str | None = "showtime",
    mode: str | None = None,
) -> str:
    state = STATUS_LABELS_EN.get(str(status or "").upper(), "Unknown")
    if seats not in (None, ""):
        state = f"{state} · {_seats(int(seats))}"
    scope = scope or "showtime"
    format_text = f" — {esc(hall)}" if hall and hall != "*" else ""
    if scope == "movie_all_dates" and (mode or "all") == "new_date":
        ticket = "🆕 New-day watch"
    elif scope == "movie_all_dates":
        ticket = f"🎟️ Every available date — all shows{format_text}"
    elif scope == "movie":
        ticket = f"🎟️ All shows{format_text}"
    else:
        ticket = f"🕐 {format_time(time)}{format_text}"
    lines = [
        f"⏰ <b>A reminder about your watch</b>\n{DIVIDER}",
        f"🎬 <b>{esc(movie)}</b>",
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 {relative_date(date)}",
            ticket,
        ),
    ]
    if scope != "movie_all_dates":
        lines.append(f"📊 Status now: {esc(state)}")
    lines.append("That's the latest I have. Open the page to check.")
    return _blocks(*lines)


def watch_snoozed(until_text: str) -> str:
    return f"⏰ Quiet until <b>{esc(until_text)}</b>. Then I'll remind you."


def watch_unsnoozed() -> str:
    return "✅ Alerts are back on."


def watch_removed_from_alert() -> str:
    return "✅ Watch removed. No more alerts for it."


def watch_mode_set(mode: str | None) -> str:
    return f"✅ Alerts now: <b>{watch_mode_label(mode)}</b>"


def watch_removed() -> str:
    return "✅ Watch removed."


def all_watches_removed() -> str:
    return "✅ All watches deleted."


def watch_expired_summary(items: list[str], more: int = 0) -> str:
    total = len(items) + more
    lines = [f"🧹 <b>Cleared {_count(total, 'finished watch', 'finished watches')}</b>\n{DIVIDER}"]
    lines.extend(f"• {item}" for item in items)
    if more:
        lines.append(f"• and {_count(more, 'more watch', 'more watches')}")
    lines += [
        "Their shows already started, so alerts stop here.",
        "Watch a new show: tap <b>➕ Add a watch</b>.",
    ]
    return _blocks(*lines)


def watch_expired_row(movie: str, branch: str, date: str, showtime: str) -> str:
    when = relative_date(date)
    if showtime and showtime != "*":
        when = f"{when} — {format_time(showtime)}"
    return f"<b>{esc(movie)}</b> — {esc(branch)} — {when}"
