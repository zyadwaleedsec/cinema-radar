"""Settings, support/donation and feedback copy."""

from __future__ import annotations

from i18n.base import esc
from ui.theme import DIVIDER

from .common import (
    _blocks,
    _count,
    _stack,
)
from .start import version_line


# ------------------------------------------------------------------- settings
def settings_text(language: str | None = None) -> str:
    return _blocks(
        f"⚙️ <b>Settings</b>\n{DIVIDER}",
        _stack(
            "🔔 Alerts are only for watches you create.",
            f"🗣️ Language: {'العربية' if (language or 'en') == 'ar' else 'English'}",
        ),
        version_line(),
    )


def feature_removed() -> str:
    return (
        "This feature was removed. "
        "You now get alerts only for watches you create."
    )


# -------------------------------------------------------------------- support
def support_text(
    limit: int = 10,
    min_amount: int = 50,
    is_supporter: bool = False,
    current_limit: int = 2,
) -> str:
    if is_supporter:
        status = _blocks(
            "You already support the project 💛",
            f"Your limit is <b>{_count(current_limit, 'watch', 'watches')}</b>.",
            "You can support again anytime.",
        )
    else:
        status = _blocks(
            "Cinema Radar is free 🍿",
            "Everyone gets <b>2 watches</b> to start.",
        )
    return _blocks(
        f"💛 <b>Support the project</b>\n{DIVIDER}",
        status,
        _blocks(
            f"Optional. From <b>{min_amount} EGP</b> each time.",
            f"Your limit becomes <b>{_count(limit, 'watch', 'watches')}</b> for good.",
            "Not a subscription. Zero pressure 🙌",
        ),
        _blocks(
            "Pay with Vodafone Cash or InstaPay.",
            "Then send the screenshot or transaction ID.",
            "The admin checks and approves.",
        ),
        "How would you like to support?",
    )


def support_manual_text(method: str, account: str, min_amount: int = 50, limit: int = 10) -> str:
    name = "Vodafone Cash" if method == "vodafone_cash" else "InstaPay"
    target = "Vodafone Cash number" if method == "vodafone_cash" else "InstaPay account"
    return _blocks(
        f"💛 <b>Support via {name}</b>\n{DIVIDER}",
        _blocks(
            f"Send to this {target}:",
            f"<code>{esc(account)}</code>",
        ),
        f"Minimum <b>{min_amount} EGP</b>. Not a subscription.",
        _blocks(
            "After paying, tap <b>✅ I paid</b>.",
            "Then send the screenshot or transaction ID.",
            f"The admin reviews it. Once approved, your limit becomes "
            f"<b>{_count(limit, 'watch', 'watches')}</b>.",
        ),
        "⚠️ <i>Transfers aren't activated automatically.</i>",
    )


def support_ask_amount(min_amount: int = 50) -> str:
    return _blocks(
        f"💰 <b>How much did you send?</b>\n{DIVIDER}",
        f"Minimum <b>{min_amount} EGP</b>.",
        "Pick an amount below, or type it (example: 75).",
    )


def support_amount_invalid() -> str:
    return "A number, please. Example: 50 🙏"


def support_custom_amount_prompt() -> str:
    return _blocks(
        "✍️ <b>Type the amount</b>",
        "Just the number (example: 75) 💰",
    )


def support_below_minimum_warning() -> str:
    return "⚠️ Below the minimum. It goes to the admin, who decides."


def support_ask_proof(method: str) -> str:
    name = "Vodafone Cash" if method == "vodafone_cash" else "InstaPay"
    return _blocks(
        f"📸 <b>{name} transfer proof</b>\n{DIVIDER}",
        _blocks(
            "Send the screenshot or the transaction ID.",
            "A file is fine too.",
        ),
        "Rather stop? Tap <b>Cancel</b>.",
    )


def support_proof_received() -> str:
    return _blocks(
        f"✅ <b>Proof received</b>\n{DIVIDER}",
        "It's with the admin.\nYou'll hear as soon as it's checked 🙌",
    )


def support_approved(amount: float | None = None, limit: int = 10) -> str:
    amount_text = f" ({amount:g} EGP)" if amount else ""
    return _blocks(
        f"✅ <b>Support confirmed{amount_text}</b>\n{DIVIDER}",
        f"Thank you 💛\nYour limit is now <b>{_count(limit, 'watch', 'watches')}</b> — enjoy 🍿",
    )


def support_rejected() -> str:
    return _blocks(
        f"❌ <b>The proof isn't clear</b>\n{DIVIDER}",
        "The transfer isn't complete, or the screenshot is hard to read.",
        "Send it again from <b>Support the project</b>.",
    )


def support_already_handled() -> str:
    return "This was already reviewed ✅"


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
        f"✍️ <b>Send feedback</b>\n{DIVIDER}",
        _blocks(
            "Pick a type first.",
            "Then write the details in one message.",
        ),
        _blocks(
            "Every message reaches the admin.",
            "It helps the bot grow 💛",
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
        "Write it in one message.",
    )


def feedback_thanks() -> str:
    return _blocks(
        f"✅ <b>Got it</b>\n{DIVIDER}",
        "Thanks for helping the bot grow 💛\nYour opinion matters.",
    )


def feedback_too_soon() -> str:
    return "We just heard from you 🙏 Try again in an hour."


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
