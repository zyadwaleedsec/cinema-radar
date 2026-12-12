"""American English copy for every user-facing surface.

This catalog mirrors :mod:`i18n.ar` name for name and signature for signature;
``tests/test_i18n.py`` fails the build if the two drift apart.  Keep sentences
short and plain: the audience is a general cinema-goer, not a developer.

Dynamic values are HTML-escaped because messages are sent with parse_mode=HTML.
"""

from __future__ import annotations

from datetime import date as date_cls

from config import settings as _app_settings
from i18n.base import esc, get_provider
from imax import CERTIFIED_DIGITAL, FULL_70MM, PARTIAL_70MM, PARTIAL_DIGITAL, UNKNOWN
from models import AVAILABLE, NOT_AVAILABLE, SOLD_OUT
from models import format_key as _format_key
from ui.theme import DIVIDER, progress
from version import __version__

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


def _needed_seats(value: int) -> str:
    value = max(1, int(value))
    return _seats(value)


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


def _session_state(status: str, seats: int | None, required_seats: int = 1) -> str:
    """One-line availability label for the post-creation summary."""

    state = str(status or "").upper()
    if state == AVAILABLE and seats is not None:
        label = f"{_count(int(seats), 'seat')} available"
        if int(seats) < max(1, int(required_seats)):
            label += f" (fewer than {_needed_seats(required_seats)})"
        return label
    if state == AVAILABLE:
        return "Available"
    return STATUS_LABELS_EN.get(state, "Unknown")


def choose_seats(context: str = "") -> str:
    path = context or "Seat count"
    return _blocks(
        f"🪑 <b>How many seats do you need?</b>\n{DIVIDER}",
        f"<i>{esc(path)}</i>",
        "I'll alert you once that many seats are free or more 🎯",
        "Pick one below, or type a custom number.",
    )


def seats_custom_prompt() -> str:
    return _blocks(
        f"🪑 <b>Type the seat count</b>\n{DIVIDER}",
        "Send a number from <b>1</b> to <b>10</b> — we'll take it from there.",
    )


def seats_custom_invalid() -> str:
    return "Send a whole number from 1 to 10, for example: 3"


def required_seats_line(seats: int) -> str:
    return f"🪑 Needs {_needed_seats(seats)}"


def seats_updated(seats: int) -> str:
    return f"✅ Done — I'll alert you when {_needed_seats(seats)} or more are free."


def seats_button(seats: int) -> str:
    return f"🪑 Seats: {_needed_seats(seats)}"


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


# --------------------------------------------------------------------- buttons
BTN_ADD_WATCH = "🎯 Add a watch"
BTN_SEARCH = "🧭 Find a movie"
BTN_SEARCH_MOVIE = "🧭 Search by name"
BTN_SEARCH_AGAIN = "🔁 Search again"
BTN_ALL_MOVIES = "🎬 All movies"
BTN_MY_WATCHES = "🎫 My watches"
BTN_SETTINGS = "🛠️ Settings"
BTN_SUPPORT = "💜 Support the project"
BTN_FEEDBACK = "💬 Send feedback"
BTN_BACK = "⬅️ Back"
BTN_HOME = "🏠 Home"
BTN_CANCEL = "✖️ Cancel"
BTN_NEXT = "➡️ Next"
BTN_PREV = "⬅️ Previous"
BTN_RETRY = "🔁 Try again"
BTN_ONBOARD_NEXT = "⏭️ Next"
BTN_ONBOARD_SKIP = "⏭️ Skip"
BTN_ONBOARD_START = "🎬 Start — pick the branch"
BTN_CONFIRM = "✅ Confirm watch"
BTN_DELETE_ALL = "🧹 Delete all"
BTN_CONFIRM_DELETE_ALL = "🧹 Yes, delete all"
BTN_OPEN_BOOKING = "🎫 Open booking"
BTN_MOVIE_PAGE = "🎞️ Movie page"
BTN_CINEMA_PAGE = "🏛️ Cinema page"
BTN_WATCH_MOVIE = "🎬 Watch a movie from these updates"
BTN_STOP_ALERTS = "🤫 Stop all movie alerts"
BTN_TURN_ON_ALERTS = "📣 Turn alerts back on"
BTN_ENABLE_DISCOVERY = "🔔 Turn on new-movie alerts"
BTN_DISCOVERY_LATER = "Not now"
BTN_REMOVE_WATCH = "🗑️ Remove watch"
BTN_CONFIRM_REMOVE_WATCH = "🗑️ Yes, remove it"
BTN_SNOOZE = "😴 Remind me in an hour"
BTN_UNSNOOZE = "⏰ Turn the alert back on"
BTN_MODE_ALL = "🔔 All alerts"
BTN_MODE_SEATS = "🪑 When seats come back"
BTN_MODE_SHOWTIMES = "🕐 When a new showtime appears"
BTN_MODE_OPENING = "🎫 When booking opens"
BTN_MODE_NEW_DATE = "📅 When a new day opens"
BTN_ALERT_TYPE = "🔔 Alert type"
BTN_HELP = "💡 Help"
BTN_WATCH_SETTINGS = "🛠️ Watch settings"
BTN_WATCH_ALL_SHOWTIMES = "🔔 All showtimes that day"
BTN_WATCH_ALL_DATES = "📅 Every available date"
BTN_WATCH_NEW_DAY = "🆕 Watch a new day open"
BTN_I_PAID = "✅ I paid"
BTN_YES_DELETE = "🗑️ Yes, delete my data"
BTN_NO = "↩️ No, take me back"
BTN_DONE = "✅ Done"
BTN_ALL_SHOWTIMES = "All showtimes"
BTN_ALL_SHOWTIMES_LINK = "🎟️ See all showtimes"
BTN_ALL_FORMATS = "🎭 All formats"
BTN_MOVIE_INFO = "🎬 Movie info"
BTN_TRAILER = "📽️ Watch trailer"
BTN_BACK_TO_SHOWTIMES = "⬅️ Back to showtimes"
BTN_VODAFONE_CASH = "📱 Vodafone Cash"
BTN_INSTAPAY = "🏦 InstaPay"
BTN_DISCOVERY_ALERTS = "🍿 Movie and showtime alerts"
BTN_DELIVERY = "⏱️ Delivery"
BTN_DELIVERY_INSTANT = "⚡ Instant"
BTN_DELIVERY_HOURLY = "🕐 Hourly digest"
BTN_BRANCHES_FILTER = "📍 Favourite VOX branches"
BTN_ADVANCED = "⚙️ Advanced options"
BTN_DELETE_MY_DATA = "🧹 Erase my data"
BTN_COPY_PHONE = "☎️ Copy number"
BTN_MANAGE_WATCH = "🛠️ Manage watch"
BTN_SEATS_CUSTOM = "🖊️ Custom number"
BTN_LANGUAGE = "🗣️ Language"
BTN_ARABIC = "🇪🇬 العربية"
BTN_ENGLISH = "🇺🇸 English"
BTN_ALL_CINEMAS = "🌍 All VOX branches"
BTN_CAIRO_BRANCHES = "🏙️ Cairo branches only"
BTN_FOLLOW_ALL = "🎬 Follow this movie in every VOX branch"
BTN_FOLLOW_CAIRO = "🎬 Follow this movie in the two Cairo branches"
BTN_CONSENT_ACCEPT = "✅ I agree, start"
BTN_CONSENT_DECLINE = "❌ I don't agree"
BTN_CONSENT_REVIEW = "🔐 Review consent again"


# ------------------------------------------------------------ keyboard labels
def all_dates_label() -> str:
    return "📅 Every available date"


def _branches(value: int) -> str:
    return _count(value, "branch", "branches")


def _cinemas(value: int) -> str:
    return _count(value, "cinema", "cinemas")


def follow_branch_label(branches: int) -> str:
    return _branches(int(branches))


def donation_amount_label(amount: int) -> str:
    return f"{amount} EGP"


def donation_custom_label() -> str:
    return "✍️ Another amount"


def donation_approve_label() -> str:
    return "✅ Approve"


def donation_reject_label() -> str:
    return "❌ Reject"


def feedback_category_button(kind: str) -> str:
    return {
        "idea": "💡 Idea",
        "bug": "🐞 Bug",
        "movie": "🎬 Missing movie",
        "other": "💬 Something else",
    }.get(kind, kind)


# Public commands are registered in the default scope.  Admin commands are
# registered only in the admin's private chat scope, so they never appear in
# the public menu.
PUBLIC_COMMANDS: tuple[tuple[str, str], ...] = (
    ("start", "Home"),
    ("add", "Add a watch"),
    ("search", "Find a movie"),
    ("watches", "My watches"),
    ("settings", "Settings"),
    ("help", "Help"),
    ("privacy", "Privacy and data"),
    ("delete_me", "Delete my data"),
    ("cancel", "Cancel the current step"),
)

ADMIN_COMMANDS: tuple[tuple[str, str], ...] = (
    ("admin", "Admin panel"),
    ("status", "Cinema connection status"),
    ("grant", "Grant a user supporter access"),
    ("revoke", "Revoke supporter access"),
    ("imax", "Set a movie's IMAX status"),
)


# ----------------------------------------------------------------------- start
def dashboard(
    name: str = "",
    active_watches: int = 0,
    next_watch: str | None = None,
    limit: int | None = None,
) -> str:
    who = f", {esc(name)}" if name else ""
    if active_watches:
        status = (
            f"You have <b>{active_watches}</b> running like clockwork ⏰"
        )
    else:
        status = "No watches yet — shall we start with one? 🍿"
    if limit and active_watches >= limit:
        status += f"\n<i>You've hit the current limit: {_count(limit, 'watch', 'watches')}.</i>"
    return _blocks(
        f"🎬 <b>Cinema Radar</b>\n{DIVIDER}",
        "<i>We watch VOX for you — and wake up early so you don't have to ⏰</i>",
        _stack(f"Welcome{who} 👋", status),
        next_watch or "",
        "Pick an option below and let's catch the show 🍿",
    )


def version_line() -> str:
    return f"<i>🎬 Cinema Radar · v{esc(__version__)}</i>"


def language_screen() -> str:
    return (
        f"🌐 <b>Choose your language</b> · <b>اختار لغتك</b>\n{DIVIDER}\n\n"
        "You can change it anytime from Settings.\n"
        "تقدر تغيّرها في أي وقت من الإعدادات."
    )


def language_saved(name: str = "") -> str:
    return f"✅ Your language is now <b>{esc(name or NAME)}</b>."


def dashboard_next(
    movie: str,
    branch: str,
    date: str,
    showtime: str,
    scope: str | None,
    mode: str | None = None,
) -> str:
    """The dashboard's one-line summary of the user's closest watch.

    Each scope gets its own sentence so the line says what is actually being
    watched, instead of a vague "next show" that repeats the date when the
    watch already covers every day.  A new-date watch is worded around the one
    thing it alerts on: a fresh day opening for booking.
    """

    when = relative_date(date)
    kind = scope or "showtime"
    if kind == "movie_all_dates" and (mode or "all") == "new_date":
        title = "🔔 We'll message you as soon as a new day opens for booking"
        where = esc(branch)
    elif kind == "movie_all_dates":
        title = "🔔 You're following this movie on all available days"
        where = esc(branch)
    elif kind == "movie":
        title = "🔔 You're following every show of this movie that day"
        where = f"{esc(branch)} · {when}"
    elif showtime and showtime != "*":
        title = "🔔 This is your nearest show"
        where = f"{esc(branch)} · {when} · {format_time(showtime)}"
    else:
        title = "🔔 This is your nearest show"
        where = f"{esc(branch)} · {when}"
    return f"{title}\n🎬 <b>{esc(movie)}</b>\n📍 {where}"


def step_header(step: int, total: int, path: str) -> str:
    return f"<i>{progress(step, total)} · {esc(path)}</i>\n{DIVIDER}"


def page_label(page: int, pages: int) -> str:
    if pages <= 1:
        return ""
    return f"Page {page + 1} / {pages}"


# ------------------------------------------------------------------ onboarding
def onboard_intro(name: str = "") -> str:
    who = f", {esc(name)}" if name else ""
    return _blocks(
        f"🍿 <b>Welcome{who}</b>\n{DIVIDER}",
        _stack(
            "I'm Cinema Radar — your eyes on <b>VOX</b> 👀",
            "I watch the listings and ping you before the good seats disappear.",
        ),
        _stack(
            "<b>Three steps and you're in:</b>",
            "1️⃣ Pick a VOX branch.",
            "2️⃣ Pick the movie and showtime you fancy.",
            "3️⃣ Set the alert type from the watch screen.",
        ),
        "🎟️ I never book or take payment — I only report changes; booking happens on the VOX site.",
        "😎 In a hurry? Skip this and explore the bot on your own.",
    )


def onboard_alerts() -> str:
    return _blocks(
        f"🔔 <b>What you'll get</b>\n{DIVIDER}",
        _stack(
            "🎟️ <b>Booking opened</b> — the moment a showtime goes on sale.",
            "🪑 <b>Seats came back</b> — when a sold-out show suddenly frees up.",
            "📅 <b>New date</b> — when a movie opens another day.",
            "🍿 <b>A new movie or showtime</b> — <b>Movie and showtime alerts</b> are on by default; you can turn them off in Settings.",
            "⚙️ Each watch's alert type is set from its own screen.",
        ),
    )


def onboard_safety() -> str:
    return _blocks(
        f"🙏 <b>Before we start</b>\n{DIVIDER}",
        _stack(
            "✅ The bot is free and only sends the booking link.",
            "🙅 It never books or pays for you.",
            "🔒 It never asks for your name, phone or payment details.",
            "⚠️ It is unofficial and not affiliated with any cinema.",
        ),
        "📄 Full details: /privacy\n🗑️ Erase your data: /delete_me",
    )


def onboard_progress(step: int) -> str:
    return f"<i>{progress(step + 1, 3)}</i>"


def help_text() -> str:
    return _blocks(
        f"🎬 <b>How to use Cinema Radar</b>\n{DIVIDER}",
        _stack(
            "<b>1 · Add a watch</b>",
            "Pick a VOX branch, date, movie and showtime.\n"
            "Or watch every showtime that day, or every available date.",
        ),
        _stack(
            "<b>2 · Wait for the alert</b>",
            "When booking opens or a seat comes back,\n"
            "you get a message with the booking link.",
        ),
        _stack(
            "<b>3 · Stay in control</b>",
            "From <b>🎟️ My watches</b> you can change the alert type,\n"
            "snooze for an hour, or remove the watch.",
        ),
        _stack(
            "<b>Seat data</b>",
            seat_data_summary(),
            "If a cinema does not publish seat counts, we do not promise what we cannot see.",
        ),
        _stack(
            "<b>Can't find a movie?</b>",
            "Tap <b>🔎 Search by name</b> and type part of the title\n"
            "in Arabic or English.",
            "Or turn on <b>Movie and showtime alerts</b> in Settings\n"
            "to hear about any new movie, date or showtime.",
        ),
        _stack(
            "<b>Commands</b>",
            "/start — Main menu",
            "/add — Add a watch",
            "/search — Search for a movie",
            "/watches — My watches",
            "/settings — Settings",
            "/help — Help",
            "/privacy — Privacy",
            "/delete_me — Delete my data",
            "/cancel — Cancel the current step",
        ),
        "⚠️ <i>The bot is unofficial and not affiliated with VOX.\n"
        "Data may be delayed or wrong,\n"
        "and booking happens on the VOX site.</i>",
        version_line(),
    )


def privacy_text() -> str:
    text = (
        f"🔐 <b>Privacy in short</b>\n{DIVIDER}\n\n"
        "The bot knows you by your Telegram ID only,\n"
        "and never asks for your name or email.\n\n"
        "<b>What is stored</b>\n"
        "• Your language and settings.\n"
        "• Your watches: branch, date, movie, showtime.\n"
        "• If you supported the project:\n"
        "  the method, amount, and any note or proof you sent.\n"
        "• If you send feedback: the text and your username, if present.\n\n"
        "<b>What we never ask for</b>\n"
        "• Card or banking details.\n"
        "• Your phone number or email.\n\n"
        "If you type any of those yourself in a donation note or feedback,\n"
        "it is stored exactly as you wrote it.\n\n"
        "<b>Who sees it?</b>\n"
        "The admin only, to reply to feedback and review donation proof.\n"
        "Your data is never sold or shared with any third party.\n\n"
        "<b>Deleting your data</b>\n"
        "/delete_me removes everything stored in the bot's database.\n"
        "Messages and photos already sent in Telegram\n"
        "remain in the chats.\n\n"
        "<b>Images</b>\n"
        f"{tmdb_attribution()}\n\n"
        "<b>Contact</b>\n"
        "zyad.waleed.sec@gmail.com\n\n"
        f"{version_line()}"
    )
    return text


def tmdb_attribution() -> str:
    return (
        "Movie posters are provided by TMDB. "
        "This product uses the TMDB API but is not endorsed or certified by TMDB."
    )


def consent_text() -> str:
    text = (
        f"🔐 <b>Consent to store your data</b>\n{DIVIDER}\n\n"
        "Before we start, we need your explicit consent.\n"
        "If you decline, nothing about you is stored.\n\n"
        "<b>What is stored</b>\n"
        "• Your Telegram ID — no name or email.\n"
        "• Your language and alert settings.\n"
        "• The watches you add:\n"
        "  cinema, branch, date, movie and showtime.\n"
        "• If you send feedback: the text and username, if present.\n"
        "• If you support the project: the transfer method and amount,\n"
        "  plus any note or proof image you send.\n\n"
        "<b>Why</b>\n"
        "To send booking and seat alerts,\n"
        "reply to feedback and verify support.\n\n"
        "<b>What we never ask for</b>\n"
        "Card or banking details, or your phone number or email.\n\n"
        "<b>Retention and control</b>\n"
        "Data is kept while your account is active.\n"
        "You can erase everything anytime with /delete_me,\n"
        "and read the full details with /privacy.\n\n"
        f"<b>Contact:</b> zyad.waleed.sec@gmail.com\n\n"
        f"{tmdb_attribution()}"
    )
    return text


def consent_declined() -> str:
    return _blocks(
        "Understood — nothing was stored ✅",
        "Without consent we cannot send you alerts.\nIf you change your mind, use the button below.",
    )


# ------------------------------------------------------------------ add watch
def choose_cinema() -> str:
    return _blocks(
        f"🎬 <b>Choose a cinema</b>\n{DIVIDER}",
        "Where shall we start? 👀",
        _stack(
            "🏢 <b>A VOX branch</b> — pick the one that suits you.",
            "🏙️ <b>The Cairo branches</b> — Almaza + Mall of Egypt.",
            "🌍 <b>All VOX branches</b> — eyes on everything.",
        ),
        "Pick an option below.",
    )


def BTN_MORNING(count: int) -> str:
    return f"🌅 Morning shows ({count})"


def BTN_EVENING(count: int) -> str:
    return f"🌙 Evening shows ({count})"


def window_cutoff_text(hour: int) -> str:
    """Render the morning/evening split hour in 12-hour form."""

    period = "PM" if hour % 24 >= 12 else "AM"
    value = hour % 12 or 12
    return f"{value} {period}"


def window_label(window: str, morning_end_hour: int = 17) -> str:
    cutoff = window_cutoff_text(morning_end_hour)
    return (
        f"Morning shows (before {cutoff})"
        if window == "morning"
        else f"Evening shows (from {cutoff})"
    )


def choose_window(movie: str, date: str, morning_end_hour: int = 17) -> str:
    cutoff = window_cutoff_text(morning_end_hour)
    return _blocks(
        f"🎬 <b>{esc(movie)}</b> · 📅 {relative_date(date)}\n{DIVIDER}",
        _stack(
            "Morning or evening?",
            f"🌅 <b>Morning</b> — before {cutoff}",
            f"🌙 <b>Evening</b> — from {cutoff}",
        ),
    )


def confirm_window(
    movie: str,
    date: str,
    window: str,
    branch_count: int,
    morning_end_hour: int = 17,
    required_seats: int = 1,
    scope: str | None = None,
) -> str:
    return _blocks(
        f"🎬 <b>{esc(movie)}</b> · 📅 {relative_date(date)}\n{DIVIDER}",
        f"{window_label(window, morning_end_hour)}\n"
        f"{_count(branch_count, 'branch', 'branches')}\n"
        f"{required_seats_line(required_seats)}",
        f"I'll watch every show in this period across {branch_scope_label(scope)},\n"
        "and message you when a new show opens or a seat comes back.",
        "All good? Confirm when you're ready.",
    )


def watch_created_window(
    movie: str,
    date: str,
    window: str,
    branch_count: int,
    morning_end_hour: int = 17,
    scope: str | None = None,
) -> str:
    return _blocks(
        f"✅ <b>Watch active</b>\n{DIVIDER}",
        f"{esc(movie)}\n"
        f"{relative_date(date)} · 🕐 {window_label(window, morning_end_hour)}\n"
        f"{branch_scope_label(scope)} ({_count(branch_count, 'branch', 'branches')})",
        "I'll message you when a new show opens in this period.",
    )


def confirm_follow_all(
    movie: str,
    branches: int,
    cinemas: int,
    required_seats: int = 1,
    supports_seats: bool = True,
    supports_seat_counts: bool = True,
    seat_note: str = "",
    scope: str | None = None,
) -> str:
    lines = [
        f"🎬 <b>Follow this movie in {branch_scope_label(scope)}</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n🌍 {_branches(branches)}",
        "🔔 I'll message you on any change to any show:\n"
        "• a new showtime appears\n"
        "• a new day opens for booking\n"
        "• booking opens\n"
        "• seats open up or come back",
    ]
    if supports_seats and supports_seat_counts:
        lines.append(required_seats_line(required_seats))
    if not supports_seats:
        lines.append(
            "ℹ️ VOX publishes no seat data for these shows, so alerts cover showtimes and booking only."
        )
    elif not supports_seat_counts:
        lines.append("ℹ️ Seats arrive as a \"came back\" alert without a count.")
    elif seat_note:
        lines.append(f"ℹ️ {esc(seat_note)}")
    lines.append("All good? Confirm when you're ready.")
    return _blocks(*lines)


def follow_scope_label(branches: int) -> str:
    return f"{relative_date('*')} — {follow_branch_label(branches)} across VOX branches"


def watch_created_follow(
    movie: str,
    branches: int,
    cinemas: int,
    scope: str | None = None,
) -> str:
    return _blocks(
        f"✅ <b>Follow active</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>",
        f"🌍 {_branches(branches)}",
        f"I'm watching every show across {branch_scope_label(scope)}.",
        "You'll get a message the moment anything changes.",
        "Change the alert type or stop the follow from <b>🎟️ My watches</b>.",
    )


def no_showtimes_window(movie: str, date: str, scope: str | None = None) -> str:
    return _blocks(
        f"🍿 <b>No shows</b>\n{DIVIDER}",
        f"No shows for «<b>{esc(movie)}</b>» on {relative_date(date)} in {branch_scope_label(scope)}.",
        "Try another day or period.",
    )


def choose_branch() -> str:
    return _blocks(
        step_header(1, 4, "Branch"),
        "🏢 <b>Pick a branch</b>",
        "The one nearby, or the one you like more? 😄",
        "Or use <b>🏙️ Cairo branches only</b> / <b>🌍 All VOX branches</b> below.",
    )


def choose_date(branch: str) -> str:
    return _blocks(
        step_header(2, 4, branch),
        "📅 <b>Pick a date</b>",
        "The day that works for you — we'll catch the show 🗓️",
        "If the day you want isn't listed yet, we have a magic button 🆕 <b>Watch a new day open</b>.",
    )


def choose_movie_new_day(branch: str) -> str:
    return _blocks(
        step_header(3, 4, "New day"),
        "🆕 <b>Pick a movie</b>",
        f"I'll watch for the first new bookable day for this movie at <b>{esc(branch)}</b> 🗓️",
        "Can't find it? Tap <b>🔎 Search by name</b>.",
    )


def choose_movie(branch: str, date: str) -> str:
    path = f"{branch} › {relative_date(date)}"
    return _blocks(
        step_header(3, 4, path),
        "🎞️ <b>Pick a movie</b>",
        "The one you're in the mood for 🍿",
        "Can't find it? Tap <b>🔎 Search by name</b>.",
    )


def search_choose_branch(query: str = "") -> str:
    head = step_header(2, 4, "Search")
    if query:
        return _blocks(
            head,
            f"🔎 <b>Searching for “{esc(query)}”</b>",
            "Pick the branch first, and we'll do the digging 🕵️",
        )
    return _blocks(
        head, "🔎 <b>Movie search</b>", "Pick the branch first, and we'll do the digging 🕵️"
    )


def search_prompt(branch: str, date: str) -> str:
    path = f"{branch} › {relative_date(date)}"
    return _blocks(
        step_header(3, 4, path),
        "🔎 <b>Type the movie name</b>",
        "In Arabic or English — however you like ✍️",
        "Typos are fine, part of the name is enough.",
    )


def search_too_short() -> str:
    return "Type at least two letters so I can search 🔎"


def search_results(query: str, count: int, total: int) -> str:
    return _blocks(
        f"🔎 <b>Search results</b>\n{DIVIDER}",
        f"“<b>{esc(query)}</b>” — found <b>{count}</b> of {_count(total, 'movie')}.",
        "Pick the movie you want 🍿",
    )


def search_no_results(query: str, suggestions: list[str] | None = None) -> str:
    lines = [
        f"🍿 <b>No results</b>\n{DIVIDER}",
        f"No movie close to “<b>{esc(query)}</b>” on that date — maybe it's hiding 🕵️",
    ]
    if suggestions:
        lines.append("Did you mean one of these? Tap it 👇")
    else:
        lines.append("Try part of the name,\nthe English title,\nor browse all movies.")
    return _blocks(*lines)


def choose_showtime(movie: str, date: str, extra: str = "") -> str:
    path = f"{relative_date(date)} › {movie}"
    lines = [step_header(4, 4, path)]
    if extra:
        lines.append(extra)
    lines += [
        "🎟️ <b>Pick a showtime</b>",
        "🟢 Available · 🔴 Sold out · ⚪ Not on sale yet",
        "Pick the one you fancy — we'll handle the rest 🍿",
        "Or watch a group below.",
    ]
    return _blocks(*lines)


def format_label(value: object) -> str:
    key = _format_key(value)
    if key == "*":
        return "All formats"
    return FORMAT_LABELS_EN.get(key, str(value or key))


def format_filtered(value: str | None) -> str:
    if value is None:
        return "Showing all formats 🎭"
    return f"Showing {esc(value)} only 🎭"


def format_not_found() -> str:
    return "That format isn't available for the showtimes shown. Try another one."


def showtime_button(time: str, hall: str, status: str, seats: int | None) -> str:
    if status == AVAILABLE:
        icon = "🟢"
    elif status == SOLD_OUT:
        icon = "🔴"
    else:
        icon = "⚪"
    label = f"{icon} {format_time(time)} · {esc(hall)}"
    if status == AVAILABLE and seats is not None:
        label += f" · {_seats(seats)}"
    return label


def confirm_watch(
    branch: str,
    date: str,
    movie: str,
    time: str,
    hall: str,
    status: str = "",
    required_seats: int = 1,
    supports_seats: bool = True,
    supports_seat_counts: bool = True,
    seat_note: str = "",
) -> str:
    if not supports_seats:
        note = "I'll watch this show and message you when anything changes."
        seat_line = ""
    else:
        if status == SOLD_OUT:
            note = "This show is sold out right now. I'll watch it and message you as soon as seats come back."
        elif status == NOT_AVAILABLE:
            note = "I'll message you as soon as booking opens."
        elif status == AVAILABLE:
            note = "This show is available now — you can book right away, and I'll watch it if seats run out."
        else:
            note = "I'll watch this show and message you when anything changes."
        seat_line = (
            required_seats_line(required_seats) if supports_seat_counts else ""
        )
    return _blocks(
        f"🎬 <b>Review your watch</b>\n{DIVIDER}",
        _stack(
            f"<b>{esc(movie)}</b>",
            f"{esc(branch)}",
            f"{relative_date(date)} · {format_time(time)} · {esc(hall)}",
        ),
        _stack(seat_line, note, f"ℹ️ {esc(seat_note)}" if seat_note else ""),
        "All good? Confirm when you're ready.",
    )


def no_data() -> str:
    return _blocks(
        f"⏳ <b>Still fetching data</b>\n{DIVIDER}",
        "The cinema isn't responding right now.\nTry again in a minute 🙏",
    )


def loading_branches() -> str:
    return _blocks(
        f"⏳ <b>Loading branches…</b>\n{DIVIDER}", "One moment, setting the stage ☕"
    )


def loading_showtimes() -> str:
    return _blocks(
        f"⏳ <b>Loading shows from VOX branches…</b>\n{DIVIDER}",
        "Seeing what's new — this can take a few seconds ☕",
    )


def window_movie_prompt(scope: str | None = None) -> str:
    return _blocks(
        f"🔎 <b>Type the movie name</b>\n{DIVIDER}",
        f"Type the movie you want to watch across {branch_scope_label(scope)} (Arabic or English) ✍️",
    )


def choose_date_all_cinemas(scope: str | None = None) -> str:
    return _blocks(
        f"📅 <b>Pick a day</b>\n{DIVIDER}",
        f"Pick the day you want to watch across {branch_scope_label(scope)} 🗓️",
    )


def no_dates() -> str:
    return _blocks(
        f"📅 <b>No dates available</b>\n{DIVIDER}",
        "This branch hasn't opened any dates yet — taking its time ☕",
        "Try another branch, or wait a bit and we'll let you know.",
    )


def no_movies() -> str:
    return _blocks(
        f"🎬 <b>Booking isn't open yet</b>\n{DIVIDER}",
        "No movies on that date right now — they're still getting ready 🍿",
        "Try another date, and when showtimes appear they'll be right here.",
    )


def no_showtimes() -> str:
    return _blocks(
        f"🎟️ <b>No showtimes</b>\n{DIVIDER}",
        "Booking isn't open for this movie on that date yet — taking a deep breath 😮‍💨",
        "Try another movie or date.",
    )


IMAX_LINES_EN = {
    FULL_70MM: "🎥 Shot entirely on IMAX 70mm cameras — worth IMAX",
    PARTIAL_70MM: "🎥 Parts shot on IMAX 70mm cameras — worth IMAX",
    CERTIFIED_DIGITAL: "🎥 Shot on certified IMAX cameras — worth IMAX",
    PARTIAL_DIGITAL: "🎥 Parts shot on certified IMAX cameras",
    UNKNOWN: "🎥 Not known — not on the IMAX film list",
}


def imax_line(status: str | None) -> str:
    """English line for the movie card, or an empty string when not looked up."""

    if not status:
        return ""
    return IMAX_LINES_EN.get(status, "🎥 Not on the IMAX film list — likely an upscale")


def movie_info(name: str, synopsis: str | None, facts: str = "", extra: str = "") -> str:
    lines = [f"🎬 <b>{esc(name)}</b>\n{DIVIDER}"]
    if facts:
        lines.append(facts)
    if extra:
        lines.append(extra)
    if synopsis:
        lines.append(f"<i>{esc(synopsis)}</i>")
    else:
        lines.append("<i>No synopsis is available for this movie yet.</i>")
    return _blocks(*lines)


def confirm_movie_watch(
    branch: str,
    date: str,
    movie: str,
    count: int,
    statuses: list[str] | None = None,
    hall: str | None = None,
    required_seats: int = 1,
    supports_seats: bool = True,
    supports_seat_counts: bool = True,
    seat_note: str = "",
) -> str:
    states = statuses or []
    if not supports_seats:
        note = "I'll watch every showtime for this movie that day, and message you when a new one appears."
        seat_line = ""
    else:
        if states and all(state == "AVAILABLE" for state in states):
            note = "Shows are available now, and I'll watch each one in case seats come back."
        elif states and all(state == "SOLD_OUT" for state in states):
            note = "Every show is sold out right now. I'll watch them and message you as soon as seats come back."
        else:
            note = "I'll watch every showtime for this movie that day, and message you when booking opens or seats come back."
        seat_line = (
            required_seats_line(required_seats) if supports_seat_counts else ""
        )
    ticket = f"🎟️ All showtimes ({_count(count, 'showtime')})"
    if hall:
        ticket = f"🎭 {esc(hall)} — all showtimes ({_count(count, 'showtime')})"
    return _blocks(
        f"🎬 <b>Review your full-day watch</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}\n{relative_date(date)}\n{ticket}",
        _stack(seat_line, note, f"ℹ️ {esc(seat_note)}" if seat_note else ""),
        "All good? Confirm when you're ready.",
    )


def watch_created_movie(
    branch: str,
    date: str,
    movie: str,
    count: int,
    hall: str | None = None,
    supports_seats: bool = True,
) -> str:
    format_text = f"\n🎭 {esc(hall)}" if hall else ""
    note = (
        "As soon as any booking opens or seats come back,\nyou'll get a message."
        if supports_seats
        else "As soon as a new showtime appears,\nyou'll get a message."
    )
    return _blocks(
        f"✅ <b>Watch active</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n"
        f"{esc(branch)}\n"
        f"{relative_date(date)}{format_text}\n"
        f"🎟️ Every showtime ({_count(count, 'showtime')})",
        note,
        "Set the alert type in <b>⚙️ Alert settings</b>.",
    )


def watch_created(branch: str, date: str, movie: str, time: str, hall: str) -> str:
    return _blocks(
        f"✅ <b>Watch active</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n"
        f"{esc(branch)}\n"
        f"{relative_date(date)} · {format_time(time)}\n"
        f"{esc(hall)}",
        "You'll get a message when anything changes.",
        "Set the alert type in <b>⚙️ Alert settings</b>.",
    )


def confirm_all_dates(
    branch: str,
    movie: str,
    count: int,
    hall: str | None = None,
    required_seats: int = 1,
    supports_seats: bool = True,
    supports_seat_counts: bool = True,
    seat_note: str = "",
) -> str:
    format_text = f"\n🎭 {esc(hall)}" if hall else ""
    seat_line = (
        required_seats_line(required_seats)
        if supports_seats and supports_seat_counts
        else ""
    )
    return _blocks(
        f"🎬 <b>Review your every-date watch</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n"
        f"{esc(branch)}{format_text}\n"
        f"Every date available now ({_count(count, 'day')})",
        _stack(
            seat_line,
            "I'll watch every day this movie plays, and any new date that opens.",
            f"ℹ️ {esc(seat_note)}" if seat_note else "",
        ),
        "All good? Confirm when you're ready.",
    )


def watch_created_all_dates(
    branch: str,
    movie: str,
    count: int,
    hall: str | None = None,
    supports_seats: bool = True,
) -> str:
    format_text = f"\n🎭 {esc(hall)}" if hall else ""
    note = (
        "If a new date opens or seats come back,\nyou'll get a message."
        if supports_seats
        else "If a new date opens,\nyou'll get a message."
    )
    return _blocks(
        f"✅ <b>Watch active</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n"
        f"{esc(branch)}{format_text}\n"
        f"Every available date ({_count(count, 'day')})",
        note,
        "Set the alert type in <b>⚙️ Alert settings</b>.",
    )


def confirm_new_day(branch: str, movie: str) -> str:
    return _blocks(
        f"🆕 <b>Review your new-day watch</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}",
        "I'll watch for the first new bookable day for this movie at this branch.\n"
        "You won't get seat or other update alerts.",
        "All good? Confirm when you're ready.",
    )


def watch_created_new_day(branch: str, movie: str) -> str:
    return _blocks(
        f"✅ <b>New-day watch active</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}",
        "As soon as a new day opens for booking,\nyou'll get a message.",
        "This watch doesn't expire automatically.\nIt stays active until you stop it.",
    )


def watch_converted_new_day(branch: str, movie: str) -> str:
    return _blocks(
        f"✅ <b>Converted to a new-day watch</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}",
        "As soon as a new day opens for booking,\nyou'll get a message.",
        "This watch doesn't expire automatically.\nIt stays active until you stop it.",
    )


def availability_now(
    sessions: list[tuple[str, str, str, int | None]],
    status: str = "",
    seats: int | None = None,
    required_seats: int = 1,
    scope: str = "showtime",
    supports_seats: bool = True,
    supports_seat_counts: bool = True,
) -> str:
    """Current seat availability plus a promise to keep watching.

    ``sessions`` is ``(time, hall, status, seats)`` per screening.  It is
    appended to the "watch created" card so a new watch never feels like a
    blind subscription: the user sees what is bookable right now and is told
    that the watcher keeps running for new seats.
    """

    session_lines: list[str] = []
    if sessions:
        for time, hall, state, count in sessions[:6]:
            session_lines.append(
                f"🕐 {format_time(time)} · {esc(hall)} — {_session_state(state, count, required_seats)}"
            )
        if len(sessions) > 6:
            session_lines.append(f"…and {_showtimes(len(sessions) - 6)} more")
    elif status:
        session_lines.append(_session_state(status, seats, required_seats))
    else:
        session_lines.append("I couldn't read the current availability.")
    if scope == "movie_all_dates":
        promise = (
            "I'll keep watching this movie on every available date.\n"
            "As soon as new seats open up or booking opens, you'll get a message right away."
        )
        if not supports_seat_counts:
            promise = (
                "I'll keep watching this movie on every available date.\n"
                "As soon as a new showtime appears or seats come back, you'll get a message right away."
            )
        if not supports_seats:
            promise = (
                "I'll keep watching this movie on every available date.\n"
                "As soon as a new showtime or date appears, you'll get a message right away."
            )
    elif scope == "movie":
        promise = (
            "I'll keep watching this movie on that day.\n"
            "As soon as new seats open up or booking opens, you'll get a message right away."
        )
        if not supports_seat_counts:
            promise = (
                "I'll keep watching this movie on that day.\n"
                "As soon as a new showtime appears or seats come back, you'll get a message right away."
            )
        if not supports_seats:
            promise = (
                "I'll keep watching this movie on that day.\n"
                "As soon as a new showtime appears, you'll get a message right away."
            )
    else:
        promise = (
            "I'll keep watching this showtime.\n"
            "As soon as new seats open up or booking opens, you'll get a message right away."
        )
        if not supports_seat_counts:
            promise = (
                "I'll keep watching this showtime.\n"
                "As soon as seats come back, you'll get a message right away."
            )
        if not supports_seats:
            promise = (
                "I'll keep watching this showtime.\n"
                "As soon as anything changes, you'll get a message right away."
            )
    return _blocks(
        "📊 <b>Available right now</b>",
        _stack(*session_lines),
        _stack(promise),
    )


def all_dates_unavailable() -> str:
    return _blocks(
        f"📅 <b>No dates available</b>\n{DIVIDER}",
        "This branch hasn't opened any dates yet — taking its time ☕",
        "Try a specific date, or wait for booking to open.",
    )


def watch_limit_reached(
    limit: int,
    supporter_limit: int = 10,
    min_amount: int = 50,
    is_supporter: bool = False,
) -> str:
    if is_supporter:
        return _blocks(
            f"⚠️ <b>You've reached the maximum</b>\n{DIVIDER}",
            f"You have <b>{_count(limit, 'watch', 'watches')}</b>.",
            "Remove an old watch from <b>My watches</b>\nto add a new one.",
        )
    return _blocks(
        f"⚠️ <b>You've reached the free limit</b>\n{DIVIDER}",
        f"You have <b>{_count(limit, 'watch', 'watches')}</b>, which is the free limit.",
        f"To reach <b>{_count(supporter_limit, 'watch', 'watches')}</b>,\n"
        "you can support the project <b>once</b>\n"
        f"with a minimum of <b>{min_amount} EGP</b> from <b>Support the project</b> 💛",
        "Or remove an old watch from <b>My watches</b>.",
    )


def watches_trimmed(removed: int, limit: int) -> str:
    return _blocks(
        f"✂️ <b>Your watches were trimmed</b>\n{DIVIDER}",
        f"I removed {removed} watch{'es' if removed != 1 else ''} "
        f"because the new limit is <b>{_count(limit, 'watch', 'watches')}</b>.",
        "The watches with the nearest dates stayed with you;\n"
        "you can add more from <b>Support the project</b> or remove and add again.",
    )


def duplicate_watch() -> str:
    return _blocks(
        f"👌 <b>You already have this watch</b>\n{DIVIDER}",
        "No need to repeat it — I'll message you when something changes 🔔",
    )


# ------------------------------------------------------------------- my watches
def no_watches() -> str:
    return _blocks(
        f"🍿 <b>No watches yet</b>\n{DIVIDER}",
        "A fresh start — add your first watch and we'll keep an eye on it 👀",
        "We'll message you when booking opens or a seat comes back.",
        "Tap <b>🎯 Add a watch</b> below.",
    )


def watches_retention_note(days: int) -> str:
    return (
        f"<i>🧹 Watches are removed automatically "
        f"{_count(days, 'day')} after their show starts.</i>"
    )


def watches_group(date: str) -> str:
    if date == "*":
        return "📅 <b>Every available date</b>"
    return f"📅 <b>{relative_date(date)}</b>"


def confirm_delete_all(count: int) -> str:
    return _blocks(
        f"🗑️ <b>Are you sure?</b>\n{DIVIDER}",
        f"I'll delete <b>{_count(count, 'active watch', 'active watches')}</b> — "
        "and they can't be restored.",
        "If you want them back, you'd start from scratch.",
    )


def confirm_remove_watch(movie: str, when: str) -> str:
    return _blocks(
        f"❌ <b>Remove this watch?</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(when)}",
        "You won't get alerts about it anymore.",
    )


def watches_page_title(count: int) -> str:
    return f"🎟️ <b>My watches</b> · {_count(count, 'active watch', 'active watches')}"


def watch_mode_label(mode: str | None) -> str:
    return {
        "seats": "When seats open up or come back",
        "showtimes": "When a new showtime appears",
        "opening": "When booking opens",
        "new_date": "When a new day opens for booking",
    }.get(mode or "all", "All alerts")


def watch_mode_hint(mode: str | None) -> str:
    return {
        "seats": "the moment seats open up on a show, or come back after selling out.",
        "showtimes": "the moment a new time is added to a day already on sale.",
        "opening": "the moment a listed show becomes bookable.",
        "new_date": "the moment a whole new day opens for booking.",
    }.get(mode or "all", "everything above.")


def seat_data_note(provider: str | None = None) -> str:
    """Explain what seat information this cinema actually publishes."""

    code = (provider or "").strip().lower()
    if code == "vox":
        return ""
    if code == "all":
        return (
            "Seat detail depends on the cinema: VOX gives a live count, "
            "Renaissance reports whether a show is available, and Premiere has no seat data."
        )
    if code == "renaissance":
        return (
            "Renaissance tells us when a show becomes available again, "
            "but not how many seats are left."
        )
    return (
        "This cinema does not publish seat data, so we alert on showtimes "
        "and booking only."
    )


def seat_data_summary() -> str:
    return "• <b>VOX</b>: live seat counts, so you can set a minimum."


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
    required_seats: int = 1,
) -> str:
    state = STATUS_LABELS_EN.get(str(status or "").upper(), "Unknown")
    if seats not in (None, ""):
        state = f"{state} · {_seats(int(seats))}"
    scope = scope or "showtime"
    format_text = f" · {esc(hall)}" if hall and hall != "*" else ""
    if scope == "movie_all_dates" and (mode or "all") == "new_date":
        ticket = "🆕 New day watch"
    elif scope == "movie_all_dates":
        ticket = f"📅 Every available date · all showtimes{format_text}"
    elif scope == "movie":
        ticket = f"🎟️ All showtimes{format_text} · {esc(state)}"
    else:
        ticket = f"🕐 {format_time(time)}{format_text} · {esc(state)}"
    mode_text = watch_mode_label(mode)
    # Only seat alerts use the threshold; other modes would show noise.
    if (mode or "all") in {"all", "seats"} and int(required_seats) > 1:
        mode_text += f" · 🪑 {_needed_seats(required_seats)}"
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
    required_seats: int = 1,
    supports_seats: bool = True,
    supports_seat_counts: bool = True,
    seat_note: str = "",
) -> str:
    snooze = (
        f"⏸️ Snoozed until {esc(snoozed_until_text)}"
        if snoozed_until_text
        else "⏰ Not snoozed"
    )
    scope = scope or "showtime"
    format_text = f" · {esc(hall)}" if hall and hall != "*" else ""
    if scope == "movie_all_dates" and (mode or "all") == "new_date":
        ticket = "🆕 New day watch"
    elif scope == "movie_all_dates":
        ticket = f"📅 Every available date · all showtimes{format_text}"
    elif scope == "movie":
        ticket = f"🎟️ All showtimes{format_text}"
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
            f"🪑 Alert me at: <b>{_needed_seats(required_seats)} or more</b>"
            if supports_seats
            and supports_seat_counts
            and (mode or "all") in {"all", "seats"}
            else "",
            snooze,
            f"ℹ️ {esc(seat_note)}" if seat_note else "",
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
        types.append(f"🪑 <b>When seats open up or come back</b> — {watch_mode_hint('seats')}")
    if seat_note:
        types.append(f"ℹ️ <i>{esc(seat_note)}</i>")
    types.extend(
        [
            f"🕐 <b>When a new showtime appears</b> — {watch_mode_hint('showtimes')}",
            f"🎫 <b>When booking opens</b> — {watch_mode_hint('opening')}",
        ]
    )
    if (scope or "showtime") == "movie_all_dates":
        types.append(f"📅 <b>When a new day opens for booking</b> — {watch_mode_hint('new_date')}")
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
        ticket = "🆕 New day watch"
    elif scope == "movie_all_dates":
        ticket = f"🎟️ Every available date — all showtimes{format_text}"
    elif scope == "movie":
        ticket = f"🎟️ All showtimes{format_text}"
    else:
        ticket = f"🕐 {format_time(time)}{format_text}"
    lines = [
        f"⏰ <b>Reminder about the watch you set</b>\n{DIVIDER}",
        f"🎬 <b>{esc(movie)}</b>",
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 {relative_date(date)}",
            ticket,
        ),
    ]
    if scope != "movie_all_dates":
        lines.append(f"📊 Status now: {esc(state)}")
    lines.append("That's the latest status we have — open the page to check it yourself.")
    return _blocks(*lines)


def watch_snoozed(until_text: str) -> str:
    return f"⏰ I'll hold alerts until <b>{esc(until_text)}</b>, then remind you."


def watch_unsnoozed() -> str:
    return "✅ Alerts are back on."


def watch_removed_from_alert() -> str:
    return "✅ Watch removed. You won't get alerts about it anymore."


def watch_mode_set(mode: str | None) -> str:
    return f"✅ Alerts are now: <b>{watch_mode_label(mode)}</b>"


def watch_removed() -> str:
    return "✅ Watch removed."


def all_watches_removed() -> str:
    return "✅ All watches deleted."


def watch_expired_summary(items: list[str], more: int = 0) -> str:
    total = len(items) + more
    lines = [f"🧹 <b>Removed {_count(total, 'finished watch', 'finished watches')}</b>\n{DIVIDER}"]
    lines.extend(f"• {item}" for item in items)
    if more:
        lines.append(f"• and {_count(more, 'more watch', 'more watches')}")
    lines += [
        "Their shows have already started, so I can't send alerts about them anymore.",
        "To watch a new show, tap <b>➕ Add a watch</b>.",
    ]
    return _blocks(*lines)


def watch_expired_row(movie: str, branch: str, date: str, showtime: str) -> str:
    when = relative_date(date)
    if showtime and showtime != "*":
        when = f"{when} — {format_time(showtime)}"
    return f"<b>{esc(movie)}</b> — {esc(branch)} — {when}"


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
        f"🎟️ <b>Booking opened for this show</b>\n{DIVIDER}",
        f"🎬 <b>{esc(movie)}</b>",
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 Screening: {relative_date(date)}",
            f"🕐 {format_time(time)} · {esc(hall)}",
            f"🪑 {_seats(seats)} available" if seats else "",
        ),
        "This show is bookable now. Tap the button below and pick your seats before it fills up.",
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
    title = (
        "🪑 <b>Seats came back to a show</b>"
        if came_back
        else "🪑 <b>Seats are available now</b>"
    )
    if came_back and seats:
        body = (
            f"This show was full, and now <b>{_seats(seats)}</b> came back. "
            "Book before it fills up again."
        )
    elif came_back:
        body = (
            "This show was full, and seats are available again. "
            "Book before it fills up again."
        )
    elif seats:
        body = f"<b>{_seats(seats)}</b> are available for this show. Pick your seat below."
    else:
        body = "Seats are available for this show now. Open the page and pick your seat."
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
        f"🎟️ <b>Booking opened for this movie</b>\n{DIVIDER}",
        f"🎬 <b>{esc(movie)}</b>",
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 Screening: {relative_date(date)}",
            f"🕘 {times_text}" if times_text else "",
            f"🪑 {_seats(seats)} available" if seats else "",
        ),
        "These showtimes are bookable now — pick the one that suits you below.",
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
    title = (
        "🪑 <b>Seats came back for this movie</b>"
        if came_back
        else "🪑 <b>Seats are available for this movie</b>"
    )
    if came_back:
        body = (
            "These shows were full, and seats are available again. "
            "Pick your showtime below."
        )
    else:
        body = "Seats are available for this movie now. Pick your showtime below."
    return _blocks(
        f"{title}\n{DIVIDER}",
        f"🎬 <b>{esc(movie)}</b>",
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 {relative_date(date)}",
            f"🕘 {times_text}" if times_text else "",
            f"🪑 {_seats(seats)} now available" if seats else "",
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
        f"📅 <b>A new day opened for booking</b>\n{DIVIDER}",
        f"🎬 <b>{esc(movie)}</b>",
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 {relative_date(date)}",
        ),
        summary,
        *halls,
        "🎟️ Every showtime has its own button below — tap the one that suits you.",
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
        f"🕐 <b>New showtimes appeared</b>\n{DIVIDER}",
        f"🎬 <b>{esc(movie)}</b>",
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 {relative_date(date)}",
            f"🕘 {times_text}" if times_text else "",
            f"🪑 {_seats(seats)} available" if seats else "",
        ),
        "These showtimes are bookable now. Open the list below and pick the one that suits you.",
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
    return "🔔 An alert from a watch you created · We only report changes; booking happens on the cinema's site."


def alert_followup(previous_clock: str) -> str:
    """Say plainly that this is a newer alert about the same film."""

    return (
        "🔁 <b>New alert about the same movie</b>\n"
        f"The previous alert was at {previous_clock} — the details below are newer."
    )


def alert_sent_at(clock: str) -> str:
    """One small timestamp that tells two similar cards apart."""

    return f"🕒 Alert sent at {clock}"


# ------------------------------------------------------------------- settings
def delivery_label(mode: str | None) -> str:
    return "Hourly digest" if (mode or "instant").lower() == "hourly" else "Instant"


def delivery_text(current: str | None = None) -> str:
    return _blocks(
        f"⏱️ <b>How movie alerts are delivered</b>\n{DIVIDER}",
        _stack(
            "<b>⚡ Instant</b> — every new movie, date or showtime arrives right away.",
            "<b>🕐 Hourly digest</b> — one message every hour with everything new.",
        ),
        "Alerts from watches you create yourself always arrive instantly.",
        f"Current: <b>{delivery_label(current)}</b>",
    )


def settings_text(discovery_enabled: bool, language: str | None = None) -> str:
    hint = (
        ""
        if discovery_enabled
        else "💡 <i>Turn on movie and showtime alerts to hear about every new movie, "
        "date or showtime the moment it drops.</i>"
    )
    return _blocks(
        f"⚙️ <b>Settings</b>\n{DIVIDER}",
        _stack(
            f"🍿 Movie and showtime alerts: {'on ✅' if discovery_enabled else 'off ⛔'}",
            hint,
            "🔔 Each watch's alert type is set from that watch's own screen.",
            f"🗣️ Language: {'العربية' if (language or 'en') == 'ar' else 'English'}",
        ),
        version_line(),
    )


def advanced_settings_text(
    branch_count: int, delivery: str | None = "instant", cairo_only: bool = False
) -> str:
    if branch_count == 0:
        branches = "All VOX branches"
    elif cairo_only:
        branches = "Cairo branches only"
    else:
        branches = _count(branch_count, "branch", "branches")
    return _blocks(
        f"⚙️ <b>Advanced options</b>\n{DIVIDER}",
        _stack("<b>📍 Favourite VOX branches</b>", f"Current: {esc(branches)}"),
        _stack("<b>⏱️ Delivery</b>", f"Current: {delivery_label(delivery)}"),
        "ℹ️ Seat alerts are always on; each watch still controls its own alert type.",
        version_line(),
    )


def choose_branches_text() -> str:
    return _blocks(
        f"🏢 <b>Pick your VOX branches</b>\n{DIVIDER}",
        "Where should movie and showtime alerts come from? 🔔",
        _stack(
            "🏢 <b>One or more branches</b> — your call.",
            "🏙️ <b>Cairo branches only</b> — Almaza + Mall of Egypt.",
            "🌍 <b>All VOX branches</b> — everything, as it happens.",
        ),
        "Pick an option below.",
    )


# -------------------------------------------------------------------- support
def support_text(
    limit: int = 10,
    min_amount: int = 50,
    is_supporter: bool = False,
    current_limit: int = 2,
) -> str:
    if is_supporter:
        status = _stack(
            "You already support the project 💛",
            f"Your current limit is <b>{_count(current_limit, 'watch', 'watches')}</b>.",
            "You can donate again whenever you like.",
        )
    else:
        status = _stack(
            "Cinema Radar is free for everyone 🍿",
            "Every user gets <b>2 watches</b> for free.",
        )
    return _blocks(
        f"💛 <b>Support the project</b>\n{DIVIDER}",
        status,
        _stack(
            f"Optional support, minimum <b>{min_amount} EGP</b> each time,",
            f"and your watch limit becomes <b>{_count(limit, 'watch', 'watches')}</b> for good.",
            "Not a monthly subscription, and zero pressure 🙌",
        ),
        _stack(
            "Pay with Vodafone Cash or InstaPay,",
            "then send a screenshot of the transfer or the transaction ID.",
            "The admin reviews and approves it.",
        ),
        "How would you like to support?",
    )


def support_manual_text(method: str, account: str, min_amount: int = 50, limit: int = 10) -> str:
    name = "Vodafone Cash" if method == "vodafone_cash" else "InstaPay"
    target = "Vodafone Cash number" if method == "vodafone_cash" else "InstaPay account"
    return _blocks(
        f"💛 <b>Support via {name}</b>\n{DIVIDER}",
        _stack(
            f"Send to this {target}:",
            f"<code>{esc(account)}</code>",
        ),
        f"Minimum <b>{min_amount} EGP</b> — not a subscription.",
        _stack(
            "After paying, tap <b>✅ I paid</b>,",
            "then send the transfer screenshot or transaction ID.",
            f"The admin reviews it, and once approved your limit becomes "
            f"<b>{_count(limit, 'watch', 'watches')}</b>.",
        ),
        "⚠️ <i>Transfers are not activated automatically.</i>",
    )


def support_ask_amount(min_amount: int = 50) -> str:
    return _blocks(
        f"💰 <b>How much did you send?</b>\n{DIVIDER}",
        f"The minimum is <b>{min_amount} EGP</b>.",
        "Pick an amount below,\nor type it in digits (example: 75).",
    )


def support_amount_invalid() -> str:
    return "Type a valid amount in digits, for example: 50 🙏"


def support_custom_amount_prompt() -> str:
    return _blocks(
        "✍️ <b>Type the amount</b>",
        "How much did you send? Just the number (example: 75) 💰",
    )


def support_below_minimum_warning() -> str:
    return "⚠️ That's below the minimum — it goes to the admin, who decides."


def support_ask_proof(method: str) -> str:
    name = "Vodafone Cash" if method == "vodafone_cash" else "InstaPay"
    return _blocks(
        f"📸 <b>{name} transfer proof</b>\n{DIVIDER}",
        _stack(
            "Send the transfer screenshot or the transaction ID.",
            "If the screenshot is a file, send it as-is.",
        ),
        "If you'd rather stop, tap <b>Cancel</b>.",
    )


def support_proof_received() -> str:
    return _blocks(
        f"✅ <b>Proof received</b>\n{DIVIDER}",
        "It's with the admin for review, and you'll get a message as soon as it's checked 🙌",
    )


def support_approved(amount: float | None = None, limit: int = 10) -> str:
    amount_text = f" ({amount:g} EGP)" if amount else ""
    return _blocks(
        f"✅ <b>Your support is confirmed{amount_text}</b>\n{DIVIDER}",
        f"Thank you so much 💛\nYour limit is now <b>{_count(limit, 'watch', 'watches')}</b> — enjoy 🍿",
    )


def support_rejected() -> str:
    return _blocks(
        f"❌ <b>The proof isn't clear</b>\n{DIVIDER}",
        "The transfer isn't complete,\nor the screenshot is hard to read.",
        "You can send it again from <b>Support the project</b>.",
    )


def support_already_handled() -> str:
    return "This request was already reviewed ✅"


def support_admin_new(
    donation_id: int,
    user_id: int,
    method: str,
    amount: float | None,
    note: str,
    min_amount: int = 50,
    below_minimum: bool = False,
    already_supporter: bool = False,
    user_name: str | None = None,
    username: str | None = None,
) -> str:
    name = "Vodafone Cash" if method == "vodafone_cash" else "InstaPay"
    amount_text = f"{amount:g} EGP" if amount else "Not specified"
    warning = f"\n⚠️ <b>Below the minimum ({min_amount} EGP)</b>" if below_minimum else ""
    repeat = (
        "\nStatus: already a supporter — this donation won't change the limit"
        if already_supporter
        else ""
    )
    handle = f"@{esc(username)}" if username else "—"
    return _blocks(
        f"<b>New support proof #{donation_id}</b>{warning}\n{DIVIDER}",
        f"Name: {esc(user_name or '—')}\n"
        f"Telegram: {handle}\n"
        f"Telegram ID: <code>{user_id}</code>\n"
        f"Method: {name}\n"
        f"Amount: {esc(amount_text)}\n"
        f"Note: {esc(note or '—')}{repeat}",
        "Review the proof, then decide:",
    )


def support_admin_decided(donation_id: int, approved: bool) -> str:
    state = "Approved ✅" if approved else "Rejected ❌"
    return f"Request #{donation_id}: {state}"


def support_not_configured() -> str:
    return "Manual support isn't configured right now. Contact the admin."


# ------------------------------------------------------------------- feedback
def feedback_categories_text() -> str:
    return _blocks(
        f"✍️ <b>Send us feedback</b>\n{DIVIDER}",
        _stack(
            "Pick the type first,",
            "then write the details in one message.",
        ),
        _stack(
            "Every message reaches the admin,",
            "and helps us improve the bot 💛",
        ),
    )


def feedback_category_label(category: str) -> str:
    return {
        "idea": "Idea",
        "bug": "Bug",
        "movie": "Missing movie",
        "other": "Something else",
    }.get(category, "Something else")


def feedback_text(category: str | None = None) -> str:
    label = feedback_category_label(category) if category else "Feedback"
    return _blocks(
        f"✍️ <b>Send feedback</b>\n{DIVIDER}",
        f"Type: <b>{esc(label)}</b>",
        "Write your feedback or idea in one message.",
    )


def feedback_thanks() -> str:
    return _blocks(
        f"✅ <b>We got your feedback</b>\n{DIVIDER}",
        "Thanks for helping us improve the bot 💛\nYour opinion genuinely matters.",
    )


def feedback_too_soon() -> str:
    return "We got feedback from you recently 🙏 Try again in an hour."


def feedback_admin(
    user_id: int, username: str | None, text: str, first_name: str | None = None
) -> str:
    if username:
        who = f"@{esc(username)}"
    elif first_name:
        who = esc(first_name)
    else:
        who = f"<code>{user_id}</code>"
    reference = f"\n\n<i>ID: <code>{user_id}</code></i>" if username or first_name else ""
    return _blocks(
        f"<b>✍️ New feedback</b>\n{DIVIDER}",
        f"From {who}:",
        f"{esc(text)}{reference}",
    )


# ------------------------------------------------------------------ discovery
def _blocks(*blocks: str) -> str:
    """Join sections with one blank line, the same rhythm on every screen."""

    return "\n\n".join(block for block in blocks if block)


def _stack(*lines: str) -> str:
    """Stack related lines tight, one fact per line, with no gaps between them."""

    return "\n".join(line for line in lines if line)


def _cinema_line(branch: str, provider: str | None = None) -> str:
    """Cinema brand and branch on one readable line."""

    return f"🏢 <b>{cinema_name(provider)}</b> · {esc(branch)}"


_FORMAT_NAMES = {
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


def _format_name(value: object) -> str:
    key = _format_key(value)
    return _FORMAT_NAMES.get(key, key if key != "*" else str(value or ""))


def _place(movie: str, branch: str, provider: str | None) -> str:
    return _blocks(
        f"🎬 <b>{esc(movie)}</b>",
        _cinema_line(branch, provider),
    )


def discovery_new_movie(
    movie: str,
    branch: str,
    date: str | None,
    hall: str | None,
    provider: str | None = None,
    seats: int | None = None,
) -> str:
    return _blocks(
        "🍿 <b>A new movie just opened</b>",
        DIVIDER,
        _place(movie, branch, provider),
        f"📅 From {relative_date(date)}" if date else "",
        f"🎭 {esc(hall)}" if hall else "",
        f"🪑 {_seats(seats)} available" if seats else "",
        "✨ <i>Its first showtimes are live — you can book now.</i>",
    )


def discovery_new_date(
    movie: str,
    branch: str,
    date: str,
    provider: str | None = None,
    hall: str | None = None,
    seats: int | None = None,
) -> str:
    return _blocks(
        "📅 <b>A new day opened for booking</b>",
        DIVIDER,
        _place(movie, branch, provider),
        f"📅 From {relative_date(date)}",
        f"🎭 {esc(hall)}" if hall else "",
        "🎟️ <i>Booking is now open for a whole new day — pick your showtime below.</i>",
    )


def discovery_new_showtimes(
    movie: str,
    branch: str,
    date: str,
    times: list[str],
    provider: str | None = None,
    hall: str | None = None,
    seats: int | None = None,
) -> str:
    joined = _times_list(times, limit=6)
    return _blocks(
        "🎟️ <b>New showtimes just dropped</b>",
        DIVIDER,
        _place(movie, branch, provider),
        f"📅 {relative_date(date)}",
        f"🎭 {esc(hall)}" if hall else "",
        f"🕘 {joined}",
        f"🪑 {_seats(seats)} available at the earliest show" if seats else "",
        "🍿 <i>These showtimes are bookable now — pick the one that suits you.</i>",
    )


def discovery_new_format(
    branch: str,
    date: str,
    formats: list[str],
    previous: list[str],
    sessions: list[tuple[str, str]],
    provider: str | None = None,
) -> str:
    new = " · ".join(esc(_format_name(key)) for key in formats)
    old = " · ".join(esc(_format_name(key)) for key in previous)
    shown = sessions[:5]
    lines = [f"🎬 {esc(name)} — {format_clock(time)}" for name, time in shown]
    hidden = len(sessions) - len(shown)
    if hidden > 0:
        lines.append(f"➕ and {_count(hidden, 'more show', 'more shows')}")
    return _blocks(
        "🎭 <b>A new hall type just opened</b>",
        DIVIDER,
        _cinema_line(branch, provider),
        f"📅 {relative_date(date)}",
        f"✨ New: {new}",
        f"🎟️ Previously: {old}" if old else "",
        _stack("🎬 New showtimes", *lines) if lines else "",
        "🏁 <i>This day was already on sale — the new hall type was added today.</i>",
    )


def discovery_booking_opened(
    movie: str,
    branch: str,
    date: str,
    times: list[str],
    provider: str | None = None,
    hall: str | None = None,
    opened_date: str | None = None,
) -> str:
    joined = _times_list(times, limit=6)
    return _blocks(
        "🎟️ <b>Booking just opened</b>",
        DIVIDER,
        _place(movie, branch, provider),
        f"📅 Screening: {relative_date(date)}",
        f"🎭 {esc(hall)}" if hall else "",
        f"🕘 {joined}",
        "🏁 <i>These shows are on sale now — book below before they fill up.</i>",
    )


def discovery_booking_reopened(
    movie: str,
    branch: str,
    date: str,
    times: list[str],
    provider: str | None = None,
    hall: str | None = None,
    opened_date: str | None = None,
) -> str:
    joined = _times_list(times, limit=6)
    return _blocks(
        "🪑 <b>Seats came back</b>",
        DIVIDER,
        _place(movie, branch, provider),
        f"📅 Screening: {relative_date(date)}",
        f"🎭 {esc(hall)}" if hall else "",
        f"🕘 {joined}",
        "🏁 <i>This show was full, and seats are available again — book before it fills up.</i>",
    )


def discovery_upcoming_released(
    movie: str,
    branch: str,
    date: str | None,
    hall: str | None = None,
    provider: str | None = None,
    seats: int | None = None,
) -> str:
    return _blocks(
        "🍿 <b>The movie you were waiting for is here</b>",
        DIVIDER,
        _place(movie, branch, provider),
        f"📅 From {relative_date(date)}" if date else "",
        f"🎭 {esc(hall)}" if hall else "",
        f"🪑 {_seats(seats)} available at the earliest show" if seats else "",
        "🎬 <i>Its first showtimes are live — you can book now.</i>",
    )


def discovery_movie_opening(
    movie: str,
    provider: str | None,
    branches: list[str],
    dates: list[str | None],
    hidden: int = 0,
) -> str:
    """One card for a film that opened in several branches at once."""

    lines = []
    for index, branch in enumerate(branches):
        when = dates[index] if index < len(dates) else None
        suffix = f" — from {relative_date(when)}" if when else ""
        lines.append(f"• {esc(branch)}{suffix}")
    more = f"➕ and {_branches(hidden)} more" if hidden > 0 else ""
    return _blocks(
        f"🍿 <b>A new movie is now booking</b>\n{DIVIDER}",
        f"🎬 <b>{esc(movie)}</b>",
        _stack(
            f"🏢 <b>{cinema_name(provider)}</b> · started in "
            f"<b>{_branches(len(branches) + hidden)}</b>",
            *lines,
            more,
        ),
        "🍿 <i>Tap “Watch movie” and we'll alert you the moment anything changes.</i>",
    )


def discovery_digest(
    branch: str,
    count: int,
    lines: list[str],
    provider: str | None = None,
    hidden: int = 0,
    page: int = 0,
    pages: int = 0,
    sent_at: str | None = None,
) -> str:
    body = "\n\n".join(lines)
    more = f"➕ {_count(hidden, 'more update', 'more updates')}" if hidden > 0 else ""
    header = f"🍿 <b>{_count(count, 'new update', 'new updates')} from your cinemas</b>"
    stamp = alert_sent_at(format_clock(sent_at)) if sent_at else ""
    page_line = (
        f"📄 Page {page} of {pages} · {_count(len(lines), 'update', 'updates')}"
        if pages > 1
        else ""
    )
    footer = (
        "👀 <i>If a movie catches your eye, tap “Watch movie” and we'll alert you "
        "when anything changes.</i>"
    )
    if page and pages and page < pages:
        footer = (
            "👀 <i>If a movie catches your eye, tap “Watch movie” — the rest of the "
            "updates arrive in the next message.</i>"
        )
    sections = [
        header,
        stamp,
        page_line,
        _cinema_line(branch, provider),
        DIVIDER,
        body,
        more,
        footer,
    ]
    return "\n\n".join(section for section in sections if section)


def discovery_watch_prompt() -> str:
    return _blocks(
        "🔔 <b>Which movie do you want to watch?</b>",
        DIVIDER,
        "Pick the movie you want to hear about:",
    )


def discovery_stopped() -> str:
    return _blocks(
        "🔕 <b>Movie and showtime alerts are off</b>",
        "You won't get alerts about new movies, dates or showtimes.",
        "Your regular watches are untouched.",
        "You can turn them back on anytime with the button below or in <b>Settings</b>.",
    )


def discovery_resumed() -> str:
    return _blocks(
        "🔔 <b>Alerts are back on</b>",
        "You'll hear about everything new from the branches you picked.",
    )


def discovery_offer() -> str:
    return (
        "🔔 <b>New-movie alerts are off.</b> "
        "Turn them on to hear about every new movie and every new bookable date."
    )


def discovery_started() -> str:
    return _blocks(
        "🔔 <b>New-movie alerts are on</b>",
        "You'll hear about every new movie and every new bookable date at the cinemas you pick.",
        "They arrive as a summary, not a message for every change.",
        "You can change the timing or stop them in <b>Settings</b>.",
    )


def discovery_declined() -> str:
    return "Okay 👌 We won't ask again. You can turn them on in Settings anytime."


def discovery_alert_expired() -> str:
    return _blocks(
        "⌛ <b>This alert has expired</b>",
        "Alerts stay tappable for seven days.",
        "Open the latest alert or go to /settings.",
    )


def discovery_channel(event_text: str) -> str:
    return f"{event_text}\n\n#cinemaradar"


# ---------------------------------------------------------------------- admin
def admin_text(data: dict[str, object], charts: dict[str, str] | None = None) -> str:
    blocks = [
        f"🛠️ <b>Admin panel</b>\n{DIVIDER}",
        "<b>👥 People</b>\n"
        f"• Active users: <b>{data.get('active_users', 0)}</b>\n"
        f"• Supporters: <b>{data.get('supporters', 0)}</b>\n"
        f"• Active watches: <b>{data.get('active_watches', 0)}</b>",
        "<b>🌐 Network</b>\n"
        f"• Requests/min: <b>{data.get('requests_per_minute', 0):.1f}</b>\n"
        f"• Cache hit ratio: <b>{data.get('cache_hit_ratio', 0):.0%}</b>\n"
        f"• Active targets: <b>{data.get('active_targets', 0)}</b>\n"
        f"• Slowdown factor: <b>{data.get('slowdown_factor', 1):.2f}</b>\n"
        f"• Circuit breaker: <b>{esc(data.get('circuit_state', 'closed'))}</b>\n"
        f"• Last request: <b>{esc(data.get('last_poll_status', '—'))}</b>",
        "<b>🛰️ Discovery and broadcast</b>\n"
        f"• Last discovery: <b>{esc(data.get('discovery_last_run', '—'))}</b>\n"
        f"• Events today: <b>{data.get('events_today', 0)}</b>\n"
        f"• Broadcasts: <b>{data.get('broadcasts_sent', 0)}</b>\n"
        f"• Queue length: <b>{data.get('queue_length', 0)}</b>",
    ]
    if charts:
        blocks.append(
            "📊 <b>Last 7 days</b>\n"
            f"🔔 <b>Alerts</b>\n{charts['alerts']}\n\n"
            f"🎟️ <b>Watches</b>\n{charts['watches']}\n\n"
            f"👥 <b>Users</b>\n{charts['users']}"
        )
    blocks.append(version_line())
    return _blocks(*blocks)


def admin_only() -> str:
    return "🔒 This command is for the admin only."


def grant_done(telegram_id: int, limit: int) -> str:
    return f"✅ Supporter access granted to <code>{telegram_id}</code> — limit <b>{limit}</b>."


def revoke_done(telegram_id: int, limit: int) -> str:
    return f"✅ Supporter access revoked for <code>{telegram_id}</code> — limit <b>{limit}</b>."


# ------------------------------------------------------------ admin / system
def admin_started() -> str:
    return f"✅ <b>Cinema Radar is running</b> (v{esc(__version__)})."


def admin_limits_applied(users: int, watches: int) -> str:
    if not users:
        return "✅ Watch limits applied (2 free / 10 supporters)."
    return _blocks(
        "✅ Watch limits applied (2 free / 10 supporters).",
        f"<b>{users}</b> users affected,\nand <b>{watches}</b> extra watches removed.",
    )


def admin_unexpected_error(name: str) -> str:
    return f"⚠️ <b>Unexpected error</b>\n<i>{esc(name)}</i>"


REASON_LABELS_EN = {
    "http_403": "({cinema}) rejected the request (403) — protection or block",
    "http_404": "({cinema}) has no page for this branch or date (404)",
    "http_410": "({cinema}) page is gone (410)",
    "http_429": "({cinema}) rate-limited the request (429)",
    "http_5xx": "({cinema}) server returned an error (5xx)",
    "timeout": "Timed out connecting to ({cinema})",
    "network": "Network / TLS / DNS problem",
    "http2": "({cinema}) reset the connection (HTTP/2 stream reset)",
    "parse": "({cinema}) page changed and the bot can't read it",
    "empty": "({cinema}) returned an empty page",
    "circuit": "Circuit breaker open after repeated failures",
    "unknown": "Unknown error",
}


def reason_label(reason: str, provider: str | None = None) -> str:
    template = REASON_LABELS_EN.get(reason, REASON_LABELS_EN["unknown"])
    return template.format(cinema=cinema_name(provider))


def format_place(place: str) -> str:
    """Show a technical place key with the localized cinema name."""

    if place.startswith("vox"):
        return f"({cinema_name('vox')})" + place[3:]
    if place.startswith("renaissance"):
        return f"({cinema_name('renaissance')})" + place[len("renaissance") :]
    if place.startswith("premiere"):
        return f"({cinema_name('premiere')})" + place[len("premiere") :]
    if place.startswith("scene"):
        return f"({cinema_name('scene')})" + place[len("scene") :]
    return place


def admin_upstream_down(
    reason: str,
    place: str,
    last_success: str,
    retry_seconds: int,
    affected: int = 0,
    opened: bool = False,
    provider: str | None = None,
) -> str:
    cinema = cinema_name(provider)
    title = (
        f"🚨 <b>({cinema}) is down</b>" if opened else f"⚠️ <b>Temporary problem with ({cinema})</b>"
    )
    blocks = [
        title,
        f"<b>Reason</b>\n{esc(reason_label(reason, provider))}",
        f"<b>Where</b>\n{esc(place or '—')}",
        f"<b>Last success</b>\n{esc(last_success or '—')}",
    ]
    if affected:
        blocks.append(f"👀 <b>Affected watches</b>\n{affected}")
    if opened:
        blocks.append("🛑 <b>Alerts are paused</b>\nNo alerts from stale data until it recovers.")
        blocks.append(f"🔁 Trying again in {retry_seconds}s.")
    else:
        blocks.append(f"🔁 Retrying in {retry_seconds}s.")
        blocks.append("<i>If this keeps happening, I'll pause alerts and tell you.</i>")
    return _blocks(*blocks)


def admin_upstream_recovered(minutes: int, provider: str | None = None) -> str:
    cinema = cinema_name(provider)
    title = f"✅ <b>({cinema}) is back</b>"
    if minutes > 0:
        title += f" after {minutes} min"
    return _blocks(title, "Data is updating again ✅")


def stale_data_notice(providers: list[tuple[str, int]]) -> str:
    """Name the cinemas whose cached data the current screen had to reuse."""

    if not providers:
        return ""
    names = " and ".join(dict.fromkeys(cinema_name(code) for code, _ in providers))
    oldest = max(minutes for _, minutes in providers)
    unit = "minute" if oldest == 1 else "minutes"
    return (
        f"\n\n⚠️ <i>Data for {names} is stale - last update {oldest} {unit} ago. "
        "We're fetching the latest now.</i>"
    )


def stale_notice(minutes: int, degraded: bool) -> str:
    if minutes <= 0:
        return ""
    if degraded:
        return (
            f"\n\n⚠️ <i>The cinema is unavailable right now. Last update {minutes} min ago — "
            "data may be stale.</i>"
        )
    if minutes >= 10:
        return f"\n\n<i>Last update {minutes} min ago.</i>"
    return ""


def admin_status(data: dict[str, object]) -> str:
    return _blocks(
        f"📡 <b>Connection status</b>\n{DIVIDER}",
        f"• State: <b>{esc(data.get('state', '—'))}</b>\n"
        f"• Last success: {esc(data.get('last_success', '—'))}\n"
        f"• Last error: {esc(data.get('last_error', '—'))}\n"
        f"• Circuit breaker: <b>{esc(data.get('breaker', 'closed'))}</b>",
        f"• Active targets: <b>{data.get('targets', 0)}</b>\n"
        f"• Affected watches: <b>{data.get('affected', 0)}</b>",
    )


def admin_status_multi(data: dict[str, object]) -> str:
    sections = data.get("sections") or []
    blocks = [
        (
            f"🎬 <b>{esc(section.get('cinema', ''))}</b>\n"
            f"• Last update: {esc(section.get('last_success', '—'))}\n"
            f"• Last error: {esc(section.get('last_error', '—'))}\n"
            f"• Events today: <b>{section.get('events', 0)}</b>"
        )
        for section in sections
    ]
    footer = (
        f"• Circuit breaker: <b>{esc(data.get('breaker', 'closed'))}</b>\n"
        f"• Active targets: <b>{data.get('targets', 0)}</b>\n"
        f"• Affected watches: <b>{data.get('affected', 0)}</b>"
    )
    return _blocks(
        f"📡 <b>Connection status</b>\n{DIVIDER}",
        *blocks,
        f"{DIVIDER}\n{footer}",
    )


def _short_error(error: object) -> str:
    """Keep an admin alert readable; raw transport errors can be huge."""

    text = esc(error).strip()
    if len(text) > 280:
        text = text[:277].rstrip() + "…"
    return text


def admin_discovery_branches_failed(error: object) -> str:
    return f"⚠️ <b>Discovery couldn't load branches</b>\n\n<i>{_short_error(error)}</i>"


def admin_discovery_branch_failed(branch: object, error: object) -> str:
    return f"⚠️ <b>Discovery failed at {esc(branch)}</b>\n\n<i>{_short_error(error)}</i>"


# ------------------------------------------------------------------ discovery
def _hall_chip(hall: str | None) -> str:
    """A compact "🎭 IMAX" fragment for the end of an update line."""

    return f"🎭 {esc(hall)}" if hall else ""


def _event_line_text(
    icon: str, name: object, *details: str, multiline: bool = False
) -> str:
    """One scannable update: the movie first, then its facts."""

    parts = [part for part in details if part]
    head = f"{icon} <b>{esc(name)}</b>"
    if multiline:
        facts = "\n".join(parts)
        return f"{head}\n\n{facts}" if facts else head
    meta = " · ".join(parts)
    return f"{head} — {meta}" if meta else head


def discovery_line_upcoming(
    name: object, hall: str | None = None, *, multiline: bool = False
) -> str:
    if multiline:
        return _event_line_text(
            "🏁", name, "🎬 just released", _hall_chip(hall), multiline=True
        )
    return _event_line_text("🏁", name, "just released", _hall_chip(hall))


def discovery_line_new_movie(
    name: object, hall: str | None = None, *, multiline: bool = False
) -> str:
    if multiline:
        return _event_line_text(
            "🆕", name, "🎬 new movie", _hall_chip(hall), multiline=True
        )
    return _event_line_text("🆕", name, "new movie", _hall_chip(hall))


def discovery_line_new_date(
    name: object, date_text: str, hall: str | None = None, *, multiline: bool = False
) -> str:
    if multiline:
        return _event_line_text(
            "📅",
            name,
            f"🎟️ New day on sale: {relative_date(date_text)}",
            _hall_chip(hall),
            multiline=True,
        )
    return _event_line_text(
        "📅", name, "new day on sale", relative_date(date_text), _hall_chip(hall)
    )


def discovery_line_new_format(
    name: object,
    date_text: str,
    formats: list[str],
    previous: list[str] | None = None,
    *,
    multiline: bool = False,
) -> str:
    new = " · ".join(_format_name(key) for key in formats)
    old = " · ".join(_format_name(key) for key in (previous or []))
    if multiline:
        return _event_line_text(
            "🎭",
            name,
            f"✨ New: {new}",
            f"🎟️ Previously: {old}" if old else "",
            f"📅 {relative_date(date_text)}" if date_text else "",
            multiline=True,
        )
    return _event_line_text(
        "🎭",
        name,
        f"New: {new}",
        relative_date(date_text) if date_text else "",
    )


def discovery_line_new_showtimes(
    name: object,
    times: tuple[str, ...],
    hall: str | None = None,
    *,
    date_text: str | None = None,
    multiline: bool = False,
) -> str:
    shown = times[:6]
    formatted = ", ".join(format_time(value) for value in shown)
    if len(times) > len(shown):
        formatted += f", +{_count(len(times) - len(shown), 'more showtime', 'more showtimes')}"
    if multiline:
        return _event_line_text(
            "🕐",
            name,
            f"📅 Screening: {relative_date(date_text)}" if date_text else "",
            f"🕛 {formatted}" if formatted else "",
            _hall_chip(hall),
            multiline=True,
        )
    return _event_line_text(
        "🕐",
        name,
        relative_date(date_text) if date_text else "",
        formatted,
        _hall_chip(hall),
    )


def discovery_line_booking_opened(
    name: object,
    times: tuple[str, ...],
    hall: str | None = None,
    *,
    date_text: str | None = None,
    opened_date: str | None = None,
    multiline: bool = False,
) -> str:
    shown = times[:6]
    formatted = ", ".join(format_time(value) for value in shown)
    if len(times) > len(shown):
        formatted += f", +{_count(len(times) - len(shown), 'more showtime', 'more showtimes')}"
    if multiline:
        return _event_line_text(
            "🎟️",
            name,
            f"📅 Screening: {relative_date(date_text)}" if date_text else "",
            f"🕛 {formatted}" if formatted else "",
            _hall_chip(hall),
            multiline=True,
        )
    return _event_line_text(
        "🎟️",
        name,
        "booking opened",
        relative_date(date_text) if date_text else "",
        formatted,
        _hall_chip(hall),
    )


def discovery_line_booking_reopened(
    name: object,
    times: tuple[str, ...],
    hall: str | None = None,
    *,
    date_text: str | None = None,
    opened_date: str | None = None,
    multiline: bool = False,
) -> str:
    shown = times[:6]
    formatted = ", ".join(format_time(value) for value in shown)
    if len(times) > len(shown):
        formatted += f", +{_count(len(times) - len(shown), 'more showtime', 'more showtimes')}"
    if multiline:
        return _event_line_text(
            "🪑",
            name,
            f"📅 Screening: {relative_date(date_text)}" if date_text else "",
            f"🕛 {formatted}" if formatted else "",
            _hall_chip(hall),
            multiline=True,
        )
    return _event_line_text(
        "🪑",
        name,
        "seats came back",
        relative_date(date_text) if date_text else "",
        formatted,
        _hall_chip(hall),
    )


# ---------------------------------------------------------------------- errors
def error_expired() -> str:
    return _blocks(
        "⌛ <b>This screen is out of date</b>",
        "The show changed or the page expired.\nTap /start and begin again.",
    )


def error_generic() -> str:
    return _blocks(
        "😅 <b>A small hiccup</b>",
        "Please try again in a moment 🙏",
    )


def rate_limited() -> str:
    return "Give it a moment between steps 🙏"


def cancelled() -> str:
    return _blocks(
        "Cancelled ✅",
        "To go back to the menu, tap /start.",
    )


def delete_me_confirm() -> str:
    return _blocks(
        f"🗑️ <b>Are you sure?</b>\n{DIVIDER}",
        "I'll delete everything:\nyour watches, alerts, feedback and support proofs.",
        "This can't be undone.",
    )


def delete_me_done() -> str:
    return _blocks(
        "✅ <b>All your data is deleted</b>",
        "You can come back anytime with /start.",
    )


def setting_saved() -> str:
    return "Saved ✅"


def admin_usage(command: str) -> str:
    return f"Usage: <code>/{esc(command)} &lt;telegram_id&gt;</code>"


def imax_override_usage() -> str:
    return (
        "Usage: <code>/imax &lt;movie_id&gt; &lt;status&gt;</code>\n"
        "Statuses: FULL_70MM, PARTIAL_70MM, CERTIFIED_DIGITAL, PARTIAL_DIGITAL, UNKNOWN"
    )


def imax_override_done(movie_id: str, status: str, updated: int) -> str:
    return (
        f"IMAX status for <code>{esc(movie_id)}</code> set to <b>{esc(status)}</b> "
        f"— {_count(updated, 'watch', 'watches')} updated."
    )


def user_not_found() -> str:
    return "That user doesn't exist."
