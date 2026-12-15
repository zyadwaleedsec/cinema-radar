"""Settings, support/donation and feedback copy."""

from __future__ import annotations

from i18n.base import esc
from ui.theme import DIVIDER

from .common import (
    _blocks,
    _stack,
    _watches,
)
from .start import version_line


# ------------------------------------------------------------------- settings
def settings_text(language: str | None = None) -> str:
    return _blocks(
        f"⚙️ <b>الإعدادات</b>\n{DIVIDER}",
        _stack(
            "🔔 التنبيهات بقت للمراقبات اللي بتعملها بنفسك بس.",
            f"🗣️ اللغة: {'العربية' if (language or 'ar') == 'ar' else 'English'}",
        ),
        version_line(),
    )


def feature_removed() -> str:
    return (
        "الميزة دي اتشالت. "
        "دلوقتي بيوصلك تنبيه للمراقبات اللي بتعملها بنفسك بس."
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
            "إنت داعم المشروع بالفعل 💛",
            f"حدك الحالي <b>{_watches(current_limit)}</b>.",
            "تقدر تدعم تاني وقت ما تحب.",
        )
    else:
        status = _blocks(
            "سينما رادار مجاني 🍿",
            "وكل مستخدم بيبدأ بـ <b>مراقبتين</b>.",
        )
    return _blocks(
        f"💛 <b>ادعم المشروع</b>\n{DIVIDER}",
        status,
        _blocks(
            f"اختياري. من <b>{min_amount} جنيه</b> كل مرة.",
            f"وحدك يبقى <b>{_watches(limit)}</b> على طول.",
            "مش اشتراك. ومفيش أي ضغط 🙌",
        ),
        _blocks(
            "حوّل فودافون كاش أو إنستاباي.",
            "وبعدها ابعت صورة التحويل أو رقم العملية.",
            "الأدمن بيراجع ويوافق.",
        ),
        "تحب تدعم إزاي؟",
    )


def support_manual_text(method: str, account: str, min_amount: int = 50, limit: int = 10) -> str:
    name = "فودافون كاش" if method == "vodafone_cash" else "إنستاباي"
    target = "رقم فودافون كاش" if method == "vodafone_cash" else "حساب إنستاباي"
    return _blocks(
        f"💛 <b>دعم عن طريق {name}</b>\n{DIVIDER}",
        _blocks(
            f"حوّل على {target}:",
            f"<code>{esc(account)}</code>",
        ),
        f"الحد الأدنى <b>{min_amount} جنيه</b>. مش اشتراك.",
        _blocks(
            "بعد التحويل اضغط <b>✅ حوّلت</b>.",
            "وابعت صورة التحويل أو رقم العملية.",
            "الأدمن هيراجع. ولو اتقبل، حدك يبقى "
            f"<b>{_watches(limit)}</b>.",
        ),
        "⚠️ <i>التحويل مش بيتفعّل تلقائيًا.</i>",
    )


def support_ask_amount(min_amount: int = 50) -> str:
    return _blocks(
        f"💰 <b>حوّلت كام؟</b>\n{DIVIDER}",
        f"الحد الأدنى <b>{min_amount} جنيه</b>.",
        "اختار مبلغ من تحت، أو اكتبه (مثال: 75).",
    )


def support_amount_invalid() -> str:
    return "رقم، لو سمحت. مثال: 50 🙏"


def support_custom_amount_prompt() -> str:
    return _blocks(
        "✍️ <b>اكتب المبلغ</b>",
        "الرقم بس (مثال: 75) 💰",
    )


def support_below_minimum_warning() -> str:
    return "⚠️ أقل من الحد الأدنى. هيتحول للأدمن وهو يقرر."


def support_ask_proof(method: str) -> str:
    name = "فودافون كاش" if method == "vodafone_cash" else "إنستاباي"
    return _blocks(
        f"📸 <b>إثبات تحويل {name}</b>\n{DIVIDER}",
        _blocks(
            "ابعت صورة التحويل أو رقم العملية.",
            "ولو ملف، ابعته زي ما هو.",
        ),
        "مش عايز تكمل؟ اضغط <b>إلغاء</b>.",
    )


def support_proof_received() -> str:
    return _blocks(
        f"✅ <b>الإثبات وصل</b>\n{DIVIDER}",
        "بعتناه للأدمن.\nوهتسمع مني أول ما يتراجع 🙌",
    )


def support_approved(amount: float | None = None, limit: int = 10) -> str:
    amount_text = f" ({amount:g} جنيه)" if amount else ""
    return _blocks(
        f"✅ <b>تم تأكيد دعمك{amount_text}</b>\n{DIVIDER}",
        f"شكرًا 💛\nحدك بقى <b>{_watches(limit)}</b> — استمتع 🍿",
    )


def support_rejected() -> str:
    return _blocks(
        f"❌ <b>الإثبات مش واضح</b>\n{DIVIDER}",
        "التحويل مش مكتمل، أو الصورة مش مقروءة.",
        "ابعته تاني من <b>ادعم المشروع</b>.",
    )


def support_already_handled() -> str:
    return "الطلب ده اتراجع قبل كده ✅"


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
    name = "فودافون كاش" if method == "vodafone_cash" else "إنستاباي"
    amount_text = f"{amount:g} جنيه" if amount else "غير محدد"
    warning = f"\n⚠️ <b>أقل من الحد الأدنى ({min_amount} جنيه)</b>" if below_minimum else ""
    repeat = "\nالحالة: داعم بالفعل — الدعم ده مش هيغيّر الحد" if already_supporter else ""
    handle = f"@{esc(username)}" if username else "—"
    return _blocks(
        f"<b>إثبات دعم جديد #{donation_id}</b>{warning}\n{DIVIDER}",
        f"الاسم: {esc(user_name or '—')}\n"
        f"تيليجرام: {handle}\n"
        f"رقم تيليجرام: <code>{user_id}</code>\n"
        f"الطريقة: {name}\n"
        f"المبلغ: {esc(amount_text)}\n"
        f"الملاحظة: {esc(note or '—')}{repeat}",
        "راجع الإثبات وبعدين قرر:",
    )


def support_admin_decided(donation_id: int, approved: bool) -> str:
    state = "تمت الموافقة ✅" if approved else "تم الرفض ❌"
    return f"الطلب #{donation_id}: {state}"


def support_not_configured() -> str:
    return "الدعم اليدوي مش متظبط دلوقتي. كلّم الأدمن."


# ------------------------------------------------------------------- feedback
def feedback_categories_text() -> str:
    return _blocks(
        f"✍️ <b>ابعتلنا رأيك</b>\n{DIVIDER}",
        _blocks(
            "اختار النوع الأول.",
            "وبعدها اكتب التفاصيل في رسالة واحدة.",
        ),
        _blocks(
            "كل رسالة بتوصل للأدمن.",
            "وبتساعد البوت يكبر 💛",
        ),
    )


def feedback_category_label(category: str) -> str:
    return {
        "idea": "اقتراح",
        "bug": "مشكلة",
        "movie": "فيلم ناقص",
        "other": "حاجة تانية",
    }.get(category, "حاجة تانية")


def feedback_text(category: str | None = None) -> str:
    label = feedback_category_label(category) if category else "رأي"
    return _blocks(
        f"✍️ <b>ابعتلنا رأيك</b>\n{DIVIDER}",
        f"النوع: <b>{esc(label)}</b>",
        "اكتبه في رسالة واحدة.",
    )


def feedback_thanks() -> str:
    return _blocks(
        f"✅ <b>وصلنا</b>\n{DIVIDER}",
        "شكرًا إنك بتساعد البوت يكبر 💛\nرأيك بيفرق.",
    )


def feedback_too_soon() -> str:
    return "لسه سامعين منك 🙏 جرّب تاني بعد ساعة."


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
        f"<b>✍️ فيدباك جديد</b>\n{DIVIDER}",
        f"من {who}:",
        f"{esc(text)}{reference}",
    )
