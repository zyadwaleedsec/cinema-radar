"""Start, language picker, onboarding and consent screens."""

from __future__ import annotations

from i18n.base import esc
from ui.theme import (
    DIVIDER,
    progress,
)
from version import __version__

from .common import (
    NAME,
    _blocks,
    _count,
    _stack,
    format_time,
    relative_date,
)
from .watches import seat_data_summary


# ----------------------------------------------------------------------- start
def dashboard(
    name: str = "",
    active_watches: int = 0,
    next_watch: str | None = None,
    limit: int | None = None,
) -> str:
    who = f", {esc(name)}" if name else ""
    if active_watches:
        status = f"<b>{active_watches}</b> watching for you ⏰"
    else:
        status = "No watches yet.\nLet's add the first one 🍿"
    if limit and active_watches >= limit:
        status += f"\n<i>That's the limit for now: {_count(limit, 'watch', 'watches')}.</i>"
    return _blocks(
        f"🎬 <b>Cinema Radar</b>\n{DIVIDER}",
        "<i>Your quiet eye on VOX.</i>",
        _stack(f"Welcome{who} 👋", status),
        next_watch or "",
        "👇 Pick a step. We'll do the waiting.",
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
        "<i>Your quiet eye on VOX.</i>",
        _blocks(
            "👀 I watch the listings.",
            "You hear first. The good seats stay yours.",
        ),
        _blocks(
            "<b>Three small steps</b>",
            "1 · Pick a branch.",
            "2 · Pick a movie and a show.",
            "3 · Choose your alert.",
        ),
        "🎟️ No booking. No payment. Just a heads-up.",
        "😎 In a hurry? Skip ahead.",
    )


def onboard_safety() -> str:
    return _blocks(
        f"🙏 <b>Before we start</b>\n{DIVIDER}",
        _stack(
            "✅ Free. I only send the booking link.",
            "🙅 I never book or pay for you.",
            "🔒 I never ask for your name, phone, or card.",
            "⚠️ Unofficial. Not affiliated with any cinema.",
        ),
        "📄 Details: /privacy\n🗑️ Erase your data: /delete_me",
    )


def onboard_progress(step: int) -> str:
    return f"<i>{progress(step + 1, 3)}</i>"


def help_text() -> str:
    return _blocks(
        f"🎬 <b>How Cinema Radar works</b>\n{DIVIDER}",
        _blocks(
            "<b>1 · Add a watch</b>",
            "Pick a branch, a day, a movie, a show.",
            "Or watch every show that day, or every date.",
        ),
        _blocks(
            "<b>2 · Wait for the alert</b>",
            "Booking opens or a seat comes back —",
            "I send you the link.",
        ),
        _blocks(
            "<b>3 · Stay in control</b>",
            "Open <b>🎟️ My watches</b> to change the alert,",
            "snooze an hour, or remove it.",
        ),
        _blocks(
            "<b>Seat data</b>",
            seat_data_summary(),
            "If a cinema doesn't publish seats,",
            "I won't promise what I can't see.",
        ),
        _blocks(
            "<b>Can't find a movie?</b>",
            "Tap <b>🔎 Search by name</b> and type part of the title,",
            "in Arabic or English.",
        ),
        _blocks(
            "<b>Commands</b>",
            "/start · Main menu",
            "/add · Add a watch",
            "/search · Find a movie",
            "/watches · My watches",
            "/settings · Settings",
            "/help · Help",
            "/privacy · Privacy",
            "/delete_me · Delete my data",
            "/cancel · Cancel the current step",
        ),
        "⚠️ <i>Unofficial and not affiliated with VOX.\n"
        "Data can be late or wrong.\n"
        "Booking happens on the VOX site.</i>",
        version_line(),
    )


def privacy_text() -> str:
    text = (
        f"🔐 <b>Privacy, in short</b>\n{DIVIDER}\n\n"
        "I know you by your Telegram ID.\n"
        "That's it. No name, no email.\n\n"
        "<b>What I keep</b>\n"
        "• Your language and settings.\n"
        "• Your watches: branch, date, movie, show.\n"
        "• If you supported: method, amount, note, proof.\n"
        "• If you send feedback: the text and username, if any.\n\n"
        "<b>What I never ask for</b>\n"
        "• Card or bank details.\n"
        "• Your phone number or email.\n\n"
        "If you type any of those in a note,\n"
        "they're stored exactly as you wrote them.\n\n"
        "<b>Who sees it?</b>\n"
        "The admin only — to reply and check support.\n"
        "Never sold. Never shared.\n\n"
        "<b>Deleting your data</b>\n"
        "/delete_me erases everything in the bot's database.\n"
        "Messages already in Telegram stay in the chat.\n\n"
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
        "Before we start, I need your clear consent.\n"
        "Say no and nothing is stored.\n\n"
        "<b>What I keep</b>\n"
        "• Your Telegram ID — no name or email.\n"
        "• Your language and alert settings.\n"
        "• The watches you add:\n"
        "  cinema, branch, date, movie, show.\n"
        "• Feedback: the text and username, if any.\n"
        "• Support: method, amount, note, proof image.\n\n"
        "<b>Why</b>\n"
        "To send booking and seat alerts,\n"
        "reply to feedback, and verify support.\n\n"
        "<b>What I never ask for</b>\n"
        "Card or bank details.\n"
        "Your phone number or email.\n\n"
        "<b>Keeping it, deleting it</b>\n"
        "Data stays while your account is active.\n"
        "Erase it anytime with /delete_me.\n"
        "Full details: /privacy.\n\n"
        f"<b>Contact:</b> zyad.waleed.sec@gmail.com\n\n"
        f"{tmdb_attribution()}"
    )
    return text


def consent_declined() -> str:
    return _blocks(
        "Understood. Nothing was stored ✅",
        "Without consent I can't send alerts.",
        "Changed your mind? The button is below.",
    )
