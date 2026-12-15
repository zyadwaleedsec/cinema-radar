"""Errors, rate limits and small confirmation messages."""

from __future__ import annotations

from i18n.base import esc
from ui.theme import DIVIDER

from .common import (
    _blocks,
    _watches,
)


# ---------------------------------------------------------------------- errors
def error_expired() -> str:
    return _blocks(
        "⌛ <b>الشاشة دي قديمة</b>",
        "الحفلة اتغيرت أو الصفحة انتهت.",
        "اضغط /start وابدأ من الأول.",
    )


def error_generic() -> str:
    return _blocks(
        "😅 <b>حصلت مشكلة صغيرة</b>",
        "جرّب تاني بعد شوية 🙏",
    )


def rate_limited() -> str:
    return "على مهلك. خطوة خطوة 🙏"


def cancelled() -> str:
    return _blocks(
        "تم الإلغاء ✅",
        "للرجوع للقائمة: /start.",
    )


def delete_me_confirm() -> str:
    return _blocks(
        f"🗑️ <b>متأكد؟</b>\n{DIVIDER}",
        "هنمسح كل حاجة:\nالمراقبات، التنبيهات، الرأي، وإثباتات الدعم.",
        "ومفيش رجوع.",
    )


def delete_me_done() -> str:
    return _blocks(
        "✅ <b>مسحنا كل بياناتك</b>",
        "ارجع وقت ما تحب بـ /start.",
    )


def setting_saved() -> str:
    return "تم الحفظ ✅"


def admin_usage(command: str) -> str:
    return f"استخدم: <code>/{esc(command)} &lt;telegram_id&gt;</code>"


def imax_override_usage() -> str:
    return (
        "استخدم: <code>/imax &lt;movie_id&gt; &lt;status&gt;</code>\n"
        "الحالات: FULL_70MM, PARTIAL_70MM, CERTIFIED_DIGITAL, PARTIAL_DIGITAL, UNKNOWN"
    )


def imax_override_done(movie_id: str, status: str, updated: int) -> str:
    return (
        f"تم ضبط حالة IMAX للفيلم <code>{esc(movie_id)}</code> على <b>{esc(status)}</b> "
        f"— اتحدّثت {_watches(updated)}."
    )


def user_not_found() -> str:
    return "المستخدم ده مش موجود."
