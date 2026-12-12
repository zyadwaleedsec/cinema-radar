"""Egyptian Arabic copy for every user-facing surface.

Keeping copy in one file makes it easy to edit without touching logic.
Dynamic values are HTML-escaped because messages are sent with parse_mode=HTML.
The English catalog in :mod:`i18n.en` mirrors every public name here; a test
enforces that the two never drift apart.
"""

from __future__ import annotations

from datetime import date as date_cls

from config import settings as _app_settings
from i18n.base import esc, get_provider
from imax import CERTIFIED_DIGITAL, FULL_70MM, PARTIAL_70MM, PARTIAL_DIGITAL, UNKNOWN
from models import (
    AVAILABLE,
    NOT_AVAILABLE,
    SOLD_OUT,
    STATUS_LABELS_AR,
)
from models import (
    format_label as _format_label,
)
from ui.theme import DIVIDER, progress
from version import __version__

CODE = "ar"
NAME = "العربية"
RTL = True


def _plural(value: int, one: str, two: str, few: str, many: str) -> str:
    """Pick the Egyptian-Arabic noun form for a count."""

    remainder = abs(int(value)) % 100
    if remainder == 1:
        return one
    if remainder == 2:
        return two
    if 3 <= remainder <= 10:
        return few
    return many


def _count(value: int, one: str, two: str, few: str, many: str) -> str:
    """Return ``5 فروع``, ``مراقبتين`` or ``12 مراقبة``."""

    value = int(value)
    noun = _plural(value, one, two, few, many)
    if abs(value) % 100 == 2:
        return noun
    return f"{value} {noun}"


def _watches(value: int) -> str:
    return _count(value, "مراقبة", "مراقبتين", "مراقبات", "مراقبة")


def _active_watches(value: int) -> str:
    return _count(value, "مراقبة نشطة", "مراقبتين نشطتين", "مراقبات نشطة", "مراقبة نشطة")


def _branches(value: int) -> str:
    return _count(value, "فرع", "فرعين", "فروع", "فرع")


def _cinemas(value: int) -> str:
    return _count(value, "سينما", "سينيمتين", "سينيمات", "سينما")


def _seats(value: int) -> str:
    return _count(value, "كرسي", "كرسيين", "كراسي", "كرسي")


def _needed_seats(value: int) -> str:
    value = max(1, int(value))
    return "كرسي واحد" if value == 1 else _seats(value)


def _seats_state(value: int) -> str:
    return _count(
        value,
        "كرسي متاح",
        "كرسيين متاحين",
        "كراسي متاحة",
        "كرسي متاح",
    )


def _days(value: int) -> str:
    return _count(value, "يوم", "يومين", "أيام", "يوم")


def _showtimes(value: int) -> str:
    return _count(value, "حفلة", "حفلتين", "حفلات", "حفلة")


def _session_state(status: str, seats: int | None, required_seats: int = 1) -> str:
    """One-line availability label for the post-creation summary."""

    state = str(status or "").upper()
    if state == AVAILABLE and seats is not None:
        label = _seats_state(int(seats))
        if int(seats) < max(1, int(required_seats)):
            label += f" (أقل من {_needed_seats(required_seats)})"
        return label
    if state == AVAILABLE:
        return "متاح"
    return STATUS_LABELS_AR.get(state, "مش معروف")


def _movies(value: int) -> str:
    return _count(value, "فيلم", "فيلمين", "أفلام", "فيلم")


def _updates(value: int) -> str:
    return _count(
        value,
        "تحديث جديد",
        "تحديثين جديدين",
        "تحديثات جديدة",
        "تحديث جديد",
    )


def cinema_name(provider: str | None = None) -> str:
    code = (provider or get_provider() or _app_settings.provider).lower()
    if code == "renaissance":
        return "رينيسانس"
    if code == "premiere":
        return "بريمير"
    if code == "scene":
        return "سينما سين"
    if code == "all":
        return "كل فروع فوكس"
    return "فوكس"


_VOX_BRANCH_NAMES = {
    "city-centre-almaza": "سيتي سنتر الماظة",
    "mall-of-egypt": "مول مصر",
    "city-centre-alexandria": "سيتي سنتر اسكندرية",
}


def branch_name(provider: str | None, branch_id: str | None, fallback: str = "") -> str:
    """Prefer the Arabic name we ship for known VOX branches."""

    if (provider or "").lower() in {"", "vox"}:
        localized = _VOX_BRANCH_NAMES.get(branch_id or "")
        if localized:
            return localized
    return fallback


def branch_scope_label(scope: str | None = None) -> str:
    return "فرعين القاهرة" if scope == "cairo" else "كل فروع فوكس"


_VOX_BRANCH_SHORT_NAMES = {
    "city-centre-almaza": "الماظة",
    "mall-of-egypt": "مول مصر",
    "city-centre-alexandria": "اسكندرية",
}


def branch_short_name(provider: str | None, branch_id: str | None, fallback: str = "") -> str:
    """Compact branch label for movie lists and availability lines."""

    if (provider or "").lower() in {"", "vox"}:
        localized = _VOX_BRANCH_SHORT_NAMES.get(branch_id or "")
        if localized:
            return localized
    return branch_name(provider, branch_id, fallback)


def cairo_movie_list(unreachable: list[str] | None = None) -> str:
    lines = [
        f"🎬 <b>أفلام فرعين القاهرة</b>\n{DIVIDER}",
        _stack(
            "دي كل الأفلام اللي نازلة في <b>الماظة</b> و<b>مول مصر</b> دلوقتي 🍿",
            "اختار الفيلم اللي عايز تراقبه، وإحنا نتولى الباقي.",
        ),
    ]
    missing = [name for name in (unreachable or []) if name]
    if missing:
        lines.append(
            "🟠 مفيش بيانات من "
            + " و ".join(esc(name) for name in missing)
            + " دلوقتي — القائمة دي من الفرع التاني بس."
        )
    return _blocks(*lines)


def cairo_movie_tag(names: list[str], complete: bool = True) -> str:
    """Branch suffix shown on a movie button.

    Only the one-branch case gets a label; films in both Cairo branches stay
    plain so the list reads as a simple movie picker.
    """

    names = [name for name in names if name]
    if complete and len(names) == 1:
        return f"{names[0]} بس ⚠️"
    return ""


def cairo_availability(
    names: list[str], complete: bool = True, unreachable: list[str] | None = None
) -> str:
    """The availability line reused by the date, confirm and created screens."""

    names = [name for name in names if name]
    if complete and len(names) == 1:
        return f"🟡 الفيلم ده متاح في <b>{esc(names[0])}</b> بس دلوقتي."
    text = "🟢 متاح في: <b>" + " + ".join(esc(name) for name in names) + "</b>"
    missing = [name for name in (unreachable or []) if name]
    if missing:
        text += (
            "\n🟠 مفيش بيانات من "
            + " و ".join(esc(name) for name in missing)
            + " دلوقتي، فمش بنقدر نأكد وجوده هناك."
        )
    return text


def cairo_single_branch_notice(branch: str) -> str:
    return f"🟡 الفيلم ده متاح في <b>{esc(branch)}</b> بس دلوقتي."


def choose_date_cairo_movie(movie: str, note: str = "") -> str:
    return _blocks(
        f"🎬 <b>{esc(movie)}</b> · 📅 اختار اليوم\n{DIVIDER}",
        note,
        _stack(
            "اختار اليوم اللي عايز تراقب فيه 🗓️",
            "ولو اليوم اللي عايزه لسه مش نازل، اضغط <b>🆕 راقب فتح يوم جديد</b>.",
        ),
    )


def confirm_new_day_cairo(movie: str, note: str = "") -> str:
    return _blocks(
        f"🆕 <b>راجع مراقبة فتح يوم جديد</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n📍 فرعين القاهرة: الماظة + مول مصر",
        note,
        _stack(
            "هنراقب فتح أي يوم جديد للفيلم ده في الفرعين مع بعض 👀",
            "ولو الفيلم لسه في فرع واحد بس، أول ما ينزل في الفرع التاني هتوصلك تنبيهات منه.",
        ),
        "كل حاجة تمام؟ أكد لما تكون جاهز.",
    )


def watch_created_new_day_cairo(movie: str, note: str = "") -> str:
    return _blocks(
        f"🟢 <b>مراقبة فتح الأيام شغالة</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n📍 فرعين القاهرة: الماظة + مول مصر",
        note,
        _stack(
            "أول ما يوم جديد يفتح للحجز في أي فرع منهم، هتوصلك رسالة 🎟️",
            "المراقبة مش هتتقفل تلقائيًا، وهتفضل شغالة لحد ما توقفها.",
        ),
    )


def cairo_movies_unavailable(unreachable: list[str] | None = None) -> str:
    missing = [name for name in (unreachable or []) if name]
    detail = (
        "مفيش بيانات من " + " و ".join(esc(name) for name in missing) + " دلوقتي."
        if missing
        else "الفرعين مش راجعين بيانات دلوقتي."
    )
    return _blocks(
        f"⏳ <b>مش قادرين نجيب أفلام فرعين القاهرة</b>\n{DIVIDER}",
        _stack(
            detail,
            "السينما شكلها واخدة بريك ☕ — جرّب تاني بعد شوية.",
        ),
    )


def cairo_movie_not_found(movie: str) -> str:
    return _blocks(
        f"🍿 <b>مش لاقيين الفيلم</b>\n{DIVIDER}",
        f"«<b>{esc(movie)}</b>» مش ظاهر في فرعين القاهرة دلوقتي — يمكن بيلعب الاستغماية 🕵️",
        "جرّب تاني بعد شوية أو اختار من القائمة.",
    )


def format_time(value: str) -> str:
    """``10:45`` / ``10:45am`` / ``22:00`` -> ``10:45 ص`` / ``10:45 ص`` / ``10:00 م``.

    Sessions in the small hours (``00:00``–``05:59``) get a "بعد منتصف الليل"
    suffix so a late-night show is never mistaken for the next calendar day.
    """

    raw = (value or "").strip().lower().replace(".", "")
    suffix = ""
    if raw.endswith("pm"):
        suffix = "م"
        raw = raw[:-2].strip()
    elif raw.endswith("am"):
        suffix = "ص"
        raw = raw[:-2].strip()
    parts = raw.split(":")
    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
        hour = int(parts[0])
        minute = int(parts[1][:2])
        if suffix:
            # Input carried am/pm; normalise it to 24 hours first.
            if suffix == "م" and hour < 12:
                hour += 12
            if suffix == "ص" and hour == 12:
                hour = 0
        display_suffix = "م" if hour >= 12 else "ص"
        hour12 = hour % 12 or 12
        mark = " (بعد منتصف الليل)" if hour < 6 else ""
        return f"{hour12}:{minute:02d} {display_suffix}{mark}"
    return esc(value)


def format_clock(value: str) -> str:
    """A 24-hour ``HH:MM`` as ``9:15 م``, without the after-midnight note.

    Used for "this alert was sent at" so two similar cards never look like the
    same message delivered twice.
    """

    raw = (value or "").strip()
    parts = raw.split(":")
    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
        hour = int(parts[0]) % 24
        minute = int(parts[1][:2])
        suffix = "م" if hour >= 12 else "ص"
        return f"{hour % 12 or 12}:{minute:02d} {suffix}"
    return esc(value)


def format_date(value: str) -> str:
    if value == "*":
        return "كل الأيام"
    try:
        d = date_cls.fromisoformat(value)
    except (TypeError, ValueError):
        return esc(value)
    return d.strftime("%d/%m")


_WEEKDAYS_AR = (
    "الاثنين",
    "الثلاثاء",
    "الأربعاء",
    "الخميس",
    "الجمعة",
    "السبت",
    "الأحد",
)


def relative_date(value: str, today: date_cls | None = None) -> str:
    if value == "*":
        return "كل الأيام المتاحة"
    today = today or date_cls.today()
    try:
        d = date_cls.fromisoformat(value)
    except (TypeError, ValueError):
        return format_date(value)
    delta = (d - today).days
    if delta == 0:
        return "النهاردة"
    if delta == 1:
        return "بكرة"
    if delta == -1:
        return "امبارح"
    return f"{_WEEKDAYS_AR[d.weekday()]} {d.day}/{d.month:02d}"


# --------------------------------------------------------------------- buttons
BTN_ADD_WATCH = "🎯 ضيف مراقبة"
BTN_SEARCH = "🧭 دوّر على فيلم"
BTN_SEARCH_MOVIE = "🧭 دوّر بالاسم"
BTN_SEARCH_AGAIN = "🔁 بحث تاني"
BTN_ALL_MOVIES = "🎬 كل الأفلام"
BTN_MY_WATCHES = "🎫 مراقباتي"
BTN_SETTINGS = "🛠️ الإعدادات"
BTN_SUPPORT = "💜 ادعم المشروع"
BTN_FEEDBACK = "💬 ابعتلنا رأيك"
BTN_BACK = "⬅️ رجوع"
BTN_HOME = "🏠 الرئيسية"
BTN_CANCEL = "✖️ إلغاء"
BTN_NEXT = "➡️ التالي"
BTN_PREV = "⬅️ السابق"
BTN_RETRY = "🔁 جرّب تاني"
BTN_ONBOARD_NEXT = "⏭️ التالي"
BTN_ONBOARD_SKIP = "⏭️ تخطي"
BTN_ONBOARD_START = "🎬 ابدأ — اختار الفرع"
BTN_CONFIRM = "✅ أكد المراقبة"
BTN_DELETE_ALL = "🧹 امسح الكل"
BTN_CONFIRM_DELETE_ALL = "🧹 أيوه، امسح الكل"
BTN_OPEN_BOOKING = "🎫 افتح الحجز"
BTN_MOVIE_PAGE = "🎞️ صفحة الفيلم"
BTN_CINEMA_PAGE = "🏛️ صفحة السينما"
BTN_WATCH_MOVIE = "🎬 راقب فيلم من التحديثات"
BTN_STOP_ALERTS = "🤫 وقّف كل تنبيهات الأفلام"
BTN_TURN_ON_ALERTS = "📣 رجّع التنبيهات"
BTN_ENABLE_DISCOVERY = "🔔 فعّل تنبيهات الأفلام الجديدة"
BTN_DISCOVERY_LATER = "مش دلوقتي"
BTN_REMOVE_WATCH = "🗑️ شيل المراقبة"
BTN_CONFIRM_REMOVE_WATCH = "🗑️ أيوه، شيلها"
BTN_SNOOZE = "😴 فكّرني بعد ساعة"
BTN_UNSNOOZE = "⏰ رجّع التنبيه"
BTN_MODE_ALL = "🔔 كل التنبيهات"
BTN_MODE_SEATS = "🪑 لما كراسي ترجع"
BTN_MODE_SHOWTIMES = "🕐 لما حفلة جديدة تنزل"
BTN_MODE_OPENING = "🎫 لما الحجز يفتح"
BTN_MODE_NEW_DATE = "📅 لما يوم جديد ينزل"
BTN_ALERT_TYPE = "🔔 نوع التنبيه"
BTN_HELP = "💡 المساعدة"
BTN_WATCH_SETTINGS = "🛠️ إعدادات المراقبة"
BTN_WATCH_ALL_SHOWTIMES = "🔔 كل حفلات اليوم"
BTN_WATCH_ALL_DATES = "📅 كل الأيام المتاحة"
BTN_WATCH_NEW_DAY = "🆕 راقب فتح يوم جديد"
BTN_I_PAID = "✅ حوّلت"
BTN_YES_DELETE = "🗑️ أيوه، امسح بياناتي"
BTN_NO = "↩️ لا، رجعني"
BTN_DONE = "✅ تم"
BTN_ALL_SHOWTIMES = "كل الحفلات"
BTN_ALL_SHOWTIMES_LINK = "🎟️ شوف كل الحفلات"
BTN_ALL_FORMATS = "🎭 كل الفورمات"
BTN_MOVIE_INFO = "🎬 معلومات الفيلم"
BTN_TRAILER = "📽️ شوف التريلر"
BTN_BACK_TO_SHOWTIMES = "⬅️ رجوع للحفلات"
BTN_VODAFONE_CASH = "📱 فودافون كاش"
BTN_INSTAPAY = "🏦 إنستاباي"
BTN_DISCOVERY_ALERTS = "🍿 تنبيهات الأفلام والمواعيد"
BTN_DELIVERY = "⏱️ طريقة الإرسال"
BTN_DELIVERY_INSTANT = "⚡ فوري"
BTN_DELIVERY_HOURLY = "🕐 ملخص كل ساعة"
BTN_BRANCHES_FILTER = "📍 فروع فوكس المفضلة"
BTN_ADVANCED = "⚙️ خيارات متقدمة"
BTN_DELETE_MY_DATA = "🧹 امسح بياناتي"
BTN_COPY_PHONE = "☎️ نسخ الرقم"
BTN_MANAGE_WATCH = "🛠️ إدارة المراقبة"
BTN_SEATS_CUSTOM = "🖊️ عدد معين"
BTN_LANGUAGE = "🗣️ اللغة"
BTN_ARABIC = "🇪🇬 العربية"
BTN_ENGLISH = "🇺🇸 English"
BTN_ALL_CINEMAS = "🌍 كل فروع فوكس"
BTN_CAIRO_BRANCHES = "🏙️ فرعين القاهرة فقط"
BTN_FOLLOW_ALL = "🎬 تابع الفيلم في كل فروع فوكس"
BTN_FOLLOW_CAIRO = "🎬 تابع الفيلم في فرعين القاهرة"
BTN_CONSENT_ACCEPT = "✅ موافق، ابدأ"
BTN_CONSENT_DECLINE = "❌ مش موافق"
BTN_CONSENT_REVIEW = "🔐 راجع الموافقة تاني"


# ------------------------------------------------------------ keyboard labels
def all_dates_label() -> str:
    return "📅 كل الأيام المتاحة"


def follow_branch_label(branches: int) -> str:
    return _branches(int(branches))


def donation_amount_label(amount: int) -> str:
    return f"{amount} جنيه"


def donation_custom_label() -> str:
    return "✍️ مبلغ تاني"


def donation_approve_label() -> str:
    return "✅ موافقة"


def donation_reject_label() -> str:
    return "❌ رفض"


def feedback_category_button(kind: str) -> str:
    return {
        "idea": "💡 اقتراح",
        "bug": "🐞 مشكلة",
        "movie": "🎬 فيلم ناقص",
        "other": "💬 حاجة تانية",
    }.get(kind, kind)


# Public commands are registered in the default scope.  Admin commands are
# registered only in the admin's private chat scope, so they never appear in
# the public menu.
PUBLIC_COMMANDS: tuple[tuple[str, str], ...] = (
    ("start", "الرئيسية"),
    ("add", "ضيف مراقبة"),
    ("search", "دوّر على فيلم"),
    ("watches", "مراقباتي"),
    ("settings", "الإعدادات"),
    ("help", "المساعدة"),
    ("privacy", "الخصوصية والبيانات"),
    ("delete_me", "امسح بياناتي"),
    ("cancel", "إلغاء الخطوة الحالية"),
)

ADMIN_COMMANDS: tuple[tuple[str, str], ...] = (
    ("admin", "لوحة الأدمن"),
    ("status", "حالة الاتصال بالسينمات"),
    ("grant", "تفعيل دعم مستخدم"),
    ("revoke", "إلغاء دعم مستخدم"),
    ("imax", "ضبط حالة IMAX لفيلم"),
)


# ----------------------------------------------------------------------- start


def dashboard(
    name: str = "",
    active_watches: int = 0,
    next_watch: str | None = None,
    limit: int | None = None,
) -> str:
    who = f" يا {esc(name)}" if name else ""
    if active_watches:
        status = f"عندك <b>{_active_watches(active_watches)}</b> شغالين زي الساعة ⏰"
    else:
        status = "لسه مفيش مراقبات — نبدأ بأول فيلم؟ 🍿"
    if limit and active_watches >= limit:
        status += f"\n<i>وصلت للحد الحالي: {_watches(limit)}.</i>"
    return _blocks(
        f"🎬 <b>سينما رادار</b>\n{DIVIDER}",
        "<i>بنراقب فوكس عنك — وبنصحى بدري عشان مواعيدك ⏰</i>",
        _stack(f"أهلاً بيك{who} 👋", status),
        next_watch or "",
        "اختار من تحت وخلّينا نلحق الحفلة قبل ما تفوت 🍿",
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
        _stack(
            "أنا سينما رادار — عينك على <b>فوكس</b> 👀",
            "بتابع المواعيد وأقولك أول ما يحصل جديد، قبل ما الكراسي تخلص.",
        ),
        _stack(
            "<b>3 خطوات وتبقى جاهز:</b>",
            "1️⃣ اختار فرع فوكس.",
            "2️⃣ اختار الفيلم والحفلة اللي على مزاجك.",
            "3️⃣ ظبط نوع التنبيه من صفحة المراقبة.",
        ),
        "🎟️ مش باحجز ومش باخد فلوس — بابلغك بالتغيير، والحجز على موقع فوكس.",
        "😎 لو مستعجل، تقدر تتخطى وتستكشف البوت بنفسك.",
    )


def onboard_alerts() -> str:
    return _blocks(
        f"🔔 <b>إيه اللي هيوصلك؟</b>\n{DIVIDER}",
        _stack(
            "🎟️ <b>الحجز فتح</b> — أول ما الحفلة تنزل.",
            "🪑 <b>كراسي رجعت</b> — لما كرسي يتفضى فجأة.",
            "📅 <b>يوم جديد</b> — لما الفيلم يفتح يوم جديد.",
            "🍿 <b>فيلم أو حفلة جديدة</b> — <b>تنبيهات الأفلام والمواعيد</b> شغالة من البداية، وتقدر توقفها من الإعدادات.",
            "⚙️ نوع التنبيه لكل متابعة بتظبطه من صفحتها.",
        ),
    )


def onboard_safety() -> str:
    return _blocks(
        f"🙏 <b>قبل ما نبدأ</b>\n{DIVIDER}",
        _stack(
            "✅ البوت مجاني — بيبعتلك لينك الحجز وبس.",
            "🙅 مش بيحجز ولا بيدفع مكانك.",
            "🔒 مش بيطلب اسمك ولا رقمك ولا بيانات دفع.",
            "⚠️ غير رسمي وغير تابع لأي سينما.",
        ),
        "📄 التفاصيل: /privacy\n🗑️ امسح بياناتك: /delete_me",
    )


def onboard_progress(step: int) -> str:
    return f"<i>{progress(step + 1, 3)}</i>"


def help_text() -> str:
    return _blocks(
        f"🎬 <b>إزاي تستخدم سينما رادار؟</b>\n{DIVIDER}",
        _stack(
            "<b>1 · ضيف مراقبة</b>",
            "اختار فرع فوكس واليوم والفيلم والحفلة،\n"
            "أو راقب كل حفلات اليوم، أو كل الأيام المتاحة.",
        ),
        _stack(
            "<b>2 · استنى التنبيه</b>",
            "أول ما الحجز يفتح أو كرسي يرجع،\nهتوصلك رسالة فيها لينك الحجز.",
        ),
        _stack(
            "<b>3 · تحكم في أي وقت</b>",
            "من <b>🎟️ مراقباتي</b> تقدر تغيّر نوع التنبيه،\n"
            "تأجله ساعة، أو تشيل المراقبة.",
        ),
        _stack(
            "<b>بيانات الكراسي</b>",
            seat_data_summary(),
            "لو السينما مش بتوفر عدد كراسي، مش بنوعدك بحاجة مش موجودة.",
        ),
        _stack(
            "<b>مش لاقي فيلم؟</b>",
            "اضغط <b>🔎 دوّر بالاسم</b> واكتب جزء من الاسم\n"
            "بالعربي أو الإنجليزي.",
            "أو فعّل <b>تنبيهات الأفلام والمواعيد</b> من الإعدادات\n"
            "عشان يوصلك أي فيلم أو يوم أو حفلة جديدة.",
        ),
        _stack(
            "<b>الأوامر</b>",
            "/start — الرئيسية",
            "/add — ضيف مراقبة",
            "/search — دوّر على فيلم",
            "/watches — مراقباتي",
            "/settings — الإعدادات",
            "/help — المساعدة",
            "/privacy — الخصوصية",
            "/delete_me — امسح بياناتي",
            "/cancel — إلغاء الخطوة",
        ),
        "⚠️ <i>البوت غير رسمي وغير تابع لـ VOX.\n"
        "البيانات ممكن تتأخر أو تكون غلط،\n"
        "والحجز بيتم على موقع فوكس نفسه.</i>",
        version_line(),
    )


def privacy_text() -> str:
    text = (
        f"🔐 <b>الخصوصية باختصار</b>\n{DIVIDER}\n\n"
        "البوت بيعرفك برقم تليجرام بس،\n"
        "ومش بيطلب منك اسمك ولا إيميلك.\n\n"
        "<b>اللي بيتحفظ</b>\n"
        "• لغتك وإعداداتك.\n"
        "• مراقباتك: الفرع، اليوم، الفيلم، الحفلة.\n"
        "• لو دعمت المشروع:\n"
        "  طريقة التحويل، المبلغ، وأي ملاحظة أو صورة إثبات.\n"
        "• لو بعت فيدباك: النص واسم المستخدم لو موجود.\n\n"
        "<b>اللي مش بنطلبه منك</b>\n"
        "• بيانات كروت أو بنوك.\n"
        "• رقم تليفون أو إيميل.\n\n"
        "لو كتبت حاجة منهم بنفسك في ملاحظة تبرع أو فيدباك،\n"
        "هتتحفظ زي ما كتبتها.\n\n"
        "<b>مين بيشوفها؟</b>\n"
        "الأدمن بس، عشان يرد على الفيدباك ويراجع إثبات التحويل.\n"
        "مش بنبيع بياناتك ولا بنشاركها مع أي طرف تالت.\n\n"
        "<b>حذف البيانات</b>\n"
        "/delete_me بيمسح كل حاجة محفوظة في قاعدة بيانات البوت.\n"
        "الرسائل والصور اللي اتبعتت على تليجرام\n"
        "بتفضل في المحادثات.\n\n"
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
        "قبل ما نبدأ، محتاجين موافقتك الصريحة.\n"
        "لو مش موافق، مش هنحفظ أي حاجة عنك.\n\n"
        "<b>إيه اللي بيتحفظ؟</b>\n"
        "• رقم تليجرام بتاعك — من غير اسم أو إيميل.\n"
        "• لغتك وإعدادات التنبيهات.\n"
        "• المراقبات اللي بتضيفها:\n"
        "  السينما، الفرع، اليوم، الفيلم، الحفلة.\n"
        "• لو بعت فيدباك: النص واسم المستخدم لو موجود.\n"
        "• لو دعمت المشروع: طريقة التحويل والمبلغ\n"
        "  وأي ملاحظة أو صورة إثبات تبعتها.\n\n"
        "<b>ليه؟</b>\n"
        "عشان نبعتلك تنبيهات الحجز والكراسي\n"
        "ونرد على الفيدباك ونتحقق من الدعم.\n\n"
        "<b>مش بنطلبه منك</b>\n"
        "بيانات كروت أو بنوك، ولا رقم تليفون أو إيميل.\n\n"
        "<b>المدة والتحكم</b>\n"
        "بنحتفظ بالبيانات طول ما حسابك شغال.\n"
        "تقدر تمسح كل حاجة في أي وقت بـ /delete_me.\n"
        "وتقدر تقرأ التفاصيل الكاملة بـ /privacy.\n\n"
        f"<b>التواصل:</b> zyad.waleed.sec@gmail.com\n\n"
        f"{tmdb_attribution()}"
    )
    return text


def consent_declined() -> str:
    return _blocks(
        "✅ تمام، مفيش أي حاجة اتحفظت.",
        "مش هنقدر نبعتلك تنبيهات من غير الموافقة.\nلو غيرت رأيك، اضغط الزرار تحت.",
    )


# ------------------------------------------------------------------ add watch
def choose_cinema() -> str:
    return _blocks(
        f"🎬 <b>اختار السينما</b>\n{DIVIDER}",
        "منين تحب نبدأ؟ 👀",
        _stack(
            "🏢 <b>فرع فوكس</b> — تختار الفرع اللي يناسبك.",
            "🏙️ <b>فرعين القاهرة</b> — الماظة + مول مصر.",
            "🌍 <b>كل فروع فوكس</b> — عين على كل حاجة.",
        ),
        "اختار من تحت.",
    )


def BTN_MORNING(count: int) -> str:
    return f"🌅 حفلات صباحية ({count})"


def BTN_EVENING(count: int) -> str:
    return f"🌙 حفلات مسائية ({count})"


def window_cutoff_text(hour: int) -> str:
    """Render the morning/evening split hour in Egyptian-Arabic 12-hour form."""

    period = "مساءً" if hour % 24 >= 12 else "صباحاً"
    value = hour % 12 or 12
    return f"{value} {period}"


def window_label(window: str, morning_end_hour: int = 17) -> str:
    cutoff = window_cutoff_text(morning_end_hour)
    return f"حفلات صباحية (قبل {cutoff})" if window == "morning" else f"حفلات مسائية (من {cutoff})"


def choose_window(movie: str, date: str, morning_end_hour: int = 17) -> str:
    cutoff = window_cutoff_text(morning_end_hour)
    return _blocks(
        f"🎬 <b>{esc(movie)}</b> · 📅 {relative_date(date)}\n{DIVIDER}",
        _stack(
            "الصبح ولا بالليل؟",
            f"🌅 <b>صباحي</b> — قبل {cutoff}",
            f"🌙 <b>مسائي</b> — من {cutoff}",
        ),
    )


def choose_seats(context: str = "") -> str:
    path = context or "عدد الكراسي"
    return _blocks(
        f"🪑 <b>محتاج كام كرسي؟</b>\n{DIVIDER}",
        f"<i>{esc(path)}</i>",
        "هبعتلك أول ما الكراسي المتاحة توصل للرقم ده أو أكتر 🎯",
        "اختار من تحت، أو اكتب عدد معين.",
    )


def seats_custom_prompt() -> str:
    return _blocks(
        f"🪑 <b>اكتب عدد الكراسي</b>\n{DIVIDER}",
        "اكتب رقم من <b>1</b> لـ <b>10</b> — وإحنا نشوف.",
    )


def seats_custom_invalid() -> str:
    return "اكتب رقم صحيح من 1 لـ 10، مثال: 3"


def required_seats_line(seats: int) -> str:
    return f"🪑 محتاج {_needed_seats(seats)}"


def seats_updated(seats: int) -> str:
    return f"✅ تم — هبعتلك لما يتوفر {_needed_seats(seats)} أو أكتر."


def seats_button(seats: int) -> str:
    return f"🪑 عدد الكراسي: {_needed_seats(seats)}"


def confirm_window(
    movie: str,
    date: str,
    window: str,
    branch_count: int,
    morning_end_hour: int = 17,
    required_seats: int = 1,
    scope: str | None = None,
) -> str:
    return _blocks(
        f"🎬 <b>{esc(movie)}</b> · 📅 {relative_date(date)}\n{DIVIDER}",
        f"{window_label(window, morning_end_hour)}\n"
        f"{_branches(branch_count)}\n"
        f"{required_seats_line(required_seats)}",
        f"هنراقب كل الحفلات المتاحة في الفترة دي في {branch_scope_label(scope)}،\n"
        "وأول ما حفلة جديدة تفتح أو كرسي يرجع هتوصلك رسالة.",
        "كل حاجة تمام؟ أكد لما تكون جاهز.",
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
        f"✅ <b>المراقبة شغالة</b>\n{DIVIDER}",
        f"{esc(movie)}\n"
        f"{relative_date(date)} · 🕐 {window_label(window, morning_end_hour)}\n"
        f"{branch_scope_label(scope)} ({_branches(branch_count)})",
        "أول ما يفتح حجز أو يظهر وقت جديد في الفترة دي،\nهتوصلك رسالة.",
    )


def confirm_follow_all(
    movie: str,
    branches: int,
    cinemas: int,
    required_seats: int = 1,
    supports_seats: bool = True,
    supports_seat_counts: bool = True,
    seat_note: str = "",
    scope: str | None = None,
) -> str:
    lines = [
        f"🎬 <b>متابعة الفيلم في {branch_scope_label(scope)}</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n🌍 {_branches(branches)}",
        "🔔 هنبعتلك عند أي تغيير في أي حفلة:\n"
        "• حفلة جديدة تتضاف\n"
        "• يوم جديد يفتح للحجز\n"
        "• الحجز يفتح\n"
        "• كراسي تتاح أو ترجع",
    ]
    if supports_seats and supports_seat_counts:
        lines.append(required_seats_line(required_seats))
    if not supports_seats:
        lines.append("ℹ️ فوكس مش بتوفر بيانات كراسي في الحفلات دي، فهنبلغك بالحفلات وفتح الحجز بس.")
    elif not supports_seat_counts:
        lines.append("ℹ️ الكراسي هتوصلك كإشعار إنها رجعت، من غير عدد.")
    elif seat_note:
        lines.append(f"ℹ️ {esc(seat_note)}")
    lines.append("كل حاجة تمام؟ أكد لما تكون جاهز.")
    return _blocks(*lines)


def follow_scope_label(branches: int) -> str:
    return f"{relative_date('*')} — {follow_branch_label(branches)} في فروع فوكس"


def watch_created_follow(
    movie: str,
    branches: int,
    cinemas: int,
    scope: str | None = None,
) -> str:
    return _blocks(
        f"✅ <b>المتابعة اشتغلت</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>",
        f"🌍 {_branches(branches)}",
        f"هنراقب كل حفلة في {branch_scope_label(scope)}.",
        "أول ما يحصل أي تغيير هتوصلك رسالة.",
        "تقدر تغيّر نوع التنبيه أو توقف المتابعة من <b>🎟️ مراقباتي</b>.",
    )


def no_showtimes_window(movie: str, date: str, scope: str | None = None) -> str:
    return _blocks(
        f"🍿 <b>مفيش حفلات</b>\n{DIVIDER}",
        f"مفيش حفلات لـ «<b>{esc(movie)}</b>» في {relative_date(date)} في {branch_scope_label(scope)}.",
        "جرّب يوم تاني أو فترة تانية.",
    )


def choose_branch() -> str:
    return _blocks(
        step_header(1, 4, "الفرع"),
        "🏢 <b>اختار الفرع</b>",
        "الفرع اللي قريب منك ولا اللي بتحبه أكتر؟ 😄",
        "أو من تحت: <b>🏙️ فرعين القاهرة فقط</b> أو <b>🌍 كل فروع فوكس</b>.",
    )


def choose_date(branch: str) -> str:
    return _blocks(
        step_header(2, 4, branch),
        "📅 <b>اختار اليوم</b>",
        "اليوم اللي يناسبك، وإحنا نلحق الحفلة 🗓️",
        "ولو اليوم اللي عايزه لسه مش نازل، عندنا زرار سحري 🆕 <b>راقب فتح يوم جديد</b>.",
    )


def choose_movie_new_day(branch: str) -> str:
    return _blocks(
        step_header(3, 4, "فتح يوم جديد"),
        "🆕 <b>اختار الفيلم</b>",
        f"هنراقب أول ما يوم جديد يفتح للحجز في <b>{esc(branch)}</b> 🗓️",
        "مش لاقيه؟ اضغط <b>🔎 دوّر بالاسم</b>.",
    )


def choose_movie(branch: str, date: str) -> str:
    path = f"{branch} › {relative_date(date)}"
    return _blocks(
        step_header(3, 4, path),
        "🎞️ <b>اختار الفيلم</b>",
        "الفيلم اللي على مزاجك 🍿",
        "مش لاقيه؟ اضغط <b>🔎 دوّر بالاسم</b>.",
    )


def search_choose_branch(query: str = "") -> str:
    head = step_header(2, 4, "بحث")
    if query:
        return _blocks(
            head,
            f"🔎 <b>بندور على «{esc(query)}»</b>",
            "اختار الفرع الأول، وإحنا نكمل البحث 🕵️",
        )
    return _blocks(head, "🔎 <b>بحث عن فيلم</b>", "اختار الفرع الأول، وإحنا نكمل البحث 🕵️")


def search_prompt(branch: str, date: str) -> str:
    path = f"{branch} › {relative_date(date)}"
    return _blocks(
        step_header(3, 4, path),
        "🔎 <b>اكتب اسم الفيلم</b>",
        "بالعربي أو الإنجليزي — زي ما تحب ✍️",
        "مش مشكلة لو فيه غلطة إملائية، جزء من الاسم يكفي.",
    )


def search_too_short() -> str:
    return "اكتب حرفين على الأقل عشان أقدر أدور 🔎"


def search_results(query: str, count: int, total: int) -> str:
    return _blocks(
        f"🔎 <b>نتائج البحث</b>\n{DIVIDER}",
        f"«<b>{esc(query)}</b>» — لقينا <b>{count}</b> من {_movies(total)}.",
        "اختار الفيلم اللي عايزه 🍿",
    )


def search_no_results(query: str, suggestions: list[str] | None = None) -> str:
    lines = [
        f"🍿 <b>مفيش نتيجة</b>\n{DIVIDER}",
        f"مفيش فيلم قريب من «<b>{esc(query)}</b>» في اليوم ده — يمكن مستخبي 🕵️",
    ]
    if suggestions:
        lines.append("قصدك واحدة من دول؟ اضغط عليها 👇")
    else:
        lines.append("جرّب جزء من الاسم،\nأو اكتبه بالإنجليزي،\nأو شوف كل الأفلام.")
    return _blocks(*lines)


def choose_showtime(movie: str, date: str, extra: str = "") -> str:
    path = f"{relative_date(date)} › {movie}"
    lines = [step_header(4, 4, path)]
    if extra:
        lines.append(extra)
    lines += [
        "🎟️ <b>اختار الحفلة</b>",
        "🟢 متاح · 🔴 محجوز · ⚪ لسه مفتحش",
        "الحفلة اللي تعجبك، وإحنا نمسك الباقي 🍿",
        "أو راقب مجموعة من تحت.",
    ]
    return _blocks(*lines)


def format_label(value: object) -> str:
    return _format_label(value)


def format_filtered(value: str | None) -> str:
    if value is None:
        return "بنعرض كل الفورمات 🎭"
    return f"بنعرض {esc(value)} بس 🎭"


def format_not_found() -> str:
    return "الفورمات ده مش متاح للحفلات المعروضة. جرّب فورمات تاني."


def showtime_button(time: str, hall: str, status: str, seats: int | None) -> str:
    if status == AVAILABLE:
        icon = "🟢"
    elif status == SOLD_OUT:
        icon = "🔴"
    else:
        icon = "⚪"
    label = f"{icon} {format_time(time)} · {esc(hall)}"
    if status == AVAILABLE and seats not in (None, ""):
        label += f" · {_seats(int(seats))}"
    return label


def confirm_watch(
    branch: str,
    date: str,
    movie: str,
    time: str,
    hall: str,
    status: str = "",
    required_seats: int = 1,
    supports_seats: bool = True,
    supports_seat_counts: bool = True,
    seat_note: str = "",
) -> str:
    if not supports_seats:
        note = "هنراقب الحفلة ونبعتلك أول ما يحصل جديد."
        seat_line = ""
    else:
        if status == SOLD_OUT:
            note = "الحفلة دي حجوزاتها مكتملة دلوقتي. هنراقبها ونبعتلك أول ما ترجع كراسي."
        elif status == NOT_AVAILABLE:
            note = "هنبعتلك أول ما الحجز يفتح."
        elif status == AVAILABLE:
            note = "الحفلة متاحة دلوقتي — تقدر تحجز فورًا، وهنراقبها كمان لو الكراسي فضيت."
        else:
            note = "هنراقب الحفلة ونبعتلك أول ما يحصل جديد."
        seat_line = (
            required_seats_line(required_seats) if supports_seat_counts else ""
        )
    return _blocks(
        f"🎬 <b>راجع المراقبة</b>\n{DIVIDER}",
        _stack(
            f"<b>{esc(movie)}</b>",
            f"{esc(branch)}",
            f"{relative_date(date)} · {format_time(time)} · {esc(hall)}",
        ),
        _stack(seat_line, note, f"ℹ️ {esc(seat_note)}" if seat_note else ""),
        "كل حاجة تمام؟ أكد لما تكون جاهز.",
    )


def no_data() -> str:
    return _blocks(
        f"⏳ <b>لسه بنجيب البيانات</b>\n{DIVIDER}",
        "السينما مش بترد دلوقتي.\nجرّب تاني بعد دقيقة 🙏",
    )


def loading_branches() -> str:
    return _blocks(
        f"⏳ <b>بجيب الفروع…</b>\n{DIVIDER}", "ثانية واحدة، بنجهّز الشاشة ☕"
    )


def loading_showtimes() -> str:
    return _blocks(
        f"⏳ <b>بجيب الحفلات من فروع فوكس…</b>\n{DIVIDER}",
        "بنشوف إيه الجديد — ممكن تاخد شوية ثواني ☕",
    )


def window_movie_prompt(scope: str | None = None) -> str:
    return _blocks(
        f"🔎 <b>اكتب اسم الفيلم</b>\n{DIVIDER}",
        f"اكتب اسم الفيلم اللي عايز تراقبه في {branch_scope_label(scope)} (عربي أو إنجليزي) ✍️",
    )


def choose_date_all_cinemas(scope: str | None = None) -> str:
    return _blocks(
        f"📅 <b>اختار اليوم</b>\n{DIVIDER}",
        f"اختار اليوم اللي عايز تراقب فيه في {branch_scope_label(scope)} 🗓️",
    )


def no_dates() -> str:
    return _blocks(
        f"📅 <b>مفيش أيام متاحة</b>\n{DIVIDER}",
        "الفرع ده لسه ما نزّلش أيام للحجز — واخد وقته ☕",
        "جرّب فرع تاني، أو استنى شوية وهنبلغك أول ما ينزل.",
    )


def no_movies() -> str:
    return _blocks(
        f"🎬 <b>الحجز لسه مفتحش</b>\n{DIVIDER}",
        "مفيش أفلام في اليوم ده دلوقتي — لسه بيجهّزوا 🍿",
        "جرّب يوم تاني، ولو الحفلات ظهرت هتلاقيها هنا.",
    )


def no_showtimes() -> str:
    return _blocks(
        f"🎟️ <b>مفيش حفلات</b>\n{DIVIDER}",
        "الحجز لسه مفتحش للفيلم ده في اليوم ده — يمكن بياخد نفس عميق 😮‍💨",
        "جرّب فيلم أو يوم تاني.",
    )


IMAX_LINES_AR = {
    FULL_70MM: "🎥 متصور بالكامل بكاميرات IMAX 70mm — يستاهل IMAX",
    PARTIAL_70MM: "🎥 أجزاء منه متصورة بكاميرات IMAX 70mm — يستاهل IMAX",
    CERTIFIED_DIGITAL: "🎥 متصور بكاميرات IMAX المعتمدة — يستاهل IMAX",
    PARTIAL_DIGITAL: "🎥 أجزاء منه متصورة بكاميرات IMAX المعتمدة",
    UNKNOWN: "🎥 مش معروف — مش في قائمة أفلام IMAX",
}


def imax_line(status: str | None) -> str:
    """Arabic line for the movie card, or an empty string when not looked up."""

    if not status:
        return ""
    return IMAX_LINES_AR.get(status, "🎥 مش في قائمة أفلام IMAX — غالبًا تكبير بس")


def movie_info(name: str, synopsis: str | None, facts: str = "", extra: str = "") -> str:
    lines = [f"🎬 <b>{esc(name)}</b>\n{DIVIDER}"]
    if facts:
        lines.append(facts)
    if extra:
        lines.append(extra)
    if synopsis:
        lines.append(f"<i>{esc(synopsis)}</i>")
    else:
        lines.append("<i>مفيش قصة متاحة للفيلم ده دلوقتي.</i>")
    return _blocks(*lines)


def confirm_movie_watch(
    branch: str,
    date: str,
    movie: str,
    count: int,
    statuses: list[str] | None = None,
    hall: str | None = None,
    required_seats: int = 1,
    supports_seats: bool = True,
    supports_seat_counts: bool = True,
    seat_note: str = "",
) -> str:
    states = statuses or []
    if not supports_seats:
        note = "هنراقب كل حفلات الفيلم ده في اليوم، ونبعتلك أول ما حفلة جديدة تنزل."
        seat_line = ""
    else:
        if states and all(state == "AVAILABLE" for state in states):
            note = "الحفلات متاحة دلوقتي، وهنراقب كل حفلة عشان لو كراسي ترجع."
        elif states and all(state == "SOLD_OUT" for state in states):
            note = "كل الحفلات محجوزة دلوقتي. هنراقبهم ونبعتلك أول ما ترجع كراسي."
        else:
            note = "هنراقب كل حفلات الفيلم ده في اليوم، ونبعتلك أول ما حجز يفتح أو ترجع كراسي."
        seat_line = (
            required_seats_line(required_seats) if supports_seat_counts else ""
        )
    ticket = f"🎟️ كل الحفلات ({count} حفلة)"
    if hall:
        ticket = f"🎭 {esc(hall)} — كل الحفلات ({count} حفلة)"
    return _blocks(
        f"🎬 <b>راجع مراقبة اليوم</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}\n{relative_date(date)}\n{ticket}",
        _stack(seat_line, note, f"ℹ️ {esc(seat_note)}" if seat_note else ""),
        "كل حاجة تمام؟ أكد لما تكون جاهز.",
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
        "أول ما أي حجز يفتح أو كراسي ترجع،\nهتوصلك رسالة."
        if supports_seats
        else "أول ما حفلة جديدة تنزل،\nهتوصلك رسالة."
    )
    return _blocks(
        f"✅ <b>المراقبة شغالة</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n"
        f"{esc(branch)}\n"
        f"{relative_date(date)}{format_text}\n"
        f"🎟️ كل الحفلات ({count} حفلة)",
        note,
        "تظبط نوع التنبيه من <b>⚙️ إعدادات التنبيه</b>.",
    )


def watch_created(branch: str, date: str, movie: str, time: str, hall: str) -> str:
    return _blocks(
        f"✅ <b>المراقبة شغالة</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n"
        f"{esc(branch)}\n"
        f"{relative_date(date)} · {format_time(time)}\n"
        f"{esc(hall)}",
        "أول ما يحصل جديد، هتوصلك رسالة.",
        "تظبط نوع التنبيه من <b>⚙️ إعدادات التنبيه</b>.",
    )


def confirm_all_dates(
    branch: str,
    movie: str,
    count: int,
    hall: str | None = None,
    required_seats: int = 1,
    supports_seats: bool = True,
    supports_seat_counts: bool = True,
    seat_note: str = "",
) -> str:
    format_text = f"\n🎭 {esc(hall)}" if hall else ""
    seat_line = (
        required_seats_line(required_seats)
        if supports_seats and supports_seat_counts
        else ""
    )
    return _blocks(
        f"🎬 <b>راجع مراقبة كل الأيام</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n"
        f"{esc(branch)}{format_text}\n"
        f"كل الأيام المتاحة دلوقتي ({_days(count)})",
        _stack(
            seat_line,
            "هنراقب كل يوم يفتح فيه الفيلم، وأي يوم جديد ينزل.",
            f"ℹ️ {esc(seat_note)}" if seat_note else "",
        ),
        "كل حاجة تمام؟ أكد لما تكون جاهز.",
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
        "أي يوم جديد ينزل أو كراسي ترجع،\nهتوصلك رسالة."
        if supports_seats
        else "أي يوم جديد ينزل،\nهتوصلك رسالة."
    )
    return _blocks(
        f"✅ <b>المراقبة شغالة</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}{format_text}\nكل الأيام المتاحة ({_days(count)})",
        note,
        "تظبط نوع التنبيه من <b>⚙️ إعدادات التنبيه</b>.",
    )


def confirm_new_day(branch: str, movie: str) -> str:
    return _blocks(
        f"🆕 <b>راجع مراقبة فتح يوم جديد</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}",
        "هنراقب أول ما يوم جديد يفتح للحجز للفيلم ده في الفرع ده.\n"
        "مش هتوصلك تنبيهات كراسي أو تغييرات تانية.",
        "كل حاجة تمام؟ أكد لما تكون جاهز.",
    )


def watch_created_new_day(branch: str, movie: str) -> str:
    return _blocks(
        f"✅ <b>مراقبة فتح الأيام شغالة</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}",
        "أول ما يوم جديد يفتح للحجز،\nهتوصلك رسالة.",
        "المراقبة مش هتتقفل تلقائيًا.\nهتفضل شغالة لحد ما توقفها.",
    )


def watch_converted_new_day(branch: str, movie: str) -> str:
    return _blocks(
        f"✅ <b>حوّلنا المراقبة لفتح يوم جديد</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}",
        "أول ما يوم جديد يفتح للحجز،\nهتوصلك رسالة.",
        "المراقبة مش هتتقفل تلقائيًا.\nهتفضل شغالة لحد ما توقفها.",
    )


def availability_now(
    sessions: list[tuple[str, str, str, int | None]],
    status: str = "",
    seats: int | None = None,
    required_seats: int = 1,
    scope: str = "showtime",
    supports_seats: bool = True,
    supports_seat_counts: bool = True,
) -> str:
    """Current seat availability plus a promise to keep watching.

    ``sessions`` is ``(time, hall, status, seats)`` per screening.  It is
    appended to the "watch created" card so a new watch never feels like a
    blind subscription: the user sees what is bookable right now and is told
    that the watcher keeps running for new seats.
    """

    session_lines: list[str] = []
    if sessions:
        for time, hall, state, count in sessions[:6]:
            session_lines.append(
                f"🕐 {format_time(time)} · {esc(hall)} — {_session_state(state, count, required_seats)}"
            )
        if len(sessions) > 6:
            session_lines.append(f"…و{_showtimes(len(sessions) - 6)} كمان")
    elif status:
        session_lines.append(_session_state(status, seats, required_seats))
    else:
        session_lines.append("مش قادرين نقرأ المتاح دلوقتي.")
    if scope == "movie_all_dates":
        promise = (
            "هنفضل مراقبين الفيلم ده في كل الأيام المتاحة.\n"
            "أول ما كراسي جديدة تتوفر أو حجز يفتح، هتوصلك رسالة فورًا."
        )
        if not supports_seat_counts:
            promise = (
                "هنفضل مراقبين الفيلم ده في كل الأيام المتاحة.\n"
                "أول ما حفلة جديدة تنزل أو كراسي ترجع، هتوصلك رسالة فورًا."
            )
        if not supports_seats:
            promise = (
                "هنفضل مراقبين الفيلم ده في كل الأيام المتاحة.\n"
                "أول ما حفلة جديدة تنزل أو يوم جديد يفتح، هتوصلك رسالة فورًا."
            )
    elif scope == "movie":
        promise = (
            "هنفضل مراقبين الفيلم ده في اليوم ده.\n"
            "أول ما كراسي جديدة تتوفر أو حجز يفتح، هتوصلك رسالة فورًا."
        )
        if not supports_seat_counts:
            promise = (
                "هنفضل مراقبين الفيلم ده في اليوم ده.\n"
                "أول ما حفلة جديدة تنزل أو كراسي ترجع، هتوصلك رسالة فورًا."
            )
        if not supports_seats:
            promise = (
                "هنفضل مراقبين الفيلم ده في اليوم ده.\n"
                "أول ما حفلة جديدة تنزل، هتوصلك رسالة فورًا."
            )
    else:
        promise = (
            "هنفضل مراقبين الحفلة دي.\nأول ما كراسي جديدة تتوفر أو حجز يفتح، هتوصلك رسالة فورًا."
        )
        if not supports_seat_counts:
            promise = (
                "هنفضل مراقبين الحفلة دي.\nأول ما كراسي ترجع، هتوصلك رسالة فورًا."
            )
        if not supports_seats:
            promise = "هنفضل مراقبين الحفلة دي.\nأول ما يحصل جديد، هتوصلك رسالة فورًا."
    return _blocks(
        "📊 <b>المتاح دلوقتي</b>",
        _stack(*session_lines),
        _stack(promise),
    )


def all_dates_unavailable() -> str:
    return _blocks(
        f"📅 <b>مفيش أيام متاحة</b>\n{DIVIDER}",
        "الفرع ده لسه ما نزّلش أيام للحجز — واخد وقته ☕",
        "جرّب يوم معيّن، أو استنى لما الحجز يفتح.",
    )


def watch_limit_reached(
    limit: int,
    supporter_limit: int = 10,
    min_amount: int = 50,
    is_supporter: bool = False,
) -> str:
    if is_supporter:
        return _blocks(
            f"⚠️ <b>وصلت للحد الأقصى</b>\n{DIVIDER}",
            f"عندك <b>{_watches(limit)}</b>.",
            "امسح مراقبة قديمة من <b>مراقباتي</b>\nعشان تضيف واحدة جديدة.",
        )
    return _blocks(
        f"⚠️ <b>وصلت للحد المجاني</b>\n{DIVIDER}",
        f"عندك <b>{_watches(limit)}</b>، وهو الحد المجاني.",
        f"لو عايز توصل لـ <b>{_watches(supporter_limit)}</b>،\n"
        "تقدر تدعم المشروع <b>مرة واحدة</b>\n"
        f"بحد أدنى <b>{min_amount} جنيه</b> من <b>ادعم المشروع</b> 💛",
        "أو امسح مراقبة قديمة من <b>مراقباتي</b>.",
    )


def watches_trimmed(removed: int, limit: int) -> str:
    return _blocks(
        f"✂️ <b>ظبطنا مراقباتك</b>\n{DIVIDER}",
        f"شيلنا {_watches(removed)} عشان الحد الجديد بقى <b>{_watches(limit)}</b>.",
        "المراقبات الأقرب في المواعيد فضلت معاك،\n"
        "وتقدر تضيف غيرها من <b>ادعم المشروع</b> أو تمسح وتضيف من جديد.",
    )


def duplicate_watch() -> str:
    return _blocks(
        f"👌 <b>المراقبة دي عندك بالفعل</b>\n{DIVIDER}",
        "مفيش داعي تكررها — هنبعتلك أول ما يحصل جديد 🔔",
    )


# ------------------------------------------------------------------- my watches
def no_watches() -> str:
    return _blocks(
        f"🍿 <b>مفيش مراقبات لسه</b>\n{DIVIDER}",
        "لسه البداية — ضيف أول مراقبة، وإحنا نمسك المتابعة عنك 👀",
        "هنبعتلك أول ما الحجز يفتح أو كرسي يرجع.",
        "اضغط <b>🎯 ضيف مراقبة</b> من تحت.",
    )


def watches_retention_note(days: int) -> str:
    return f"<i>🧹 المراقبات بتتشال لوحدها بعد {_days(days)} من بداية الحفلة.</i>"


def watches_group(date: str) -> str:
    if date == "*":
        return "📅 <b>كل الأيام المتاحة</b>"
    return f"📅 <b>{relative_date(date)}</b>"


def confirm_delete_all(count: int) -> str:
    return _blocks(
        f"🗑️ <b>متأكد؟</b>\n{DIVIDER}",
        f"هنمسح <b>{_active_watches(count)}</b> — ومش هينفع نرجّعهم.",
        "لو حبيت تراقبهم تاني، هتبدأ من الأول.",
    )


def confirm_remove_watch(movie: str, when: str) -> str:
    return _blocks(
        f"❌ <b>نشيل المراقبة دي؟</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(when)}",
        "مش هتوصلك تنبيهات عنها تاني.",
    )


def watches_page_title(count: int) -> str:
    return f"🎟️ <b>مراقباتي</b> · {_active_watches(count)}"


def watch_mode_label(mode: str | None) -> str:
    return {
        "seats": "لما كراسي تتاح أو ترجع",
        "showtimes": "لما حفلة جديدة تنزل",
        "opening": "لما الحجز يفتح",
        "new_date": "لما يوم جديد يفتح للحجز",
    }.get(mode or "all", "كل التنبيهات")


def watch_mode_hint(mode: str | None) -> str:
    return {
        "seats": "أول ما كراسي تتاح في حفلة، أو ترجع بعد ما كانت خلصت.",
        "showtimes": "أول ما يتضاف وقت جديد ليوم معروض بالفعل.",
        "opening": "أول ما حفلة متقفلة تبقى قابلة للحجز.",
        "new_date": "أول ما يوم كامل جديد يفتح للحجز.",
    }.get(mode or "all", "كل اللي فوق.")


def seat_data_note(provider: str | None = None) -> str:
    """Explain what seat information this cinema actually publishes."""

    code = (provider or "").strip().lower()
    if code == "vox":
        return ""
    if code == "all":
        return (
            "الكراسي بتختلف حسب السينما: VOX بعدد، رينيسانس بحالة الحفلة، "
            "وبريمير بدون بيانات كراسي."
        )
    if code == "renaissance":
        return "رينيسانس بتقولنا لما حفلة ترجع متاحة، بس مش بتوفر عدد الكراسي."
    return "السينما دي مش بتوفر بيانات كراسي، فهنبلغك بالحفلات وفتح الحجز بس."


def seat_data_summary() -> str:
    return "• <b>فوكس</b>: عدد الكراسي متاح، وتقدر تحدد أقل عدد تحتاجه."


def watch_row(
    branch: str,
    date: str,
    movie: str,
    time: str,
    hall: str,
    status: str,
    seats: int | None,
    mode: str | None = "all",
    snoozed_until: str | None = None,
    scope: str | None = "showtime",
    provider: str = "vox",
    required_seats: int = 1,
) -> str:
    state = STATUS_LABELS_AR.get(str(status or "").upper(), "مش معروف")
    if seats not in (None, ""):
        state = f"{state} · {_seats(int(seats))}"
    scope = scope or "showtime"
    format_text = f" · {esc(hall)}" if hall and hall != "*" else ""
    if scope == "movie_all_dates" and (mode or "all") == "new_date":
        ticket = "🆕 فتح يوم جديد"
    elif scope == "movie_all_dates":
        ticket = f"📅 كل الأيام المتاحة · كل الحفلات{format_text}"
    elif scope == "movie":
        ticket = f"🎟️ كل الحفلات{format_text} · {esc(state)}"
    else:
        ticket = f"🕐 {format_time(time)}{format_text} · {esc(state)}"
    mode_text = watch_mode_label(mode)
    # Only seat alerts use the threshold; other modes would show noise.
    if (mode or "all") in {"all", "seats"} and int(required_seats) > 1:
        mode_text += f" · 🪑 {_needed_seats(required_seats)}"
    lines = [
        f"🎬 <b>{esc(movie)}</b>",
        f"🏢 {cinema_name(provider)} · {esc(branch)} · {relative_date(date)}",
        ticket,
        f"🔔 {mode_text}",
    ]
    if snoozed_until:
        lines.append("⏸️ التنبيهات متأجلة")
    return _stack(*lines)


def watch_detail(
    branch: str,
    date: str,
    movie: str,
    time: str,
    hall: str,
    mode: str | None,
    snoozed_until_text: str | None = None,
    scope: str | None = "showtime",
    provider: str = "vox",
    required_seats: int = 1,
    supports_seats: bool = True,
    supports_seat_counts: bool = True,
    seat_note: str = "",
) -> str:
    snooze = (
        f"⏸️ متأجل لحد {esc(snoozed_until_text)}" if snoozed_until_text else "⏰ مفيش تأجيل"
    )
    scope = scope or "showtime"
    format_text = f" — {esc(hall)}" if hall and hall != "*" else ""
    if scope == "movie_all_dates" and (mode or "all") == "new_date":
        ticket = "🆕 فتح يوم جديد"
    elif scope == "movie_all_dates":
        ticket = f"📅 كل الأيام المتاحة — كل الحفلات{format_text}"
    elif scope == "movie":
        ticket = f"🎟️ كل الحفلات{format_text}"
    else:
        ticket = f"🕐 {format_time(time)}{format_text}"
    return _blocks(
        f"⚙️ <b>إعدادات المراقبة</b>\n{DIVIDER}",
        _stack(
            f"🎬 <b>{esc(movie)}</b>",
            f"🏢 {cinema_name(provider)} · {esc(branch)} · {relative_date(date)}",
            ticket,
        ),
        _stack(
            f"🔔 التنبيهات: <b>{watch_mode_label(mode)}</b>",
            f"🪑 بننبّهك عند: <b>{_needed_seats(required_seats)} أو أكتر</b>"
            if supports_seats
            and supports_seat_counts
            and (mode or "all") in {"all", "seats"}
            else "",
            snooze,
            f"ℹ️ {esc(seat_note)}" if seat_note else "",
        ),
        "اختار من تحت.",
    )


def watch_modes(
    movie: str,
    branch: str,
    date: str,
    scope: str | None = "showtime",
    supports_seats: bool = True,
    seat_note: str = "",
) -> str:
    """Explain the alert types before the user picks one."""

    lines = [
        f"🔔 <b>نوع التنبيه</b>\n{DIVIDER}",
        _stack(f"<b>{esc(movie)}</b>", f"{esc(branch)} · {relative_date(date)}"),
    ]
    types = ["اختار إيه اللي يوصلك:"]
    if supports_seats:
        types.append(f"🪑 <b>لما كراسي تتاح أو ترجع</b> — {watch_mode_hint('seats')}")
    if seat_note:
        types.append(f"ℹ️ <i>{esc(seat_note)}</i>")
    types.extend(
        [
            f"🕐 <b>لما حفلة جديدة تنزل</b> — {watch_mode_hint('showtimes')}",
            f"🎫 <b>لما الحجز يفتح</b> — {watch_mode_hint('opening')}",
        ]
    )
    if (scope or "showtime") == "movie_all_dates":
        types.append(f"📅 <b>لما يوم جديد يفتح للحجز</b> — {watch_mode_hint('new_date')}")
    types.append(f"🔔 <b>كل التنبيهات</b> — {watch_mode_hint('all')}")
    lines.append(_stack(*types))
    return _blocks(*lines)


def watch_reminder(
    movie: str,
    branch: str,
    date: str,
    time: str,
    hall: str,
    status: str,
    seats: int | None,
    scope: str | None = "showtime",
    mode: str | None = None,
) -> str:
    state = STATUS_LABELS_AR.get(str(status or "").upper(), "مش معروف")
    if seats not in (None, ""):
        state = f"{state} · {_seats(int(seats))}"
    scope = scope or "showtime"
    format_text = f" — {esc(hall)}" if hall and hall != "*" else ""
    if scope == "movie_all_dates" and (mode or "all") == "new_date":
        ticket = "🆕 فتح يوم جديد"
    elif scope == "movie_all_dates":
        ticket = f"🎟️ كل الأيام المتاحة — كل الحفلات{format_text}"
    elif scope == "movie":
        ticket = f"🎟️ كل الحفلات{format_text}"
    else:
        ticket = f"🕐 {format_time(time)}{format_text}"
    lines = [
        f"⏰ <b>تذكير بالمراقبة اللي طلبتها</b>\n{DIVIDER}",
        _rtl(f"🎬 <b>{esc(movie)}</b>"),
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 {relative_date(date)}",
            ticket,
        ),
    ]
    if scope != "movie_all_dates":
        lines.append(_rtl(f"📊 الحالة دلوقتي: {esc(state)}"))
    lines.append(_rtl("دي آخر حالة وصلتنا — تقدر تفتح الصفحة وتشوف بنفسك."))
    return _blocks(*lines)


def watch_snoozed(until_text: str) -> str:
    return f"⏰ هسكت التنبيهات لحد <b>{esc(until_text)}</b>، وبعدها هفكّرك."


def watch_unsnoozed() -> str:
    return "✅ التنبيهات رجعت شغالة."


def watch_removed_from_alert() -> str:
    return "✅ شيلنا المراقبة. مش هتوصلك تنبيهات عنها تاني."


def watch_mode_set(mode: str | None) -> str:
    return f"✅ التنبيهات بقت: <b>{watch_mode_label(mode)}</b>"


def watch_removed() -> str:
    return "✅ المراقبة اتشالت."


def all_watches_removed() -> str:
    return "✅ مسحنا كل المراقبات."


def watch_expired_summary(items: list[str], more: int = 0) -> str:
    total = len(items) + more
    lines = [f"🧹 <b>شيلنا {_watches(total)} حفلاتهم بدأت</b>\n{DIVIDER}"]
    lines.extend(f"• {item}" for item in items)
    if more:
        lines.append(f"• وكمان {_watches(more)}")
    lines += [
        "المراقبات دي حفلاتها بدأت، فمش هينفع نبعت تنبيهات عنها تاني.",
        "لو حابب تراقب حفلة جديدة، اضغط <b>➕ ضيف مراقبة</b>.",
    ]
    return _blocks(*lines)


def watch_expired_row(movie: str, branch: str, date: str, showtime: str) -> str:
    when = relative_date(date)
    if showtime and showtime != "*":
        when = f"{when} — {format_time(showtime)}"
    return f"<b>{esc(movie)}</b> — {esc(branch)} — {when}"


# --------------------------------------------------------------------- alerts
def alert_booking_opened(
    movie: str,
    hall: str,
    time: str,
    branch: str,
    seats: int | None,
    date: str,
    opened_date: str | None = None,
) -> str:
    return _blocks(
        f"🎟️ <b>الحجز فتح للحفلة دي</b>\n{DIVIDER}",
        _rtl(f"🎬 <b>{esc(movie)}</b>"),
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 العرض: {relative_date(date)}",
            f"🕐 {format_time(time)} · {esc(hall)}",
            f"🪑 {_seats_state(seats)}" if seats else "",
        ),
        _rtl("الحفلة بقت متاحة للحجز. دوس على الزرار تحت واختار كرسيك قبل ما تتكمل."),
    )


def alert_seats_available(
    movie: str,
    hall: str,
    time: str,
    branch: str,
    seats: int | None,
    date: str,
    previous_status: str | None = None,
) -> str:
    seat_text = _seats_state(seats) if seats else "كراسي"
    came_back = previous_status == SOLD_OUT
    title = (
        "🪑 <b>كراسي رجعت في حفلة</b>"
        if came_back
        else "🪑 <b>كراسي متاحة دلوقتي</b>"
    )
    if came_back and seats:
        body = (
            f"الحفلة كانت كاملة، ودلوقتي بقى فيها <b>{seat_text}</b>. "
            "احجز قبل ما تتقفل تاني."
        )
    elif came_back:
        body = "الحفلة كانت كاملة، ودلوقتي رجعت لها كراسي. احجز قبل ما تتقفل تاني."
    elif seats:
        body = f"بقى فيه <b>{seat_text}</b> للحفلة دي. اختار كرسيك من الزرار تحت."
    else:
        body = "فيه كراسي متاحة للحفلة دي دلوقتي. افتح الصفحة واختار كرسيك."
    return _blocks(
        f"{title}\n{DIVIDER}",
        _rtl(f"🎬 <b>{esc(movie)}</b>"),
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 {relative_date(date)}",
            f"🕐 {format_time(time)} · {esc(hall)}",
        ),
        _rtl(body),
    )


def alert_movie_booking_opened(
    movie: str,
    branch: str,
    date: str,
    times: list[str],
    seats: int | None = None,
    opened_date: str | None = None,
) -> str:
    times_text = _times_list(times)
    return _blocks(
        f"🎟️ <b>الحجز فتح لحفلات الفيلم</b>\n{DIVIDER}",
        _rtl(f"🎬 <b>{esc(movie)}</b>"),
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 العرض: {relative_date(date)}",
            f"🕘 {times_text}" if times_text else "",
            f"🪑 {_seats_state(seats)}" if seats else "",
        ),
        _rtl("الحفلات دي بقت متاحة للحجز. دوس تحت واختار الحفلة اللي تناسبك."),
    )


def alert_movie_seats_available(
    movie: str,
    branch: str,
    date: str,
    times: list[str],
    seats: int | None = None,
    previous_status: str | None = None,
) -> str:
    times_text = _times_list(times)
    came_back = previous_status == SOLD_OUT
    title = (
        "🪑 <b>كراسي رجعت في حفلات الفيلم</b>"
        if came_back
        else "🪑 <b>كراسي متاحة في حفلات الفيلم</b>"
    )
    if came_back:
        body = "الحفلات دي كانت كاملة، ودلوقتي رجعت لها كراسي. اختار حفلتك من الزرار تحت."
    else:
        body = "بقى فيه كراسي متاحة في حفلات الفيلم ده. اختار حفلتك من الزرار تحت."
    return _blocks(
        f"{title}\n{DIVIDER}",
        _rtl(f"🎬 <b>{esc(movie)}</b>"),
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 {relative_date(date)}",
            f"🕘 {times_text}" if times_text else "",
            f"🪑 {_seats_state(seats)}" if seats else "",
        ),
        _rtl(body),
    )


def _hall_heading(hall: str | None) -> str:
    label = (hall or "").strip()
    if not label or label == "*":
        return "العرض"
    return format_label(label)


def _after_midnight(value: str) -> bool:
    head = (value or "").strip().split(":", 1)[0]
    return head.isdigit() and int(head) < 6


def _all_times(times: list[str] | tuple[str, ...]) -> str:
    """Every showtime of one hall, with no cap and no "and N more" tail."""

    return f" {_RLM}·{_RLM} ".join(_ltr_time(value) for value in times)


def session_button_label(time: str, hall: str | None = None) -> str:
    """One compact, direction-safe label for a per-showtime booking button."""

    clock = format_clock(time)
    if _after_midnight(time):
        clock = f"{clock} 🌙"
    label = (hall or "").strip()
    text = f"{format_label(label)} · {clock}" if label and label != "*" else clock
    return f"{_LRI}{text}{_PDI}"


def alert_new_date(
    movie: str,
    branch: str,
    date: str,
    groups: list[tuple[str | None, list[str]]],
) -> str:
    total = sum(len(times) for _, times in groups)
    summary = ""
    if len(groups) > 1:
        summary = _rtl(
            f"🎭 {_count(len(groups), 'قاعة', 'قاعتين', 'قاعات', 'قاعة')}"
            f" {_RLM}·{_RLM} 🎟️ {_showtimes(total)}"
        )
    halls = [
        _stack(
            f"🎭 <b>{_ltr(_hall_heading(hall))}</b>",
            f"🕘 {_all_times(times)}" if times else "",
        )
        for hall, times in groups
    ]
    return _blocks(
        f"{_RLM}📅 <b>يوم جديد فتح للحجز</b>\n{DIVIDER}",
        _rtl(f"🎬 <b>{esc(movie)}</b>"),
        _stack(
            f"🏢 {_ltr(branch)}",
            f"📅 {relative_date(date)}",
        ),
        summary,
        *halls,
        _rtl("🎟️ كل حفلة ليها زرارها تحت — دوس على الميعاد اللي يعجبك."),
    )


def alert_new_showtimes(
    movie: str,
    branch: str,
    date: str,
    times: list[str],
    seats: int | None = None,
) -> str:
    times_text = _times_list(times)
    return _blocks(
        f"🕐 <b>حفلات جديدة ظهرت</b>\n{DIVIDER}",
        _rtl(f"🎬 <b>{esc(movie)}</b>"),
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 {relative_date(date)}",
            f"🕘 {times_text}" if times_text else "",
            f"🪑 {_seats_state(seats)}" if seats else "",
        ),
        _rtl("المواعيد دي بقت متاحة للحجز. دوس تحت وشوف كل الحفلات واختار اللي يناسبك."),
    )


def duration_label(minutes: int | None) -> str:
    if not minutes:
        return ""
    hours, mins = divmod(int(minutes), 60)
    if hours and mins:
        return f"{_hours_label(hours)} و{mins} دقيقة"
    if hours:
        return _hours_label(hours)
    return f"{mins} دقيقة"


def _hours_label(hours: int) -> str:
    if hours == 1:
        return "ساعة"
    if hours == 2:
        return "ساعتين"
    if 3 <= hours <= 10:
        return f"{hours} ساعات"
    return f"{hours} ساعة"


def movie_facts(
    duration_minutes: int | None = None,
    rating: str | None = None,
    language: str | None = None,
) -> str:
    parts: list[str] = []
    duration = duration_label(duration_minutes)
    if duration:
        parts.append(f"⏱️ {duration}")
    if rating:
        parts.append(f"🔞 {esc(rating)}")
    if language:
        parts.append(f"🗣️ {esc(language)}")
    return " · ".join(parts)


def synopsis_line(text: str | None, limit: int = 220) -> str:
    """A short, readable plot line for a single-movie card."""

    value = (text or "").strip()
    if not value:
        return ""
    if len(value) > limit:
        cut = value[:limit].rsplit(" ", 1)[0].rstrip(" ,.;،")
        value = f"{cut}…"
    return f"📝 <i>{esc(value)}</i>"


def alert_footer() -> str:
    return "🔔 تنبيه من مراقبة طلبتها · إحنا بنبلغك بالتغيير بس، والحجز على موقع السينما."


def alert_followup(previous_clock: str) -> str:
    """Say plainly that this is a newer alert about the same film."""

    return _rtl(
        "🔁 <b>إشعار جديد عن نفس الفيلم</b>\n"
        f"آخر إشعار كان الساعة {previous_clock} — التفاصيل اللي تحت أحدث."
    )


def alert_sent_at(clock: str) -> str:
    """One small timestamp that tells two similar cards apart."""

    return _rtl(f"🕒 إشعار الساعة {clock}")


# ------------------------------------------------------------------- settings
def delivery_label(mode: str | None) -> str:
    return "ملخص كل ساعة" if (mode or "instant").lower() == "hourly" else "فوري"


def delivery_text(current: str | None = None) -> str:
    return _blocks(
        f"⏱️ <b>طريقة إرسال تنبيهات الأفلام</b>\n{DIVIDER}",
        _stack(
            "<b>⚡ فوري</b> — كل فيلم أو يوم أو حفلة جديدة توصلك على طول.",
            "<b>🕐 ملخص كل ساعة</b> — رسالة واحدة كل ساعة بكل الجديد.",
        ),
        "تنبيهات المراقبات اللي بتعملها بنفسك بتوصل فورًا في كل الحالات.",
        f"الحالي: <b>{delivery_label(current)}</b>",
    )


def settings_text(discovery_enabled: bool, language: str | None = None) -> str:
    hint = (
        ""
        if discovery_enabled
        else "💡 <i>فعّل تنبيهات الأفلام والمواعيد عشان يوصلك أي فيلم أو يوم أو حفلة جديدة أول ما تنزل.</i>"
    )
    return _blocks(
        f"⚙️ <b>الإعدادات</b>\n{DIVIDER}",
        _stack(
            f"🍿 تنبيهات الأفلام والمواعيد: {'مفعلة ✅' if discovery_enabled else 'مقفولة ⛔'}",
            hint,
            "🔔 نوع تنبيه كل متابعة بتظبطه من صفحة المراقبة نفسها.",
            f"🗣️ اللغة: {'العربية' if (language or 'ar') == 'ar' else 'English'}",
        ),
        version_line(),
    )


def advanced_settings_text(
    branch_count: int, delivery: str | None = "instant", cairo_only: bool = False
) -> str:
    if branch_count == 0:
        branches = "كل فروع فوكس"
    elif cairo_only:
        branches = "فرعين القاهرة فقط"
    else:
        branches = _branches(branch_count)
    return _blocks(
        f"⚙️ <b>خيارات متقدمة</b>\n{DIVIDER}",
        _stack("<b>📍 فروع فوكس المفضلة</b>", f"الحالي: {esc(branches)}"),
        _stack("<b>⏱️ طريقة الإرسال</b>", f"الحالي: {delivery_label(delivery)}"),
        "ℹ️ تنبيهات الكراسي شغالة دايمًا، وكل متابعة تقدر تظبط نوع التنبيه بتاعها.",
        version_line(),
    )


def choose_branches_text() -> str:
    return _blocks(
        f"🏢 <b>اختار فروع فوكس</b>\n{DIVIDER}",
        "منين تحب توصلك تنبيهات الأفلام والمواعيد؟ 🔔",
        _stack(
            "🏢 <b>فرع أو أكتر</b> — على مزاجك.",
            "🏙️ <b>فرعين القاهرة فقط</b> — الماظة + مول مصر.",
            "🌍 <b>كل فروع فوكس</b> — كل حاجة، أول بأول.",
        ),
        "اختار من تحت.",
    )


# -------------------------------------------------------------------- support
def support_text(
    limit: int = 10,
    min_amount: int = 50,
    is_supporter: bool = False,
    current_limit: int = 2,
) -> str:
    if is_supporter:
        status = _stack(
            "إنت داعم للمشروع بالفعل 💛",
            f"حد مراقباتك الحالي <b>{_watches(current_limit)}</b>.",
            "تقدر تدعم تاني وقت ما تحب.",
        )
    else:
        status = _stack(
            "سينما رادار مجاني للكل 🍿",
            "وكل مستخدم عنده <b>مراقبتين</b> مجانًا.",
        )
    return _blocks(
        f"💛 <b>ادعم المشروع</b>\n{DIVIDER}",
        status,
        _stack(
            f"دعم اختياري بحد أدنى <b>{min_amount} جنيه</b> لكل مرة،",
            f"ويبقى حد مراقباتك <b>{_watches(limit)}</b> دايمًا.",
            "مش اشتراك شهري، ومفيش أي ضغط 🙌",
        ),
        _stack(
            "حوّل فودافون كاش أو إنستاباي،",
            "وابعت صورة الإثبات أو رقم العملية.",
            "الأدمن بيراجع ويوافق.",
        ),
        "اختار طريقة الدعم من تحت.",
    )


def support_manual_text(method: str, account: str, min_amount: int = 50, limit: int = 10) -> str:
    name = "فودافون كاش" if method == "vodafone_cash" else "إنستاباي"
    target = "رقم فودافون كاش" if method == "vodafone_cash" else "حساب إنستاباي"
    return _blocks(
        f"💛 <b>دعم عن طريق {name}</b>\n{DIVIDER}",
        _stack(
            f"حوّل على {target} ده:",
            f"<code>{esc(account)}</code>",
        ),
        f"الحد الأدنى <b>{min_amount} جنيه</b> — مش اشتراك.",
        _stack(
            "بعد التحويل اضغط <b>✅ حوّلت</b>،",
            "وابعت صورة التحويل أو رقم العملية.",
            f"الأدمن هيراجع، ولو اتقبل حدك هيبقى <b>{_watches(limit)}</b>.",
        ),
        "⚠️ <i>التحويل مش بيتفعّل تلقائيًا.</i>",
    )


def support_ask_amount(min_amount: int = 50) -> str:
    return _blocks(
        f"💰 <b>المبلغ اللي حوّلته كام؟</b>\n{DIVIDER}",
        f"الحد الأدنى <b>{min_amount} جنيه</b>.",
        "اختار المبلغ من تحت،\nأو اكتبه بالأرقام (مثال: 75).",
    )


def support_amount_invalid() -> str:
    return "اكتب مبلغ صحيح بالأرقام، مثال: 50 🙏"


def support_custom_amount_prompt() -> str:
    return _blocks(
        "✍️ <b>اكتب المبلغ</b>",
        "حوّلت كام؟ ابعت الرقم بس (مثال: 75) 💰",
    )


def support_below_minimum_warning() -> str:
    return "⚠️ المبلغ أقل من الحد الأدنى — هيتحول للأدمن وهو يقرر."


def support_ask_proof(method: str) -> str:
    name = "فودافون كاش" if method == "vodafone_cash" else "إنستاباي"
    return _blocks(
        f"📸 <b>إثبات تحويل {name}</b>\n{DIVIDER}",
        _stack(
            "ابعت صورة التحويل أو رقم العملية.",
            "لو الصورة عندك كمستند، ابعتها زي ما هي.",
        ),
        "لو مش عايز تكمل، اضغط <b>إلغاء</b>.",
    )


def support_proof_received() -> str:
    return _blocks(
        f"✅ <b>الإثبات وصل</b>\n{DIVIDER}",
        "بعتناه للأدمن للمراجعة، وهتوصلك رسالة أول ما يتراجع 🙌",
    )


def support_approved(amount: float | None = None, limit: int = 10) -> str:
    amount_text = f" ({amount:g} جنيه)" if amount else ""
    return _blocks(
        f"✅ <b>تم تأكيد دعمك{amount_text}</b>\n{DIVIDER}",
        f"شكرًا لدعمك 💛\nحد المراقبات بقى <b>{_watches(limit)}</b> — استمتع 🍿",
    )


def support_rejected() -> str:
    return _blocks(
        f"❌ <b>الإثبات مش واضح</b>\n{DIVIDER}",
        "التحويل مش مكتمل أو الصورة مش واضحة.",
        "تقدر تبعته تاني من شاشة <b>ادعم المشروع</b>.",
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
        _stack(
            "اختار نوع الرسالة الأول،",
            "وبعدها اكتب تفاصيلك في رسالة واحدة.",
        ),
        _stack(
            "كل رسالة بتوصل للأدمن،",
            "وبتساعدنا نطوّر البوت 💛",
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
        "اكتب رأيك أو اقتراحك في رسالة واحدة.",
    )


def feedback_thanks() -> str:
    return _blocks(
        f"✅ <b>وصلنا رأيك</b>\n{DIVIDER}",
        "شكراً إنك ساعدتنا نطوّر البوت 💛\nرأيك بجد بيفرق معانا.",
    )


def feedback_too_soon() -> str:
    return "وصلنا رأيك قريب 🙏 جرّب تاني بعد ساعة."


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


# ------------------------------------------------------------------ discovery
# Telegram renders captions in an automatic direction.  Starting every Arabic
# line with an RLM keeps punctuation and emojis in the right place, and Latin
# branch names / times are wrapped in an LTR isolate so they never drag the
# surrounding Arabic letters or numbers into the wrong order.
_RLM = "\u200f"
_LRI = "\u2066"
_PDI = "\u2069"


def _rtl(line: str) -> str:
    if not line or line.startswith(_RLM):
        return line
    return f"{_RLM}{line}"


def _ltr(value: str) -> str:
    text = esc(value)
    if any("\u0600" <= char <= "\u06ff" for char in text):
        return text
    return f"{_LRI}{text}{_PDI}"


def _blocks(*blocks: str) -> str:
    """Join sections with one blank line, the same rhythm on every screen."""

    return "\n\n".join(block for block in blocks if block)


def _stack(*lines: str) -> str:
    """Stack related lines tight, one fact per line, with no gaps between them."""

    return "\n".join(_rtl(line) for line in lines if line)


def _cinema_line(branch: str, provider: str | None = None) -> str:
    """Cinema brand and branch on one readable, correctly ordered line."""

    return _rtl(f"🏢 <b>{cinema_name(provider)}</b> · {_ltr(branch)}")


def _place(movie: str, branch: str, provider: str | None) -> str:
    return _blocks(
        _rtl(f"🎬 <b>{esc(movie)}</b>"),
        _cinema_line(branch, provider),
    )


def discovery_new_movie(
    movie: str,
    branch: str,
    date: str | None,
    hall: str | None,
    provider: str | None = None,
    seats: int | None = None,
) -> str:
    return _blocks(
        _rtl("🍿 <b>فيلم جديد بدأ حجزه</b>"),
        _rtl(DIVIDER),
        _place(movie, branch, provider),
        _rtl(f"📅 من {relative_date(date)}") if date else "",
        _rtl(f"🎭 {esc(hall)}") if hall else "",
        _rtl(f"🪑 {_seats_state(seats)}") if seats else "",
        _rtl("✨ <i>أول حفلاته نزلت على الموقع — تقدر تحجز من دلوقتي.</i>"),
    )


def discovery_new_date(
    movie: str,
    branch: str,
    date: str,
    provider: str | None = None,
    hall: str | None = None,
    seats: int | None = None,
) -> str:
    return _blocks(
        _rtl("📅 <b>يوم جديد فتح للحجز</b>"),
        _rtl(DIVIDER),
        _place(movie, branch, provider),
        _rtl(f"📅 من {relative_date(date)}"),
        _rtl(f"🎭 {esc(hall)}") if hall else "",
        _rtl("🎟️ <i>الحجز بقى متاح ليوم جديد بالكامل — اختار حفلتك من الزرار تحت.</i>"),
    )


def discovery_new_showtimes(
    movie: str,
    branch: str,
    date: str,
    times: list[str],
    provider: str | None = None,
    hall: str | None = None,
    seats: int | None = None,
) -> str:
    joined = _times_list(times, limit=6)
    return _blocks(
        _rtl("🎟️ <b>حفلات جديدة نزلت</b>"),
        _rtl(DIVIDER),
        _place(movie, branch, provider),
        _rtl(f"📅 {relative_date(date)}"),
        _rtl(f"🎭 {esc(hall)}") if hall else "",
        _rtl(f"🕘 {joined}"),
        _rtl(f"🪑 {_seats_state(seats)} في أول حفلة") if seats else "",
        _rtl("🍿 <i>المواعيد دي بقت متاحة للحجز — اختار الحفلة اللي تناسبك.</i>"),
    )


def discovery_new_format(
    branch: str,
    date: str,
    formats: list[str],
    previous: list[str],
    sessions: list[tuple[str, str]],
    provider: str | None = None,
) -> str:
    new = " · ".join(esc(_format_label(key)) for key in formats)
    old = " · ".join(esc(_format_label(key)) for key in previous)
    shown = sessions[:5]
    lines = [_rtl(f"🎬 {esc(name)} — {_ltr_time(time)}") for name, time in shown]
    hidden = len(sessions) - len(shown)
    if hidden > 0:
        lines.append(_rtl(f"➕ {_more_showtimes(hidden)}"))
    return _blocks(
        _rtl("🎭 <b>نوع حفلة جديد</b>"),
        _rtl(DIVIDER),
        _cinema_line(branch, provider),
        _rtl(f"📅 {relative_date(date)}"),
        _rtl(f"✨ النوع الجديد: {new}"),
        _rtl(f"🎟️ كان متاح قبل كده: {old}") if old else "",
        _stack("🎬 الحفلات الجديدة", *lines) if lines else "",
        _rtl("🏁 <i>ده يوم كان معروض بالفعل، والنوع ده اتضاف عليه دلوقتي.</i>"),
    )


def _ltr_time(value: str) -> str:
    return f"{_LRI}{format_time(value)}{_PDI}"


def _more_showtimes(value: int) -> str:
    """The tail of a capped time list, in natural Egyptian Arabic."""

    if value == 1:
        return "وحفلة كمان"
    return f"و{_count(value, 'حفلة', 'حفلتين', 'حفلات', 'حفلة')} كمان"


def _times_list(times: list[str] | tuple[str, ...], limit: int = 4) -> str:
    """Show a few showtimes and say exactly how many are left.

    A big alert should stay scannable: the remaining times sit behind the
    "see all showtimes" button instead of turning the card into a wall.
    """

    values = list(times)
    shown = values[:limit]
    formatted = f" {_RLM}·{_RLM} ".join(_ltr_time(value) for value in shown)
    hidden = max(0, len(values) - len(shown))
    if hidden:
        formatted += f"\n{_RLM}{_more_showtimes(hidden)}"
    return formatted


def discovery_booking_opened(
    movie: str,
    branch: str,
    date: str,
    times: list[str],
    provider: str | None = None,
    hall: str | None = None,
    opened_date: str | None = None,
) -> str:
    joined = _times_list(times, limit=6)
    return _blocks(
        _rtl("🎟️ <b>الحجز فتح دلوقتي</b>"),
        _rtl(DIVIDER),
        _place(movie, branch, provider),
        _rtl(f"📅 العرض: {relative_date(date)}"),
        _rtl(f"🎭 {esc(hall)}") if hall else "",
        _rtl(f"🕘 {joined}"),
        _rtl("🏁 <i>الحفلات دي بقت على البيع — احجز من الزرار تحت قبل ما تتكمل.</i>"),
    )


def discovery_booking_reopened(
    movie: str,
    branch: str,
    date: str,
    times: list[str],
    provider: str | None = None,
    hall: str | None = None,
    opened_date: str | None = None,
) -> str:
    joined = _times_list(times, limit=6)
    return _blocks(
        _rtl("🪑 <b>كراسي رجعت متاحة</b>"),
        _rtl(DIVIDER),
        _place(movie, branch, provider),
        _rtl(f"📅 العرض: {relative_date(date)}"),
        _rtl(f"🎭 {esc(hall)}") if hall else "",
        _rtl(f"🕘 {joined}"),
        _rtl("🏁 <i>الحفلة كانت كاملة، ودلوقتي رجعت لها كراسي — احجز قبل ما تتقفل تاني.</i>"),
    )


def discovery_upcoming_released(
    movie: str,
    branch: str,
    date: str | None,
    hall: str | None = None,
    provider: str | None = None,
    seats: int | None = None,
) -> str:
    return _blocks(
        _rtl("🍿 <b>الفيلم اللي مستنيه نزل</b>"),
        _rtl(DIVIDER),
        _place(movie, branch, provider),
        _rtl(f"📅 من {relative_date(date)}") if date else "",
        _rtl(f"🎭 {esc(hall)}") if hall else "",
        _rtl(f"🪑 {_seats_state(seats)} في أول حفلة") if seats else "",
        _rtl("🎬 <i>أول حفلاته ظهرت في السينما — تقدر تحجز دلوقتي.</i>"),
    )


def discovery_movie_opening(
    movie: str,
    provider: str | None,
    branches: list[str],
    dates: list[str | None],
    hidden: int = 0,
) -> str:
    """One card for a film that opened in several branches at once."""

    lines = []
    for index, branch in enumerate(branches):
        when = dates[index] if index < len(dates) else None
        suffix = f" — من {relative_date(when)}" if when else ""
        lines.append(f"• {esc(branch)}{suffix}")
    more = _rtl(f"➕ و{_branches(hidden)} كمان") if hidden > 0 else ""
    return _blocks(
        f"🍿 <b>فيلم جديد بدأ حجزه</b>\n{DIVIDER}",
        _rtl(f"🎬 <b>{esc(movie)}</b>"),
        _stack(
            f"🏢 <b>{cinema_name(provider)}</b> · بدأ في <b>{_branches(len(branches) + hidden)}</b>",
            *lines,
            more,
        ),
        _rtl("🍿 <i>دوس «راقب فيلم» وهنبعتلك تنبيهاته أول ما يحصل جديد.</i>"),
    )


def discovery_digest(
    branch: str,
    count: int,
    lines: list[str],
    provider: str | None = None,
    hidden: int = 0,
    page: int = 0,
    pages: int = 0,
    sent_at: str | None = None,
) -> str:
    body = "\n\n".join(
        "\n".join(_rtl(part) for part in line.splitlines()) for line in lines
    )
    more = _rtl(f"➕ و{_updates(hidden)} كمان") if hidden > 0 else ""
    header = f"🍿 <b>{_updates(count)} من السينمات</b>"
    stamp = _rtl(alert_sent_at(format_clock(sent_at))) if sent_at else ""
    page_line = (
        _rtl(f"📄 صفحة {page} من {pages} · {_updates(len(lines))}") if pages > 1 else ""
    )
    footer = "👀 <i>لو فيلم عجبك، اضغط «راقب فيلم» وهنبعتلك تنبيهاته أول ما يحصل جديد.</i>"
    if page and pages and page < pages:
        footer = "👀 <i>لو فيلم عجبك اضغط «راقب فيلم» — وباقي التحديثات في الرسالة اللي بعدها.</i>"
    sections = [
        _rtl(header),
        stamp,
        page_line,
        _cinema_line(branch, provider),
        _rtl(DIVIDER),
        body,
        more,
        _rtl(footer),
    ]
    return "\n\n".join(section for section in sections if section)


def discovery_watch_prompt() -> str:
    return _blocks(
        _rtl("🔔 <b>تحب تراقب أنهي فيلم؟</b>"),
        _rtl(DIVIDER),
        _rtl("اختار الفيلم اللي عايز يوصلك كل جديد عنه:"),
    )


def discovery_stopped() -> str:
    return _blocks(
        _rtl("🔕 <b>وقّفنا تنبيهات الأفلام والمواعيد</b>"),
        _rtl("مش هيوصلك أي تنبيه عن فيلم جديد أو يوم أو حفلة جديدة."),
        _rtl("مراقباتك العادية شغالة زي ما هي."),
        _rtl("تقدر ترجّعها في أي وقت من الزرار تحت أو من <b>الإعدادات</b>."),
    )


def discovery_resumed() -> str:
    return _blocks(
        _rtl("🔔 <b>رجّعنا التنبيهات</b>"),
        _rtl("هيوصلك تاني كل جديد من الفروع اللي اخترتها."),
    )


def discovery_offer() -> str:
    return _rtl(
        "🔔 <b>متابعة الأفلام الجديدة متوقفة.</b> "
        "فعّلها عشان يوصلك كل فيلم جديد وكل يوم يفتح للحجز."
    )


def discovery_started() -> str:
    return _blocks(
        _rtl("🔔 <b>اتفعّلت تنبيهات الأفلام الجديدة</b>"),
        _rtl("هيوصلك كل فيلم جديد، وكل يوم يفتح للحجز في السينمات اللي تختارها."),
        _rtl("بنبعتلك ملخص بالجديد بدل رسالة لكل حاجة."),
        _rtl("تقدر تغيّر التوقيت أو توقفها من <b>الإعدادات</b>."),
    )


def discovery_declined() -> str:
    return _rtl("تمام 👌 مش هنسألك تاني. تقدر تفعّلها من الإعدادات وقت ما تحب.")


def discovery_alert_expired() -> str:
    return _blocks(
        _rtl("⌛ <b>التنبيه ده قديم</b>"),
        _rtl("التنبيهات بتتقفل بعد 7 أيام."),
        _rtl("افتح آخر تنبيه أو اضغط /settings."),
    )


def discovery_channel(event_text: str) -> str:
    return f"{event_text}\n\n#سينما_رادار"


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
        "<b>🛰️ الاكتشاف والبث</b>\n"
        f"• آخر اكتشاف: <b>{esc(data.get('discovery_last_run', '—'))}</b>\n"
        f"• أحداث النهاردة: <b>{data.get('events_today', 0)}</b>\n"
        f"• بثوث: <b>{data.get('broadcasts_sent', 0)}</b>\n"
        f"• طول الطابور: <b>{data.get('queue_length', 0)}</b>",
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
    sections = data.get("sections") or []
    blocks = [
        (
            f"🎬 <b>{esc(section.get('cinema', ''))}</b>\n"
            f"• آخر تحديث: {esc(section.get('last_success', '—'))}\n"
            f"• آخر خطأ: {esc(section.get('last_error', '—'))}\n"
            f"• أحداث النهارده: <b>{section.get('events', 0)}</b>"
        )
        for section in sections
    ]
    footer = (
        f"• قاطع الدائرة: <b>{esc(data.get('breaker', 'closed'))}</b>\n"
        f"• أهداف نشطة: <b>{data.get('targets', 0)}</b>\n"
        f"• مراقبات متأثرة: <b>{data.get('affected', 0)}</b>"
    )
    return _blocks(
        f"📡 <b>حالة الاتصال</b>\n{DIVIDER}",
        *blocks,
        f"{DIVIDER}\n{footer}",
    )


def _short_error(error: object) -> str:
    """Keep an admin alert readable; raw transport errors can be huge."""

    text = esc(error).strip()
    if len(text) > 280:
        text = text[:277].rstrip() + "…"
    return text


def admin_discovery_branches_failed(error: object) -> str:
    return "\n\n".join(
        [
            _rtl("⚠️ <b>الاكتشاف مش قادر يجيب الفروع</b>"),
            _rtl(f"<i>{_short_error(error)}</i>"),
        ]
    )


def admin_discovery_branch_failed(branch: object, error: object) -> str:
    return "\n\n".join(
        [
            _rtl(f"⚠️ <b>الاكتشاف فشل في فرع {esc(branch)}</b>"),
            _rtl(f"<i>{_short_error(error)}</i>"),
        ]
    )


# ------------------------------------------------------------------ discovery
def _hall_chip(hall: str | None) -> str:
    """A compact "🎭 IMAX" fragment for the end of an update line."""

    return f"🎭 {esc(hall)}" if hall else ""


def _event_line_text(
    icon: str, name: object, *details: str, multiline: bool = False
) -> str:
    """One scannable update: the movie first, then its facts."""

    parts = [part for part in details if part]
    head = f"{icon} <b>{esc(name)}</b>"
    if multiline:
        facts = "\n".join(_rtl(part) for part in parts)
        return f"{_rtl(head)}\n\n{facts}" if facts else _rtl(head)
    meta = f" {_RLM}·{_RLM} ".join(parts)
    return f"{head} — {meta}" if meta else head


def discovery_line_upcoming(
    name: object, hall: str | None = None, *, multiline: bool = False
) -> str:
    if multiline:
        return _event_line_text(
            "🏁", name, "🎬 نزل أخيراً", _hall_chip(hall), multiline=True
        )
    return _event_line_text("🏁", name, "نزل أخيراً", _hall_chip(hall))


def discovery_line_new_movie(
    name: object, hall: str | None = None, *, multiline: bool = False
) -> str:
    if multiline:
        return _event_line_text(
            "🆕", name, "🎬 فيلم جديد", _hall_chip(hall), multiline=True
        )
    return _event_line_text("🆕", name, "فيلم جديد", _hall_chip(hall))


def discovery_line_new_date(
    name: object, date_text: str, hall: str | None = None, *, multiline: bool = False
) -> str:
    if multiline:
        return _event_line_text(
            "📅",
            name,
            f"🎟️ فتح الحجز ليوم جديد: {relative_date(date_text)}",
            _hall_chip(hall),
            multiline=True,
        )
    return _event_line_text(
        "📅", name, "فتح الحجز ليوم جديد", relative_date(date_text), _hall_chip(hall)
    )


def discovery_line_new_format(
    name: object,
    date_text: str,
    formats: list[str],
    previous: list[str] | None = None,
    *,
    multiline: bool = False,
) -> str:
    new = " · ".join(_format_label(key) for key in formats)
    old = " · ".join(_format_label(key) for key in (previous or []))
    if multiline:
        return _event_line_text(
            "🎭",
            name,
            f"✨ نوع جديد: {new}",
            f"🎟️ كان: {old}" if old else "",
            f"📅 {relative_date(date_text)}" if date_text else "",
            multiline=True,
        )
    return _event_line_text(
        "🎭",
        name,
        f"نوع جديد: {new}",
        relative_date(date_text) if date_text else "",
    )


def discovery_line_new_showtimes(
    name: object,
    times: tuple[str, ...],
    hall: str | None = None,
    *,
    date_text: str | None = None,
    multiline: bool = False,
) -> str:
    shown = times[:6]
    formatted = f" {_RLM}·{_RLM} ".join(_ltr_time(value) for value in shown)
    if len(times) > len(shown):
        formatted += f" {_more_showtimes(len(times) - len(shown))}"
    if multiline:
        return _event_line_text(
            "🕐",
            name,
            f"📅 العرض: {relative_date(date_text)}" if date_text else "",
            f"🕛 {formatted}" if formatted else "",
            _hall_chip(hall),
            multiline=True,
        )
    return _event_line_text(
        "🕐",
        name,
        relative_date(date_text) if date_text else "",
        formatted,
        _hall_chip(hall),
    )


def discovery_line_booking_opened(
    name: object,
    times: tuple[str, ...],
    hall: str | None = None,
    *,
    date_text: str | None = None,
    opened_date: str | None = None,
    multiline: bool = False,
) -> str:
    shown = times[:6]
    formatted = f" {_RLM}·{_RLM} ".join(_ltr_time(value) for value in shown)
    if len(times) > len(shown):
        formatted += f" {_more_showtimes(len(times) - len(shown))}"
    if multiline:
        return _event_line_text(
            "🎟️",
            name,
            f"📅 العرض: {relative_date(date_text)}" if date_text else "",
            f"🕛 {formatted}" if formatted else "",
            _hall_chip(hall),
            multiline=True,
        )
    return _event_line_text(
        "🎟️",
        name,
        "الحجز فتح",
        relative_date(date_text) if date_text else "",
        formatted,
        _hall_chip(hall),
    )


def discovery_line_booking_reopened(
    name: object,
    times: tuple[str, ...],
    hall: str | None = None,
    *,
    date_text: str | None = None,
    opened_date: str | None = None,
    multiline: bool = False,
) -> str:
    shown = times[:6]
    formatted = f" {_RLM}·{_RLM} ".join(_ltr_time(value) for value in shown)
    if len(times) > len(shown):
        formatted += f" {_more_showtimes(len(times) - len(shown))}"
    if multiline:
        return _event_line_text(
            "🪑",
            name,
            f"📅 العرض: {relative_date(date_text)}" if date_text else "",
            f"🕛 {formatted}" if formatted else "",
            _hall_chip(hall),
            multiline=True,
        )
    return _event_line_text(
        "🪑",
        name,
        "كراسي رجعت",
        relative_date(date_text) if date_text else "",
        formatted,
        _hall_chip(hall),
    )


# ---------------------------------------------------------------------- errors
def error_expired() -> str:
    return _blocks(
        "⌛ <b>الشاشة دي قديمة</b>",
        "الحفلة اتغيرت أو الصفحة انتهت.\nاضغط /start وابدأ من الأول.",
    )


def error_generic() -> str:
    return _blocks(
        "😅 <b>حصلت مشكلة صغيرة</b>",
        "جرّب تاني بعد شوية 🙏",
    )


def rate_limited() -> str:
    return "استنى شوية بين كل خطوة والتانية 🙏"


def cancelled() -> str:
    return _blocks(
        "تم الإلغاء ✅",
        "لو حابب ترجع للقائمة، اضغط /start.",
    )


def delete_me_confirm() -> str:
    return _blocks(
        f"🗑️ <b>متأكد؟</b>\n{DIVIDER}",
        "هنمسح كل بياناتك:\nالمراقبات، التنبيهات، الفيدباك، وإثباتات الدعم.",
        "ومش هنقدر نرجّعها.",
    )


def delete_me_done() -> str:
    return _blocks(
        "✅ <b>مسحنا كل بياناتك</b>",
        "لو حابب ترجع، استخدم /start في أي وقت.",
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
