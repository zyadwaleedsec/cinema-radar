"""Shared identity, pluralization, cinema/date formatting and direction helpers."""

from __future__ import annotations

from datetime import date as date_cls

from config import settings as _app_settings
from i18n.base import (
    esc,
    get_provider,
)
from imax import UNKNOWN
from models import (
    AVAILABLE,
    NOT_AVAILABLE,
    SOLD_OUT,
)
from models import format_key as _format_key
from ui.theme import DIVIDER

CODE = "en"


NAME = "English"


RTL = False


def cinema_name(provider: str | None = None) -> str:
    code = (provider or get_provider() or _app_settings.provider).lower()
    if code == "renaissance":
        return "Renaissance"
    if code == "premiere":
        return "Premiere"
    if code == "scene":
        return "Scene Cinemas"
    if code == "all":
        return "All VOX branches"
    return "VOX"


_VOX_BRANCH_NAMES = {
    "city-centre-almaza": "City Centre Almaza",
    "mall-of-egypt": "Mall of Egypt",
    "city-centre-alexandria": "City Centre Alexandria",
}


def branch_name(provider: str | None, branch_id: str | None, fallback: str = "") -> str:
    if (provider or "").lower() in {"", "vox"}:
        localized = _VOX_BRANCH_NAMES.get(branch_id or "")
        if localized:
            return localized
    return fallback


def branch_scope_label(scope: str | None = None) -> str:
    return "the two Cairo branches" if scope == "cairo" else "all VOX branches"


_VOX_BRANCH_SHORT_NAMES = {
    "city-centre-almaza": "Almaza",
    "mall-of-egypt": "Mall of Egypt",
    "city-centre-alexandria": "Alexandria",
}


def branch_short_name(provider: str | None, branch_id: str | None, fallback: str = "") -> str:
    """Compact branch label for movie lists and availability lines."""

    if (provider or "").lower() in {"", "vox"}:
        localized = _VOX_BRANCH_SHORT_NAMES.get(branch_id or "")
        if localized:
            return localized
    return branch_name(provider, branch_id, fallback)


def cairo_movie_list(unreachable: list[str] | None = None) -> str:
    lines = [
        f"🎬 <b>Movies in the Cairo branches</b>\n{DIVIDER}",
        _stack(
            "Every movie currently listed at <b>Almaza</b> and <b>Mall of Egypt</b> 🍿",
            "Pick the one you want to watch — we'll handle the rest.",
        ),
    ]
    missing = [name for name in (unreachable or []) if name]
    if missing:
        lines.append(
            "🟠 No data from "
            + " and ".join(esc(name) for name in missing)
            + " right now — this list is from the other branch only."
        )
    return _blocks(*lines)


def cairo_movie_tag(names: list[str], complete: bool = True) -> str:
    """Branch suffix shown on a movie button.

    Only the one-branch case gets a label; films in both Cairo branches stay
    plain so the list reads as a simple movie picker.
    """

    names = [name for name in names if name]
    if complete and len(names) == 1:
        return f"{names[0]} only ⚠️"
    return ""


def cairo_availability(
    names: list[str], complete: bool = True, unreachable: list[str] | None = None
) -> str:
    """The availability line reused by the date, confirm and created screens."""

    names = [name for name in names if name]
    if complete and len(names) == 1:
        return f"🟡 This movie is only at <b>{esc(names[0])}</b> right now."
    text = "🟢 Available at: <b>" + " + ".join(esc(name) for name in names) + "</b>"
    missing = [name for name in (unreachable or []) if name]
    if missing:
        text += (
            "\n🟠 No data from "
            + " and ".join(esc(name) for name in missing)
            + " right now, so we can't confirm it there."
        )
    return text


def cairo_single_branch_notice(branch: str) -> str:
    return f"🟡 This movie is only at <b>{esc(branch)}</b> right now."


def choose_date_cairo_movie(movie: str, note: str = "") -> str:
    return _blocks(
        f"🎬 <b>{esc(movie)}</b> · 📅 Pick a day\n{DIVIDER}",
        note,
        _stack(
            "Pick the day you want to watch 🗓️",
            "If the day you want isn't on sale yet, tap <b>🆕 Watch a new day open</b>.",
        ),
    )


def confirm_new_day_cairo(movie: str, note: str = "") -> str:
    return _blocks(
        f"🆕 <b>Review your new-day watch</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n📍 the two Cairo branches: Almaza + Mall of Egypt",
        note,
        _stack(
            "I'll watch for a new bookable day for this movie in both branches together 👀",
            "If the movie is only in one branch now, you'll hear from us as soon as it lands in the other.",
        ),
        "All good? Confirm when you're ready.",
    )


def watch_created_new_day_cairo(movie: str, note: str = "") -> str:
    return _blocks(
        f"🟢 <b>New-day watch active</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n📍 the two Cairo branches: Almaza + Mall of Egypt",
        note,
        _stack(
            "As soon as a new day opens for booking at either branch, you'll get a message 🎟️",
            "This watch doesn't expire automatically — it stays active until you stop it.",
        ),
    )


def cairo_movies_unavailable(unreachable: list[str] | None = None) -> str:
    missing = [name for name in (unreachable or []) if name]
    detail = (
        "No data from " + " and ".join(esc(name) for name in missing) + " right now."
        if missing
        else "Both branches are not responding right now."
    )
    return _blocks(
        f"⏳ <b>Couldn't load the Cairo movie list</b>\n{DIVIDER}",
        _stack(
            detail,
            "The cinema seems to be on a coffee break ☕ — try again in a moment.",
        ),
    )


def cairo_movie_not_found(movie: str) -> str:
    return _blocks(
        f"🍿 <b>Movie not found</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b> isn't listed at the two Cairo branches right now.",
        "Try again in a moment or pick one from the list.",
    )


STATUS_LABELS_EN = {
    AVAILABLE: "Available",
    SOLD_OUT: "Sold out",
    NOT_AVAILABLE: "Not on sale yet",
    UNKNOWN: "Unknown",
}


FORMAT_LABELS_EN = {
    "IMAX": "IMAX",
    "SCREENX": "ScreenX",
    "PREMIUM": "Premium",
    "STANDARD": "Standard",
    "DOLBY": "Dolby",
    "4DX": "4DX",
    "GOLD": "Gold",
    "KIDS": "Kids",
    "ONYX": "Onyx",
    "MAX": "MAX",
    "VIP": "VIP",
    "DBOX": "DBOX",
    "BALCONE": "Balcone",
    "SPECIAL": "Special",
    "THEATRE": "Theatre",
    "LUXE": "LUXE",
    "CINECOMFORT": "CineComfort",
    "PLUS": "Plus",
    "MX4D": "MX4D",
    "3D": "3D",
    "2D": "2D",
}


_WEEKDAYS_EN = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


def _plural(value: int, singular: str, plural: str | None = None) -> str:
    return singular if value == 1 else (plural or f"{singular}s")


def _count(value: int, singular: str, plural: str | None = None) -> str:
    return f"{value} {_plural(value, singular, plural)}"


def _seats(value: int) -> str:
    return _count(value, "seat")


def _showtimes(value: int) -> str:
    return _count(value, "showtime")


def _times_list(times: list[str] | tuple[str, ...], limit: int = 4) -> str:
    """Show a few showtimes and say exactly how many are left.

    The rest sit behind the "see all showtimes" button, so a big alert stays
    scannable instead of turning into a wall of times.
    """

    values = list(times)
    shown = values[:limit]
    formatted = " · ".join(format_time(value) for value in shown)
    hidden = max(0, len(values) - len(shown))
    if hidden:
        formatted += f"\n{_count(hidden, 'more showtime', 'more showtimes')}"
    return formatted


def _session_state(status: str, seats: int | None) -> str:
    """One-line availability label for the post-creation summary."""

    state = str(status or "").upper()
    if state == AVAILABLE and seats is not None:
        return f"{_count(int(seats), 'seat')} available"
    if state == AVAILABLE:
        return "Available"
    return STATUS_LABELS_EN.get(state, "Unknown")


def seat_option_removed() -> str:
    return (
        "The seat-count option was removed: VOX doesn't publish live seat counts. "
        "I still alert you when a sold-out show becomes bookable again."
    )


def format_time(value: str) -> str:
    """``10:45`` / ``10:45am`` / ``22:00`` -> ``10:45 AM`` / ``10:45 AM`` / ``10:00 PM``.

    Sessions in the small hours (``00:00``–``05:59``) get an "after midnight"
    suffix so a late-night show is never mistaken for the next calendar day.
    """

    raw = (value or "").strip().lower().replace(".", "")
    suffix = ""
    if raw.endswith("pm"):
        suffix = "pm"
        raw = raw[:-2].strip()
    elif raw.endswith("am"):
        suffix = "am"
        raw = raw[:-2].strip()
    parts = raw.split(":")
    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
        hour = int(parts[0])
        minute = int(parts[1][:2])
        if suffix:
            # Input carried am/pm; normalize it to 24 hours first.
            if suffix == "pm" and hour < 12:
                hour += 12
            if suffix == "am" and hour == 12:
                hour = 0
        display_suffix = "PM" if hour >= 12 else "AM"
        hour12 = hour % 12 or 12
        mark = " (after midnight)" if hour < 6 else ""
        return f"{hour12}:{minute:02d} {display_suffix}{mark}"
    return esc(value)


def format_clock(value: str) -> str:
    """A 24-hour ``HH:MM`` as ``9:15 PM``, without the after-midnight note.

    Used for "this alert was sent at" so two similar cards never look like the
    same message delivered twice.
    """

    raw = (value or "").strip()
    parts = raw.split(":")
    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
        hour = int(parts[0]) % 24
        minute = int(parts[1][:2])
        suffix = "PM" if hour >= 12 else "AM"
        return f"{hour % 12 or 12}:{minute:02d} {suffix}"
    return esc(value)


def format_date(value: str) -> str:
    if value == "*":
        return "All days"
    try:
        d = date_cls.fromisoformat(value)
    except (TypeError, ValueError):
        return esc(value)
    return f"{d.strftime('%b')} {d.day}"


def relative_date(value: str, today: date_cls | None = None) -> str:
    if value == "*":
        return "Every available day"
    today = today or date_cls.today()
    try:
        d = date_cls.fromisoformat(value)
    except (TypeError, ValueError):
        return format_date(value)
    delta = (d - today).days
    if delta == 0:
        return "Today"
    if delta == 1:
        return "Tomorrow"
    if delta == -1:
        return "Yesterday"
    return f"{_WEEKDAYS_EN[d.weekday()]} {d.day}/{d.month:02d}"


def format_label(value: object) -> str:
    key = _format_key(value)
    if key == "*":
        return "All formats"
    return FORMAT_LABELS_EN.get(key, str(value or key))


# ------------------------------------------------------------------- helpers
def _blocks(*blocks: str) -> str:
    """Join sections with one blank line, the same rhythm on every screen."""

    return "\n\n".join(block for block in blocks if block)


def _stack(*lines: str) -> str:
    """Stack related lines tight, one fact per line, with no gaps between them."""

    return "\n".join(line for line in lines if line)
