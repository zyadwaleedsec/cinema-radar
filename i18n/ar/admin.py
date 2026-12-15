"""Admin and system-notice copy."""

from __future__ import annotations

from i18n.base import esc
from ui.theme import DIVIDER
from version import __version__

from .common import (
    _blocks,
    _ltr,
    _plural,
    _rtl,
    _stack,
    _watches,
    cinema_name,
)
from .start import version_line


# ---------------------------------------------------------------------- admin
def admin_text(data: dict[str, object], charts: dict[str, str] | None = None) -> str:
    blocks = [
        f"🛠️ <b>لوحة الأدمن</b>\n{DIVIDER}",
        "<b>👥 الناس</b>\n"
        f"• مستخدمين نشطين: <b>{data.get('active_users', 0)}</b>\n"
        f"• داعمين: <b>{data.get('supporters', 0)}</b>\n"
        f"• مراقبات نشطة: <b>{data.get('active_watches', 0)}</b>",
        "<b>🌐 الشبكة</b>\n"
        f"• طلبات/دقيقة: <b>{data.get('requests_per_minute', 0):.1f}</b>\n"
        f"• نسبة الكاش: <b>{data.get('cache_hit_ratio', 0):.0%}</b>\n"
        f"• أهداف نشطة: <b>{data.get('active_targets', 0)}</b>\n"
        f"• معامل التباطؤ: <b>{data.get('slowdown_factor', 1):.2f}</b>\n"
        f"• قاطع الدائرة: <b>{esc(data.get('circuit_state', 'closed'))}</b>\n"
        f"• آخر طلب: <b>{esc(data.get('last_poll_status', '—'))}</b>",
    ]
    if charts:
        blocks.append(
            "📊 <b>آخر 7 أيام</b>\n"
            f"🔔 <b>التنبيهات</b>\n{charts['alerts']}\n\n"
            f"🎟️ <b>المراقبات</b>\n{charts['watches']}\n\n"
            f"👥 <b>المستخدمين</b>\n{charts['users']}"
        )
    blocks.append(version_line())
    return _blocks(*blocks)


def admin_only() -> str:
    return "🔒 الأمر ده للأدمن بس."


def grant_done(telegram_id: int, limit: int) -> str:
    return f"✅ اتفتح الدعم للمستخدم <code>{telegram_id}</code> — الحد <b>{limit}</b>."


def revoke_done(telegram_id: int, limit: int) -> str:
    return f"✅ اتلغى الدعم للمستخدم <code>{telegram_id}</code> — الحد <b>{limit}</b>."


# ------------------------------------------------------------ admin / system
def admin_started() -> str:
    return f"✅ <b>سينما رادار شغالة</b> (v{esc(__version__)})."


def admin_limits_applied(users: int, watches: int) -> str:
    if not users:
        return "✅ حدود المراقبات اتظبطت (2 مجاني / 10 للداعمين)."
    return _blocks(
        "✅ حدود المراقبات اتظبطت (2 مجاني / 10 للداعمين).",
        f"اتأثر <b>{users}</b> مستخدم،\nواتشال <b>{_watches(watches)}</b> زيادة.",
    )


def admin_unexpected_error(name: str) -> str:
    return f"⚠️ <b>خطأ غير متوقع</b>\n<i>{esc(name)}</i>"


REASON_LABELS_AR = {
    "http_403": "({cinema}) رافض الطلب (403) — حماية أو بلوك",
    "http_404": "({cinema}) مش لاقي الصفحة (404) — الفرع أو اليوم مش متاح",
    "http_410": "({cinema}) الصفحة اتشالت (410)",
    "http_429": "({cinema}) محدّد الطلبات (429) — rate limit",
    "http_5xx": "سيرفر ({cinema}) بيرجع خطأ (5xx)",
    "timeout": "انتهت مهلة الاتصال بـ ({cinema})",
    "network": "مشكلة شبكة / TLS / DNS",
    "http2": "اتصال ({cinema}) اتقطع فجأة (HTTP/2 reset)",
    "parse": "صفحة ({cinema}) اتغيرت والبوت مش فاهمها",
    "empty": "({cinema}) رجّع صفحة فاضية",
    "circuit": "قاطع الدائرة مفتوح بعد فشل متكرر",
    "unknown": "خطأ غير معروف",
}


def reason_label(reason: str, provider: str | None = None) -> str:
    template = REASON_LABELS_AR.get(reason, REASON_LABELS_AR["unknown"])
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


def _isolate_place(place: str) -> str:
    """Keep the Latin branch slug from reordering the Arabic label."""

    if not place:
        return "—"
    head, separator, tail = place.partition(") ")
    if separator and tail:
        return f"{esc(head)}) {_ltr(tail)}"
    return _ltr(place)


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
    title = f"🚨 <b>({cinema}) واقعة</b>" if opened else f"⚠️ <b>مشكلة مؤقتة مع ({cinema})</b>"
    blocks = [
        title,
        f"<b>السبب</b>\n{esc(reason_label(reason, provider))}",
        f"<b>المكان</b>\n{_isolate_place(place)}",
        f"<b>آخر نجاح</b>\n{_ltr(last_success) if last_success else '—'}",
    ]
    if affected:
        blocks.append(f"👀 <b>مراقبات متأثرة</b>\n{affected}")
    if opened:
        blocks.append("<b>وقفت التنبيهات مؤقتًا</b>\nمش هبعت أي تنبيه على بيانات قديمة لحد ما ترجع.")
        blocks.append(f"🔁 هجرب تاني بعد {retry_seconds} ثانية.")
    else:
        blocks.append(f"🔁 هجرب تاني خلال {retry_seconds} ثانية.")
        blocks.append("<i>لو المشكلة كملت، هوقف التنبيهات المؤقتة وأبلغك.</i>")
    return "\n\n".join(_rtl(block) for block in blocks)


def admin_upstream_recovered(minutes: int, provider: str | None = None) -> str:
    cinema = cinema_name(provider)
    title = f"✅ <b>({cinema}) رجعت</b>"
    if minutes > 0:
        label = _plural(minutes, "دقيقة", "دقيقتين", "دقايق", "دقيقة")
        title += f" بعد {minutes} {label}"
    return _blocks(_rtl(title), _rtl("البيانات بتتحدث تاني ✅"))


def stale_data_notice(providers: list[tuple[str, int]]) -> str:
    """Name the cinemas whose cached data the current screen had to reuse."""

    if not providers:
        return ""
    names = " و".join(dict.fromkeys(cinema_name(code) for code, _ in providers))
    oldest = max(minutes for _, minutes in providers)
    if oldest <= 1:
        age = "دقيقة"
    elif oldest == 2:
        age = "دقيقتين"
    elif oldest <= 10:
        age = f"{oldest} دقايق"
    else:
        age = f"{oldest} دقيقة"
    return (
        f"\n\n⚠️ <i>بيانات {names} قديمة — آخر تحديث قبل {age}. "
        "بنحاول نجيب الأحدث دلوقتي.</i>"
    )


def stale_notice(minutes: int, degraded: bool) -> str:
    if minutes <= 0:
        return ""
    if degraded:
        return (
            f"\n\n⚠️ <i>السينما مش متاحة دلوقتي. آخر تحديث قبل {minutes} دقيقة — "
            "البيانات ممكن تكون قديمة.</i>"
        )
    if minutes >= 10:
        return f"\n\n<i>آخر تحديث قبل {minutes} دقيقة.</i>"
    return ""


def admin_status(data: dict[str, object]) -> str:
    return _blocks(
        f"📡 <b>حالة الاتصال</b>\n{DIVIDER}",
        f"• الحالة: <b>{esc(data.get('state', '—'))}</b>\n"
        f"• آخر نجاح: {esc(data.get('last_success', '—'))}\n"
        f"• آخر خطأ: {esc(data.get('last_error', '—'))}\n"
        f"• قاطع الدائرة: <b>{esc(data.get('breaker', 'closed'))}</b>",
        f"• أهداف نشطة: <b>{data.get('targets', 0)}</b>\n"
        f"• مراقبات متأثرة: <b>{data.get('affected', 0)}</b>",
    )


def admin_status_multi(data: dict[str, object]) -> str:
    return _blocks(
        f"📡 <b>حالة الاتصال</b>\n{DIVIDER}",
        _stack(
            f"• آخر تحديث: {esc(data.get('last_success', '—'))}",
            f"• آخر خطأ: {esc(data.get('last_error', '—'))}",
            f"• قاطع الدائرة: <b>{esc(data.get('breaker', 'closed'))}</b>",
            f"• أهداف نشطة: <b>{data.get('targets', 0)}</b>",
            f"• مراقبات متأثرة: <b>{data.get('affected', 0)}</b>",
        ),
    )
