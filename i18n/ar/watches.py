"""My-watches list, watch detail and management copy."""

from __future__ import annotations

from i18n.base import esc
from models import STATUS_LABELS_AR
from ui.theme import DIVIDER

from .common import (
    _active_watches,
    _blocks,
    _days,
    _seats,
    _stack,
    _watches,
    cinema_name,
    format_time,
    relative_date,
)


# ------------------------------------------------------------------- my watches
def no_watches() -> str:
    return _blocks(
        f"🍿 <b>مفيش مراقبات لسه</b>\n{DIVIDER}",
        "بداية جديدة.",
        "ضيف أول مراقبة، وأنا همسك المتابعة.",
        "الحجز يفتح أو كرسي يرجع — هتسمع مني.",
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
        f"هنمسح <b>{_active_watches(count)}</b>.",
        "ومفيش رجوع.",
    )


def confirm_remove_watch(movie: str, when: str) -> str:
    return _blocks(
        f"❌ <b>نشيل المراقبة دي؟</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(when)}",
        "مفيش تنبيهات عنها تاني.",
    )


def watches_page_title(count: int) -> str:
    return f"🎟️ <b>مراقباتي</b> · {_active_watches(count)}"


def watch_mode_label(mode: str | None) -> str:
    return {
        "seats": "لما كراسي تتاح أو ترجع",
        "showtimes": "لما حفلة جديدة تنزل",
        "opening": "لما الحجز يفتح",
        "new_date": "لما يوم جديد يفتح",
    }.get(mode or "all", "كل التنبيهات")


def watch_mode_hint(mode: str | None) -> str:
    return {
        "seats": "أول ما كرسي يتفضى أو يرجع.",
        "showtimes": "أول ما وقت جديد يتضاف.",
        "opening": "أول ما حفلة معروضة تبقى قابلة للحجز.",
        "new_date": "أول ما يوم كامل جديد يفتح.",
    }.get(mode or "all", "كل اللي فوق.")


def seat_data_note(provider: str | None = None) -> str:
    """Explain what seat information this cinema actually publishes."""

    code = (provider or "").strip().lower()
    if code == "vox":
        return (
            "فوكس مش بتنشر عدد كراسي مباشر.\n"
            "تنبيه الكراسي بييجي لما حفلة مكتملة تبقى قابلة للحجز تاني."
        )
    if code == "all":
        return (
            "معظم السينمات بتأكد الإتاحة بس.\n"
            "تنبيه الكراسي معناه إن حفلة مكتملة بقت قابلة للحجز تاني."
        )
    if code == "renaissance":
        return (
            "رينيسانس بتقولنا لما حفلة ترجع متاحة،\n"
            "بس مش عدد الكراسي."
        )
    return "السينما دي مش بتنشر بيانات كراسي، فالتنبيهات للحفلات والحجز بس."


def seat_data_summary() -> str:
    return (
        "• <b>فوكس</b>: فتح الحجز والحفلات المكتملة اللي تبقى قابلة للحجز تاني.\n"
        "  مفيش عدد كراسي مباشر تفلتر بيه."
    )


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
) -> str:
    state = STATUS_LABELS_AR.get(str(status or "").upper(), "مش معروف")
    if seats not in (None, ""):
        state = f"{state} · {_seats(int(seats))}"
    scope = scope or "showtime"
    format_text = f" · {esc(hall)}" if hall and hall != "*" else ""
    if scope == "movie_all_dates" and (mode or "all") == "new_date":
        ticket = "🆕 مراقبة يوم جديد"
    elif scope == "movie_all_dates":
        ticket = f"📅 كل الأيام · كل الحفلات{format_text}"
    elif scope == "movie":
        ticket = f"🎟️ كل الحفلات{format_text} · {esc(state)}"
    else:
        ticket = f"🕐 {format_time(time)}{format_text} · {esc(state)}"
    mode_text = watch_mode_label(mode)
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
) -> str:
    snooze = (
        f"⏸️ متأجل لحد {esc(snoozed_until_text)}" if snoozed_until_text else "⏰ مفيش تأجيل"
    )
    scope = scope or "showtime"
    format_text = f" — {esc(hall)}" if hall and hall != "*" else ""
    if scope == "movie_all_dates" and (mode or "all") == "new_date":
        ticket = "🆕 مراقبة يوم جديد"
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
            snooze,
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
        types.append(f"📅 <b>لما يوم جديد يفتح</b> — {watch_mode_hint('new_date')}")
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
        ticket = "🆕 مراقبة يوم جديد"
    elif scope == "movie_all_dates":
        ticket = f"🎟️ كل الأيام المتاحة — كل الحفلات{format_text}"
    elif scope == "movie":
        ticket = f"🎟️ كل الحفلات{format_text}"
    else:
        ticket = f"🕐 {format_time(time)}{format_text}"
    lines = [
        f"⏰ <b>تذكير بالمراقبة</b>\n{DIVIDER}",
        f"🎬 <b>{esc(movie)}</b>",
        _stack(
            f"🏢 {esc(branch)}",
            f"📅 {relative_date(date)}",
            ticket,
        ),
    ]
    if scope != "movie_all_dates":
        lines.append(f"📊 الحالة دلوقتي: {esc(state)}")
    lines.append("دي آخر حاجة عندي. افتح الصفحة لو عايز تتأكد.")
    return _blocks(*lines)


def watch_snoozed(until_text: str) -> str:
    return f"⏰ هسكت لحد <b>{esc(until_text)}</b>. وبعدها هفكّرك."


def watch_unsnoozed() -> str:
    return "✅ التنبيهات رجعت."


def watch_removed_from_alert() -> str:
    return "✅ شيلنا المراقبة. مفيش تنبيهات عنها تاني."


def watch_mode_set(mode: str | None) -> str:
    return f"✅ التنبيهات بقت: <b>{watch_mode_label(mode)}</b>"


def watch_removed() -> str:
    return "✅ المراقبة اتشالت."


def all_watches_removed() -> str:
    return "✅ مسحنا كل المراقبات."


def watch_expired_summary(items: list[str], more: int = 0) -> str:
    total = len(items) + more
    lines = [f"🧹 <b>شيلنا {_watches(total)} خلصت</b>\n{DIVIDER}"]
    lines.extend(f"• {item}" for item in items)
    if more:
        lines.append(f"• و{_watches(more)} كمان")
    lines += [
        "حفلاتهم بدأت، فالتنبيهات بتقف هنا.",
        "راقب حفلة جديدة: اضغط <b>➕ ضيف مراقبة</b>.",
    ]
    return _blocks(*lines)


def watch_expired_row(movie: str, branch: str, date: str, showtime: str) -> str:
    when = relative_date(date)
    if showtime and showtime != "*":
        when = f"{when} — {format_time(showtime)}"
    return f"<b>{esc(movie)}</b> — {esc(branch)} — {when}"
