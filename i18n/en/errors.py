"""Errors, rate limits and small confirmation messages."""

from __future__ import annotations

from i18n.base import esc
from ui.theme import DIVIDER

from .common import (
    _blocks,
    _count,
)


# ---------------------------------------------------------------------- errors
def error_expired() -> str:
    return _blocks(
        "⌛ <b>This screen is out of date</b>",
        "The show changed or the page expired.",
        "Tap /start to begin again.",
    )


def error_generic() -> str:
    return _blocks(
        "😅 <b>A small hiccup</b>",
        "Try again in a moment 🙏",
    )


def rate_limited() -> str:
    return "Easy there. One step at a time 🙏"


def cancelled() -> str:
    return _blocks(
        "Cancelled ✅",
        "Back to the menu: /start.",
    )


def delete_me_confirm() -> str:
    return _blocks(
        f"🗑️ <b>Are you sure?</b>\n{DIVIDER}",
        "I'll delete everything:\nwatches, alerts, feedback, and support proofs.",
        "There's no undo.",
    )


def delete_me_done() -> str:
    return _blocks(
        "✅ <b>All your data is deleted</b>",
        "Come back anytime with /start.",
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
