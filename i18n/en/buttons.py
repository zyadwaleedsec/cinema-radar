"""Buttons, keyboard labels and command menus."""

from __future__ import annotations

from .common import _count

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


BTN_DELETE_MY_DATA = "🧹 Erase my data"


BTN_COPY_PHONE = "☎️ Copy number"


BTN_MANAGE_WATCH = "🛠️ Manage watch"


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
