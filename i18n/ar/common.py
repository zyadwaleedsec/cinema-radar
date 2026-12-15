"""Shared identity, pluralization, cinema/date formatting and direction helpers."""

from __future__ import annotations

from datetime import date as date_cls

from config import settings as _app_settings
from i18n.base import (
    esc,
    get_provider,
)
from models import (
    AVAILABLE,
    STATUS_LABELS_AR,
)
from models import format_label as _format_label
from ui.theme import DIVIDER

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


def _session_state(status: str, seats: int | None) -> str:
    """One-line availability label for the post-creation summary."""

    state = str(status or "").upper()
    if state == AVAILABLE and seats is not None:
        return _seats_state(int(seats))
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


def format_label(value: object) -> str:
    return _format_label(value)


# ------------------------------------------------------------------- helpers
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
