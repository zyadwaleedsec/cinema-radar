"""Add-watch wizard copy, showtime pickers and created-watch cards."""

from __future__ import annotations

from i18n.base import esc
from imax import (
    CERTIFIED_DIGITAL,
    FULL_70MM,
    PARTIAL_70MM,
    PARTIAL_DIGITAL,
    UNKNOWN,
)
from models import (
    AVAILABLE,
    NOT_AVAILABLE,
    SOLD_OUT,
)
from ui.theme import DIVIDER

from .alerts import session_button_label
from .buttons import (
    _branches,
    follow_branch_label,
)
from .common import (
    _blocks,
    _count,
    _seats,
    _session_state,
    _showtimes,
    _stack,
    branch_scope_label,
    format_time,
    relative_date,
)
from .start import step_header


# ------------------------------------------------------------------ add watch
def choose_cinema() -> str:
    return _blocks(
        f"🎬 <b>Choose a cinema</b>\n{DIVIDER}",
        "Where shall we start? 👀",
        _blocks(
            "🏢 <b>A VOX branch</b>",
            "Pick the one that suits you.",
        ),
        _blocks(
            "🏙️ <b>The Cairo branches</b>",
            "Almaza + Mall of Egypt.",
        ),
        _blocks(
            "🌍 <b>All VOX branches</b>",
            "Eyes on everything.",
        ),
        "Pick one below.",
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
    scope: str | None = None,
) -> str:
    return _blocks(
        f"🎬 <b>{esc(movie)}</b> · 📅 {relative_date(date)}\n{DIVIDER}",
        f"{window_label(window, morning_end_hour)}\n"
        f"{_count(branch_count, 'branch', 'branches')}",
        f"Every show in this window across {branch_scope_label(scope)}.",
        "A new show or a sold-out one becoming bookable — you'll hear from me.",
        "All good? Confirm below.",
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
        "A new show in this window — and I'll message you.",
    )


def confirm_follow_all(
    movie: str,
    branches: int,
    cinemas: int,
    supports_seats: bool = True,
    scope: str | None = None,
) -> str:
    lines = [
        f"🎬 <b>Follow this movie in {branch_scope_label(scope)}</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n🌍 {_branches(branches)}",
        "🔔 I'll message you on any change:\n"
        "• a new show appears\n"
        "• a new day opens\n"
        "• booking opens\n"
        "• a sold-out show becomes bookable again",
    ]
    if not supports_seats:
        lines.append(
            "ℹ️ No seat data for these shows.\n"
            "Alerts cover showtimes and booking only."
        )
    else:
        lines.append("ℹ️ No live seat count is promised — only availability changes.")
    lines.append("All good? Confirm below.")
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
        f"Every show across {branch_scope_label(scope)}.",
        "Anything changes — you'll hear from me.",
        "Change the alert or stop it from <b>🎟️ My watches</b>.",
    )


def no_showtimes_window(movie: str, date: str, scope: str | None = None) -> str:
    return _blocks(
        f"🍿 <b>No shows</b>\n{DIVIDER}",
        f"Nothing for «<b>{esc(movie)}</b>» on {relative_date(date)} in {branch_scope_label(scope)}.",
        "Try another day or window.",
    )


def choose_branch() -> str:
    return _blocks(
        step_header(1, 4, "Branch"),
        "🏢 <b>Pick a branch</b>",
        "The one nearby, or the one you love. 😄",
        "Or use <b>🏙️ Cairo branches only</b> / <b>🌍 All VOX branches</b> below.",
    )


def choose_date(branch: str) -> str:
    return _blocks(
        step_header(2, 4, branch),
        "📅 <b>Pick a date</b>",
        "The day that works for you.",
        "Not listed yet? Tap 🆕 <b>Watch a new day open</b>.",
    )


def choose_movie_new_day(branch: str) -> str:
    return _blocks(
        step_header(3, 4, "New day"),
        "🆕 <b>Pick a movie</b>",
        f"I'll watch for the first new bookable day at <b>{esc(branch)}</b>.",
        "Can't find it? Tap <b>🔎 Search by name</b>.",
    )


def choose_movie(branch: str, date: str) -> str:
    path = f"{branch} › {relative_date(date)}"
    return _blocks(
        step_header(3, 4, path),
        "🎞️ <b>Pick a movie</b>",
        "The one you're in the mood for. 🍿",
        "Can't find it? Tap <b>🔎 Search by name</b>.",
    )


def search_choose_branch(query: str = "") -> str:
    head = step_header(2, 4, "Search")
    if query:
        return _blocks(
            head,
            f"🔎 <b>Searching for “{esc(query)}”</b>",
            "Pick a branch first. I'll do the digging. 🕵️",
        )
    return _blocks(
        head,
        "🔎 <b>Movie search</b>",
        "Pick a branch first. I'll do the digging. 🕵️",
    )


def search_prompt(branch: str, date: str) -> str:
    path = f"{branch} › {relative_date(date)}"
    return _blocks(
        step_header(3, 4, path),
        "🔎 <b>Type the movie name</b>",
        "Arabic or English. However you like. ✍️",
        "A few letters are enough.",
    )


def search_too_short() -> str:
    return "Two letters or more, please 🔎"


def search_results(query: str, count: int, total: int) -> str:
    return _blocks(
        f"🔎 <b>Search results</b>\n{DIVIDER}",
        f"“<b>{esc(query)}</b>” — {count} of {_count(total, 'movie')}.",
        "Pick the one you want. 🍿",
    )


def search_no_results(query: str, suggestions: list[str] | None = None) -> str:
    lines = [
        f"🍿 <b>No results</b>\n{DIVIDER}",
        f"Nothing close to “<b>{esc(query)}</b>” on that date.",
    ]
    if suggestions:
        lines.append("Did you mean one of these? 👇")
    else:
        lines.append("Try part of the name, the English title, or browse all movies.")
    return _blocks(*lines)


def choose_showtime(movie: str, date: str, extra: str = "") -> str:
    path = f"{relative_date(date)} › {movie}"
    lines = [step_header(4, 4, path)]
    if extra:
        lines.append(extra)
    lines += [
        "🎟️ <b>Pick a showtime</b>",
        "🟢 Available · 🔴 Sold out · ⚪ Not on sale yet",
        "One show, or a whole group below.",
    ]
    return _blocks(*lines)


def format_filtered(value: str | None) -> str:
    if value is None:
        return "Showing all formats 🎭"
    return f"Showing {esc(value)} only 🎭"


def format_not_found() -> str:
    return "That format isn't on this day. Try another one."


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
    supports_seats: bool = True,
) -> str:
    if not supports_seats:
        note = "I'll watch this show and message you when anything changes."
    else:
        if status == SOLD_OUT:
            note = "Sold out right now.\nI'll message you the moment it becomes bookable again."
        elif status == NOT_AVAILABLE:
            note = "I'll message you as soon as booking opens."
        elif status == AVAILABLE:
            note = "Available now.\nBook whenever you're ready — I'll keep watching too."
        else:
            note = "I'll watch this show and message you when anything changes."
    return _blocks(
        f"🎬 <b>Review your watch</b>\n{DIVIDER}",
        _stack(
            f"<b>{esc(movie)}</b>",
            f"{esc(branch)}",
            f"{relative_date(date)} · {format_time(time)} · {esc(hall)}",
        ),
        note,
        "All good? Confirm below.",
    )


def no_data() -> str:
    return _blocks(
        f"⏳ <b>Still fetching</b>\n{DIVIDER}",
        "The cinema isn't answering.\nGive it a minute 🙏",
    )


def loading_branches() -> str:
    return _blocks(
        f"⏳ <b>Loading branches</b>\n{DIVIDER}",
        "One moment. Setting the stage ☕",
    )


def loading_showtimes() -> str:
    return _blocks(
        f"⏳ <b>Loading shows</b>\n{DIVIDER}",
        "Checking what's new. A few seconds ☕",
    )


def window_movie_prompt(scope: str | None = None) -> str:
    return _blocks(
        f"🔎 <b>Type the movie name</b>\n{DIVIDER}",
        f"Across {branch_scope_label(scope)}. Arabic or English. ✍️",
    )


def choose_date_all_cinemas(scope: str | None = None) -> str:
    return _blocks(
        f"📅 <b>Pick a day</b>\n{DIVIDER}",
        f"Across {branch_scope_label(scope)}. 🗓️",
    )


def no_dates() -> str:
    return _blocks(
        f"📅 <b>No dates yet</b>\n{DIVIDER}",
        "This branch hasn't opened any days.",
        "Try another branch, or wait — I'll let you know.",
    )


def no_movies() -> str:
    return _blocks(
        f"🎬 <b>Booking isn't open yet</b>\n{DIVIDER}",
        "No movies on that date yet.",
        "Try another day. New shows land here first.",
    )


def no_showtimes() -> str:
    return _blocks(
        f"🎟️ <b>No showtimes</b>\n{DIVIDER}",
        "Booking isn't open for this movie yet.",
        "Try another movie or day.",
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
        lines.append("<i>No synopsis yet.</i>")
    return _blocks(*lines)


def confirm_movie_watch(
    branch: str,
    date: str,
    movie: str,
    count: int,
    statuses: list[str] | None = None,
    hall: str | None = None,
    supports_seats: bool = True,
) -> str:
    states = statuses or []
    if not supports_seats:
        note = "I'll watch every show that day and tell you when a new one appears."
    else:
        if states and all(state == "AVAILABLE" for state in states):
            note = "All shows are available now.\nI'll keep watching for booking and availability changes."
        elif states and all(state == "SOLD_OUT" for state in states):
            note = "All sold out right now.\nI'll message you the moment they become bookable again."
        else:
            note = "I'll watch every show that day.\nBooking opens or a show becomes bookable again — you'll hear from me."
    ticket = f"🎟️ Every showtime ({_count(count, 'showtime')})"
    if hall:
        ticket = f"🎭 {esc(hall)} — every showtime ({_count(count, 'showtime')})"
    return _blocks(
        f"🎬 <b>Review your day watch</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}\n{relative_date(date)}\n{ticket}",
        note,
        "All good? Confirm below.",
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
        "A booking opens or a seat returns —\nyou'll hear from me."
        if supports_seats
        else "A new show appears —\nyou'll hear from me."
    )
    return _blocks(
        f"✅ <b>Watch active</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n"
        f"{esc(branch)}\n"
        f"{relative_date(date)}{format_text}\n"
        f"🎟️ Every showtime ({_count(count, 'showtime')})",
        note,
        "Set the alert in <b>⚙️ Alert settings</b>.",
    )


def watch_created(branch: str, date: str, movie: str, time: str, hall: str) -> str:
    return _blocks(
        f"✅ <b>Watch active</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n"
        f"{esc(branch)}\n"
        f"{relative_date(date)} · {format_time(time)}\n"
        f"{esc(hall)}",
        "Anything changes — you'll hear from me.",
        "Set the alert in <b>⚙️ Alert settings</b>.",
    )


def confirm_all_dates(
    branch: str,
    movie: str,
    count: int,
    hall: str | None = None,
    supports_seats: bool = True,
) -> str:
    format_text = f"\n🎭 {esc(hall)}" if hall else ""
    note = (
        "Every day this movie plays.\n"
        "A new date or a sold-out show becoming bookable — you'll hear from me."
        if supports_seats
        else "Every day this movie plays.\nAnd every new date that opens."
    )
    return _blocks(
        f"🎬 <b>Review your every-date watch</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n"
        f"{esc(branch)}{format_text}\n"
        f"Every date open now ({_count(count, 'day')})",
        note,
        "All good? Confirm below.",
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
        "A new date or freed seats —\nyou'll hear from me."
        if supports_seats
        else "A new date opens —\nyou'll hear from me."
    )
    return _blocks(
        f"✅ <b>Watch active</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n"
        f"{esc(branch)}{format_text}\n"
        f"Every available date ({_count(count, 'day')})",
        note,
        "Set the alert in <b>⚙️ Alert settings</b>.",
    )


def confirm_new_day(branch: str, movie: str) -> str:
    return _blocks(
        f"🆕 <b>Review your new-day watch</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}",
        "The first new bookable day for this movie at this branch.",
        "No seat alerts. Just the new day.",
        "All good? Confirm below.",
    )


def watch_created_new_day(branch: str, movie: str) -> str:
    return _blocks(
        f"✅ <b>New-day watch active</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}",
        "A new day opens for booking —\nyou'll hear from me.",
        "No expiry. It runs until you stop it.",
    )


def watch_converted_new_day(branch: str, movie: str) -> str:
    return _blocks(
        f"✅ <b>Switched to a new-day watch</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}",
        "A new day opens for booking —\nyou'll hear from me.",
        "No expiry. It runs until you stop it.",
    )


def _watching_promise(scope: str, supports_seats: bool) -> str:
    """The "we keep watching" line that closes every availability block."""

    if scope == "movie_all_dates":
        promise = "I'll keep an eye on every available date."
        if not supports_seats:
            promise += "\nNew shows and dates will reach you."
        else:
            promise += "\nA new date, a booking opening or a sold-out show becoming bookable will reach you."
    elif scope == "movie":
        promise = "I'll keep an eye on this movie that day."
        if not supports_seats:
            promise += "\nA new show will reach you."
        else:
            promise += "\nA new show, a booking opening or a sold-out show becoming bookable will reach you."
    else:
        promise = "I'll keep an eye on this show."
        if not supports_seats:
            promise += "\nAnything changes — you'll hear from me."
        else:
            promise += "\nA booking opening or the show becoming bookable again will reach you."
    return promise


def _availability_header(date: str = "") -> str:
    header = "📊 <b>Available right now</b>"
    return f"{header}\n📅 {relative_date(date)}" if date else header


def _availability_session_line(
    time: str, hall: str, state: str, count: int | None
) -> str:
    return (
        f"🕐 {format_time(time)} · {esc(hall)} — "
        f"{_session_state(state, count)}"
    )


def availability_now(
    sessions: list[tuple[str, str, str, int | None]],
    status: str = "",
    seats: int | None = None,
    scope: str = "showtime",
    supports_seats: bool = True,
    date: str = "",
) -> str:
    """Current seat availability plus a promise to keep watching.

    ``sessions`` is ``(time, hall, status, seats)`` per screening.  It is
    appended to the "watch created" card so a new watch never feels like a
    blind subscription: the user sees what is bookable right now and is told
    that the watcher keeps running for new shows.  ``date`` adds the day line
    for screens that are not already tied to one visible date.
    """

    session_lines: list[str] = []
    if sessions:
        for time, hall, state, count in sessions[:6]:
            session_lines.append(
                _availability_session_line(time, hall, state, count)
            )
        if len(sessions) > 6:
            session_lines.append(f"…and {_showtimes(len(sessions) - 6)} more")
    elif status:
        session_lines.append(_session_state(status, seats))
    else:
        session_lines.append("I couldn't read the current availability.")
    return _blocks(
        _availability_header(date),
        _stack(*session_lines),
        _watching_promise(scope, supports_seats),
    )


def availability_grouped(
    groups: list[tuple[str, list[tuple[str, str, str, int | None]]]],
    date: str = "",
    scope: str = "movie_all_dates",
    supports_seats: bool = True,
) -> str:
    """Availability for several branches on one day.

    ``groups`` is ``(branch label, sessions)`` in display order.  Only six
    branches and three sessions per branch are written to the card; every
    bookable session still gets a button, so the missing text never hides a
    usable link.
    """

    lines: list[str] = []
    shown = 0
    omitted = 0
    for branch, sessions in groups:
        if not sessions:
            continue
        if shown >= 6:
            omitted += 1
            continue
        lines.append(f"🏢 <b>{esc(branch)}</b>")
        for time, hall, state, count in sessions[:3]:
            lines.append(
                _availability_session_line(time, hall, state, count)
            )
        if len(sessions) > 3:
            lines.append(f"…and {_showtimes(len(sessions) - 3)} more")
        shown += 1
    if omitted:
        lines.append(f"…and {_branches(omitted)} more")
    if not lines:
        lines.append("No shows are available on that day.")
    return _blocks(
        _availability_header(date),
        _stack(*lines),
        _watching_promise(scope, supports_seats),
    )


def availability_empty(date: str = "") -> str:
    when = relative_date(date) if date else "right now"
    return _blocks(
        _availability_header(date),
        f"No shows are available {when}.",
        "The watch keeps running; a new show or a booking opening will reach you.",
    )


def availability_unavailable(date: str = "") -> str:
    when = relative_date(date) if date else "right now"
    return _blocks(
        _availability_header(date),
        f"I couldn't read the availability {when}.",
        "The watch keeps running, and I won't send a status I'm not sure about.",
    )


def branch_session_button_label(
    branch: str, time: str, hall: str | None = None
) -> str:
    """A per-session button label that still names the branch."""

    session = session_button_label(time, hall)
    name = str(branch or "").strip()
    label = f"{name} · {session}" if name else session
    return label if len(label) <= 64 else label[:63] + "…"


def all_dates_unavailable() -> str:
    return _blocks(
        f"📅 <b>No dates yet</b>\n{DIVIDER}",
        "This branch hasn't opened any days.",
        "Try one date, or wait for booking to open.",
    )


def watch_limit_reached(
    limit: int,
    supporter_limit: int = 10,
    min_amount: int = 50,
    is_supporter: bool = False,
) -> str:
    if is_supporter:
        return _blocks(
            f"⚠️ <b>That's the maximum</b>\n{DIVIDER}",
            f"You have <b>{_count(limit, 'watch', 'watches')}</b>.",
            "Remove one from <b>My watches</b> to add another.",
        )
    return _blocks(
        f"⚠️ <b>Free limit reached</b>\n{DIVIDER}",
        f"<b>{_count(limit, 'watch', 'watches')}</b> is the free limit.",
        f"Support the project once, from <b>{min_amount} EGP</b>,\n"
        f"and the limit becomes <b>{_count(supporter_limit, 'watch', 'watches')}</b>.",
        "Or remove an old watch from <b>My watches</b>.",
    )


def watches_trimmed(removed: int, limit: int) -> str:
    return _blocks(
        f"✂️ <b>Watches trimmed</b>\n{DIVIDER}",
        f"I removed {removed} watch{'es' if removed != 1 else ''} "
        f"to match your new limit: <b>{_count(limit, 'watch', 'watches')}</b>.",
        "The nearest dates stayed with you.",
        "Add more via <b>Support the project</b>.",
    )


def duplicate_watch() -> str:
    return _blocks(
        f"👌 <b>You already have this one</b>\n{DIVIDER}",
        "No need to repeat it.\nI'll message you when something changes 🔔",
    )
