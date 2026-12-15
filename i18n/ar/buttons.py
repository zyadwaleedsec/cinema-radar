"""Buttons, keyboard labels and command menus."""

from __future__ import annotations

from .common import _branches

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


BTN_DELETE_MY_DATA = "🧹 امسح بياناتي"


BTN_COPY_PHONE = "☎️ نسخ الرقم"


BTN_MANAGE_WATCH = "🛠️ إدارة المراقبة"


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
