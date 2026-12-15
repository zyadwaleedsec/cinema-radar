"""Admin and system-notice copy."""

from __future__ import annotations

from i18n.base import esc
from ui.theme import DIVIDER
from version import __version__

from .common import (
    _blocks,
    _stack,
    cinema_name,
)
from .start import version_line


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
    return _blocks(
        f"📡 <b>Connection status</b>\n{DIVIDER}",
        _stack(
            f"• Last update: {esc(data.get('last_success', '—'))}",
            f"• Last error: {esc(data.get('last_error', '—'))}",
            f"• Circuit breaker: <b>{esc(data.get('breaker', 'closed'))}</b>",
            f"• Active targets: <b>{data.get('targets', 0)}</b>",
            f"• Affected watches: <b>{data.get('affected', 0)}</b>",
        ),
    )
