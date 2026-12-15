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
    _active_watches,
    _blocks,
    _stack,
    _watches,
    format_time,
    relative_date,
)
from .watches import seat_data_summary


def dashboard(
    name: str = "",
    active_watches: int = 0,
    next_watch: str | None = None,
    limit: int | None = None,
) -> str:
    who = f" يا {esc(name)}" if name else ""
    if active_watches:
        status = f"<b>{_active_watches(active_watches)}</b> شغالين في هدوء ⏰"
    else:
        status = "لسه مفيش مراقبات.\nنبدأ بأول واحدة؟ 🍿"
    if limit and active_watches >= limit:
        status += f"\n<i>الحد الحالي: {_watches(limit)}.</i>"
    return _blocks(
        f"🎬 <b>سينما رادار</b>\n{DIVIDER}",
        "<i>عينك الهادية على فوكس.</i>",
        _stack(f"أهلاً بيك{who} 👋", status),
        next_watch or "",
        "👇 اختار خطوة. وإحنا نستنى بدالك.",
    )


def version_line() -> str:
    return f"<i>🎬 Cinema Radar · v{esc(__version__)}</i>"


def language_screen() -> str:
    return (
        f"🌐 <b>اختار لغتك</b> · <b>Choose your language</b>\n{DIVIDER}\n\n"
        "تقدر تغيّرها في أي وقت من الإعدادات.\n"
        "You can change it anytime from Settings."
    )


def language_saved(name: str = "") -> str:
    return f"✅ لغتك بقت <b>{esc(name or NAME)}</b>."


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
    watched, instead of a vague "nearest showtime" that repeats the date when
    the watch already covers every day.  A new-date watch is worded around the
    one thing it alerts on: a fresh day opening for booking.
    """

    when = relative_date(date)
    kind = scope or "showtime"
    if kind == "movie_all_dates" and (mode or "all") == "new_date":
        title = "🔔 أول ما يوم جديد يفتح للحجز هنبلغك"
        where = esc(branch)
    elif kind == "movie_all_dates":
        title = "🔔 بتتابع الفيلم ده في كل الأيام المتاحة"
        where = esc(branch)
    elif kind == "movie":
        title = "🔔 بتتابع كل حفلات الفيلم ده في اليوم ده"
        where = f"{esc(branch)} · {when}"
    elif showtime and showtime != "*":
        title = "🔔 دي أقرب حفلة في مراقباتك"
        where = f"{esc(branch)} · {when} · {format_time(showtime)}"
    else:
        title = "🔔 دي أقرب حفلة في مراقباتك"
        where = f"{esc(branch)} · {when}"
    return f"{title}\n🎬 <b>{esc(movie)}</b>\n📍 {where}"


def step_header(step: int, total: int, path: str) -> str:
    return f"<i>{progress(step, total)} · {esc(path)}</i>\n{DIVIDER}"


def page_label(page: int, pages: int) -> str:
    if pages <= 1:
        return ""
    return f"صفحة {page + 1} / {pages}"


# ------------------------------------------------------------------ onboarding
def onboard_intro(name: str = "") -> str:
    who = f" يا {esc(name)}" if name else ""
    return _blocks(
        f"🍿 <b>أهلاً بيك{who}</b>\n{DIVIDER}",
        "<i>عينك الهادية على فوكس.</i>",
        _blocks(
            "👀 أنا بتابع المواعيد.",
            "وإنت تعرف الأول. والكراسي الحلوة تفضل لك.",
        ),
        _blocks(
            "<b>تلات خطوات صغيرة</b>",
            "1 · اختار فرع.",
            "2 · اختار فيلم وحفلة.",
            "3 · اختار نوع التنبيه.",
        ),
        "🎟️ مفيش حجز. مفيش دفع. بس خبر حلو في وقته.",
        "😎 مستعجل؟ اتخطى وابدأ.",
    )


def onboard_safety() -> str:
    return _blocks(
        f"🙏 <b>قبل ما نبدأ</b>\n{DIVIDER}",
        _stack(
            "✅ مجاني. وببعتلك لينك الحجز بس.",
            "🙅 مش بحجز ومش بدفع مكانك.",
            "🔒 مش بطلب اسمك ولا رقمك ولا كارتك.",
            "⚠️ غير رسمي. ومش تابع لأي سينما.",
        ),
        "📄 التفاصيل: /privacy\n🗑️ امسح بياناتك: /delete_me",
    )


def onboard_progress(step: int) -> str:
    return f"<i>{progress(step + 1, 3)}</i>"


def help_text() -> str:
    return _blocks(
        f"🎬 <b>سينما رادار بتشتغل إزاي؟</b>\n{DIVIDER}",
        _blocks(
            "<b>1 · ضيف مراقبة</b>",
            "اختار فرع، ويوم، وفيلم، وحفلة.",
            "أو راقب كل حفلات اليوم، أو كل الأيام.",
        ),
        _blocks(
            "<b>2 · استنى التنبيه</b>",
            "الحجز يفتح أو كرسي يرجع —",
            "وأنا أبعتلك اللينك.",
        ),
        _blocks(
            "<b>3 · التحكم في إيدك</b>",
            "من <b>🎟️ مراقباتي</b> تغيّر التنبيه،",
            "تأجله ساعة، أو تشيل المراقبة.",
        ),
        _blocks(
            "<b>بيانات الكراسي</b>",
            seat_data_summary(),
            "ولو سينما مش بتنشر العدد،",
            "مش هوعدك بحاجة مش شايفها.",
        ),
        _blocks(
            "<b>مش لاقي فيلم؟</b>",
            "اضغط <b>🔎 دوّر بالاسم</b> واكتب جزء من الاسم،",
            "بالعربي أو الإنجليزي.",
        ),
        _blocks(
            "<b>الأوامر</b>",
            "/start · الرئيسية",
            "/add · ضيف مراقبة",
            "/search · دوّر على فيلم",
            "/watches · مراقباتي",
            "/settings · الإعدادات",
            "/help · المساعدة",
            "/privacy · الخصوصية",
            "/delete_me · امسح بياناتي",
            "/cancel · إلغاء الخطوة",
        ),
        "⚠️ <i>غير رسمي وغير تابع لـ VOX.\n"
        "البيانات ممكن تتأخر أو تغلط.\n"
        "والحجز بيتم على موقع فوكس.</i>",
        version_line(),
    )


def privacy_text() -> str:
    text = (
        f"🔐 <b>الخصوصية باختصار</b>\n{DIVIDER}\n\n"
        "أنا بعرفك برقم تليجرام بس.\n"
        "خلاص. مفيش اسم، مفيش إيميل.\n\n"
        "<b>اللي بحفظه</b>\n"
        "• لغتك وإعداداتك.\n"
        "• مراقباتك: الفرع، اليوم، الفيلم، الحفلة.\n"
        "• لو دعمت: الطريقة، المبلغ، الملاحظة، الإثبات.\n"
        "• لو بعت رأيك: النص واسم المستخدم لو موجود.\n\n"
        "<b>اللي عمري ما بطلبه</b>\n"
        "• بيانات كروت أو بنوك.\n"
        "• رقم تليفون أو إيميل.\n\n"
        "ولو كتبت حاجة منهم في ملاحظة،\n"
        "بتتحفظ زي ما كتبتها بالظبط.\n\n"
        "<b>مين بيشوفها؟</b>\n"
        "الأدمن بس — عشان يرد ويراجع الدعم.\n"
        "مش بنبيع. ومش بنشارك.\n\n"
        "<b>حذف بياناتك</b>\n"
        "/delete_me بيمسح كل حاجة في قاعدة بيانات البوت.\n"
        "الرسائل اللي في تليجرام بتفضل في الشات.\n\n"
        "<b>الصور</b>\n"
        f"{tmdb_attribution()}\n\n"
        "<b>التواصل</b>\n"
        "zyad.waleed.sec@gmail.com\n\n"
        f"{version_line()}"
    )
    return text


def tmdb_attribution() -> str:
    return "بوسترات الأفلام من TMDB. البوت بيستخدم TMDB API لكنه غير معتمد من TMDB."


def consent_text() -> str:
    text = (
        f"🔐 <b>الموافقة على حفظ البيانات</b>\n{DIVIDER}\n\n"
        "قبل ما نبدأ، محتاج موافقتك الواضحة.\n"
        "تقول لأ — مفيش حاجة بتتحفظ.\n\n"
        "<b>اللي بحفظه</b>\n"
        "• رقم تليجرام — من غير اسم أو إيميل.\n"
        "• لغتك وإعدادات التنبيهات.\n"
        "• المراقبات اللي بتضيفها:\n"
        "  السينما، الفرع، اليوم، الفيلم، الحفلة.\n"
        "• رأيك: النص واسم المستخدم لو موجود.\n"
        "• الدعم: الطريقة، المبلغ، الملاحظة، صورة الإثبات.\n\n"
        "<b>ليه؟</b>\n"
        "عشان أبعت تنبيهات الحجز والكراسي،\n"
        "وأرد على رأيك، وأتأكد من الدعم.\n\n"
        "<b>اللي عمري ما بطلبه</b>\n"
        "بيانات كروت أو بنوك.\n"
        "رقم تليفون أو إيميل.\n\n"
        "<b>الحفظ والحذف</b>\n"
        "البيانات بتفضل طول ما حسابك شغال.\n"
        "امسحها وقت ما تحب بـ /delete_me.\n"
        "التفاصيل الكاملة: /privacy.\n\n"
        f"<b>التواصل:</b> zyad.waleed.sec@gmail.com\n\n"
        f"{tmdb_attribution()}"
    )
    return text


def consent_declined() -> str:
    return _blocks(
        "تمام. مفيش حاجة اتحفظت ✅",
        "من غير موافقة مش هقدر أبعت تنبيهات.",
        "غيرت رأيك؟ الزرار تحت.",
    )
