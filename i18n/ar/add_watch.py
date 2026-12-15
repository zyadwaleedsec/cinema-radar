"""Add-watch wizard copy, showtime pickers and created-watch cards."""

from __future__ import annotations

from i18n.base import esc
from imax import (
    CERTIFIED_DIGITAL,
    FULL_70MM,
    PARTIAL_70MM,
    PARTIAL_DIGITAL,
    UNKNOWN,
)
from models import (
    AVAILABLE,
    NOT_AVAILABLE,
    SOLD_OUT,
)
from ui.theme import DIVIDER

from .alerts import session_button_label
from .buttons import follow_branch_label
from .common import (
    _blocks,
    _branches,
    _days,
    _movies,
    _seats,
    _session_state,
    _showtimes,
    _stack,
    _watches,
    branch_scope_label,
    format_time,
    relative_date,
)
from .start import step_header


# ------------------------------------------------------------------ add watch
def choose_cinema() -> str:
    return _blocks(
        f"🎬 <b>اختار السينما</b>\n{DIVIDER}",
        "منين نبدأ؟ 👀",
        _blocks(
            "🏢 <b>فرع فوكس</b>",
            "اختار اللي يناسبك.",
        ),
        _blocks(
            "🏙️ <b>فرعين القاهرة</b>",
            "الماظة + مول مصر.",
        ),
        _blocks(
            "🌍 <b>كل فروع فوكس</b>",
            "عين على كل حاجة.",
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


def seat_option_removed() -> str:
    return (
        "خيار عدد الكراسي اتشال: فوكس مش بتنشر عدد كراسي مباشر. "
        "لسه هبعتلك لما حفلة مكتملة تبقى قابلة للحجز تاني."
    )


def confirm_window(
    movie: str,
    date: str,
    window: str,
    branch_count: int,
    morning_end_hour: int = 17,
    scope: str | None = None,
) -> str:
    return _blocks(
        f"🎬 <b>{esc(movie)}</b> · 📅 {relative_date(date)}\n{DIVIDER}",
        f"{window_label(window, morning_end_hour)}\n"
        f"{_branches(branch_count)}",
        f"كل حفلة في الفترة دي في {branch_scope_label(scope)}.",
        "حفلة جديدة أو حفلة مكتملة تبقى قابلة للحجز تاني — وهتسمع مني.",
        "كل حاجة تمام؟ أكد من تحت.",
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
        "حفلة جديدة في الفترة دي — وهبعتلك.",
    )


def confirm_follow_all(
    movie: str,
    branches: int,
    cinemas: int,
    supports_seats: bool = True,
    scope: str | None = None,
) -> str:
    lines = [
        f"🎬 <b>متابعة الفيلم في {branch_scope_label(scope)}</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n🌍 {_branches(branches)}",
        "🔔 هبعتلك عند أي تغيير:\n"
        "• حفلة جديدة تنزل\n"
        "• يوم جديد يفتح\n"
        "• الحجز يفتح\n"
        "• حفلة مكتملة تبقى قابلة للحجز تاني",
    ]
    if not supports_seats:
        lines.append(
            "ℹ️ مفيش بيانات كراسي للحفلات دي.\n"
            "التنبيهات للحفلات وفتح الحجز بس."
        )
    else:
        lines.append("ℹ️ مفيش وعد بعدد كراسي مباشر — بس تغيّر الإتاحة.")
    lines.append("كل حاجة تمام؟ أكد من تحت.")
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
        f"✅ <b>المتابعة شغالة</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>",
        f"🌍 {_branches(branches)}",
        f"كل حفلة في {branch_scope_label(scope)}.",
        "أي تغيير — هتسمع مني.",
        "غيّر التنبيه أو وقفها من <b>🎟️ مراقباتي</b>.",
    )


def no_showtimes_window(movie: str, date: str, scope: str | None = None) -> str:
    return _blocks(
        f"🍿 <b>مفيش حفلات</b>\n{DIVIDER}",
        f"مفيش حاجة لـ «<b>{esc(movie)}</b>» في {relative_date(date)} في {branch_scope_label(scope)}.",
        "جرّب يوم أو فترة تانية.",
    )


def choose_branch() -> str:
    return _blocks(
        step_header(1, 4, "الفرع"),
        "🏢 <b>اختار الفرع</b>",
        "اللي قريب منك، أو اللي بتحبه أكتر. 😄",
        "أو من تحت: <b>🏙️ فرعين القاهرة فقط</b> / <b>🌍 كل فروع فوكس</b>.",
    )


def choose_date(branch: str) -> str:
    return _blocks(
        step_header(2, 4, branch),
        "📅 <b>اختار اليوم</b>",
        "اليوم اللي يناسبك.",
        "لسه مش نازل؟ اضغط 🆕 <b>راقب فتح يوم جديد</b>.",
    )


def choose_movie_new_day(branch: str) -> str:
    return _blocks(
        step_header(3, 4, "فتح يوم جديد"),
        "🆕 <b>اختار الفيلم</b>",
        f"هراقب أول يوم جديد يفتح للحجز في <b>{esc(branch)}</b>.",
        "مش لاقيه؟ اضغط <b>🔎 دوّر بالاسم</b>.",
    )


def choose_movie(branch: str, date: str) -> str:
    path = f"{branch} › {relative_date(date)}"
    return _blocks(
        step_header(3, 4, path),
        "🎞️ <b>اختار الفيلم</b>",
        "اللي على مزاجك. 🍿",
        "مش لاقيه؟ اضغط <b>🔎 دوّر بالاسم</b>.",
    )


def search_choose_branch(query: str = "") -> str:
    head = step_header(2, 4, "بحث")
    if query:
        return _blocks(
            head,
            f"🔎 <b>بندور على «{esc(query)}»</b>",
            "اختار الفرع الأول. وأنا أكمل البحث. 🕵️",
        )
    return _blocks(
        head,
        "🔎 <b>بحث عن فيلم</b>",
        "اختار الفرع الأول. وأنا أكمل البحث. 🕵️",
    )


def search_prompt(branch: str, date: str) -> str:
    path = f"{branch} › {relative_date(date)}"
    return _blocks(
        step_header(3, 4, path),
        "🔎 <b>اكتب اسم الفيلم</b>",
        "بالعربي أو الإنجليزي. زي ما تحب. ✍️",
        "كام حرف يكفي.",
    )


def search_too_short() -> str:
    return "حرفين على الأقل، لو سمحت 🔎"


def search_results(query: str, count: int, total: int) -> str:
    return _blocks(
        f"🔎 <b>نتائج البحث</b>\n{DIVIDER}",
        f"«<b>{esc(query)}</b>» — {count} من {_movies(total)}.",
        "اختار اللي عايزه. 🍿",
    )


def search_no_results(query: str, suggestions: list[str] | None = None) -> str:
    lines = [
        f"🍿 <b>مفيش نتيجة</b>\n{DIVIDER}",
        f"مفيش حاجة قريبة من «<b>{esc(query)}</b>» في اليوم ده.",
    ]
    if suggestions:
        lines.append("قصدك واحدة من دول؟ 👇")
    else:
        lines.append("جرّب جزء من الاسم، أو الإنجليزي، أو شوف كل الأفلام.")
    return _blocks(*lines)


def choose_showtime(movie: str, date: str, extra: str = "") -> str:
    path = f"{relative_date(date)} › {movie}"
    lines = [step_header(4, 4, path)]
    if extra:
        lines.append(extra)
    lines += [
        "🎟️ <b>اختار الحفلة</b>",
        "🟢 متاح · 🔴 محجوز · ⚪ لسه مفتحش",
        "حفلة واحدة، أو مجموعة من تحت.",
    ]
    return _blocks(*lines)


def format_filtered(value: str | None) -> str:
    if value is None:
        return "بنعرض كل الفورمات 🎭"
    return f"بنعرض {esc(value)} بس 🎭"


def format_not_found() -> str:
    return "الفورمات ده مش في اليوم ده. جرّب تاني."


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
    supports_seats: bool = True,
) -> str:
    if not supports_seats:
        note = "هراقب الحفلة وأبعتلك أول ما يحصل جديد."
    else:
        if status == SOLD_OUT:
            note = "مكتملة دلوقتي.\nهبعتلك أول ما تبقى قابلة للحجز تاني."
        elif status == NOT_AVAILABLE:
            note = "هبعتلك أول ما الحجز يفتح."
        elif status == AVAILABLE:
            note = "متاحة دلوقتي.\nاحجز وقت ما تحب — وأنا هفضل مراقب."
        else:
            note = "هراقب الحفلة وأبعتلك أول ما يحصل جديد."
    return _blocks(
        f"🎬 <b>راجع المراقبة</b>\n{DIVIDER}",
        _stack(
            f"<b>{esc(movie)}</b>",
            f"{esc(branch)}",
            f"{relative_date(date)} · {format_time(time)} · {esc(hall)}",
        ),
        note,
        "كل حاجة تمام؟ أكد من تحت.",
    )


def no_data() -> str:
    return _blocks(
        f"⏳ <b>لسه بنجيب البيانات</b>\n{DIVIDER}",
        "السينما مش بترد.\nاستنى دقيقة 🙏",
    )


def loading_branches() -> str:
    return _blocks(
        f"⏳ <b>بجيب الفروع</b>\n{DIVIDER}",
        "ثانية واحدة. بنجهّز الشاشة ☕",
    )


def loading_showtimes() -> str:
    return _blocks(
        f"⏳ <b>بجيب الحفلات</b>\n{DIVIDER}",
        "بنشوف الجديد. كام ثانية ☕",
    )


def window_movie_prompt(scope: str | None = None) -> str:
    return _blocks(
        f"🔎 <b>اكتب اسم الفيلم</b>\n{DIVIDER}",
        f"في {branch_scope_label(scope)}. عربي أو إنجليزي. ✍️",
    )


def choose_date_all_cinemas(scope: str | None = None) -> str:
    return _blocks(
        f"📅 <b>اختار اليوم</b>\n{DIVIDER}",
        f"في {branch_scope_label(scope)}. 🗓️",
    )


def no_dates() -> str:
    return _blocks(
        f"📅 <b>مفيش أيام لسه</b>\n{DIVIDER}",
        "الفرع ده لسه ما نزّلش أيام.",
        "جرّب فرع تاني، أو استنى — وأنا هبلغك.",
    )


def no_movies() -> str:
    return _blocks(
        f"🎬 <b>الحجز لسه مفتحش</b>\n{DIVIDER}",
        "مفيش أفلام في اليوم ده لسه.",
        "جرّب يوم تاني. الجديد بيظهر هنا الأول.",
    )


def no_showtimes() -> str:
    return _blocks(
        f"🎟️ <b>مفيش حفلات</b>\n{DIVIDER}",
        "الحجز لسه مفتحش للفيلم ده.",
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
        lines.append("<i>مفيش قصة لسه.</i>")
    return _blocks(*lines)


def confirm_movie_watch(
    branch: str,
    date: str,
    movie: str,
    count: int,
    statuses: list[str] | None = None,
    hall: str | None = None,
    supports_seats: bool = True,
) -> str:
    states = statuses or []
    if not supports_seats:
        note = "هراقب كل حفلات اليوم وأقولك أول ما حفلة جديدة تنزل."
    else:
        if states and all(state == "AVAILABLE" for state in states):
            note = "كل الحفلات متاحة دلوقتي.\nوهفضل مراقب لتغيّر الحجز والإتاحة."
        elif states and all(state == "SOLD_OUT" for state in states):
            note = "كله محجوز دلوقتي.\nهبعتلك أول ما تبقى قابلة للحجز تاني."
        else:
            note = "هراقب كل حفلات اليوم.\nحجز يفتح أو حفلة تبقى قابلة للحجز تاني — هتسمع مني."
    ticket = f"🎟️ كل الحفلات ({_showtimes(count)})"
    if hall:
        ticket = f"🎭 {esc(hall)} — كل الحفلات ({_showtimes(count)})"
    return _blocks(
        f"🎬 <b>راجع مراقبة اليوم</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}\n{relative_date(date)}\n{ticket}",
        note,
        "كل حاجة تمام؟ أكد من تحت.",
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
        "حجز يفتح أو كرسي يرجع —\nوهتسمع مني."
        if supports_seats
        else "حفلة جديدة تنزل —\nوهتسمع مني."
    )
    return _blocks(
        f"✅ <b>المراقبة شغالة</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n"
        f"{esc(branch)}\n"
        f"{relative_date(date)}{format_text}\n"
        f"🎟️ كل الحفلات ({_showtimes(count)})",
        note,
        "ظبط التنبيه من <b>⚙️ إعدادات التنبيه</b>.",
    )


def watch_created(branch: str, date: str, movie: str, time: str, hall: str) -> str:
    return _blocks(
        f"✅ <b>المراقبة شغالة</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n"
        f"{esc(branch)}\n"
        f"{relative_date(date)} · {format_time(time)}\n"
        f"{esc(hall)}",
        "أي تغيير — هتسمع مني.",
        "ظبط التنبيه من <b>⚙️ إعدادات التنبيه</b>.",
    )


def confirm_all_dates(
    branch: str,
    movie: str,
    count: int,
    hall: str | None = None,
    supports_seats: bool = True,
) -> str:
    format_text = f"\n🎭 {esc(hall)}" if hall else ""
    note = (
        "كل يوم الفيلم بيتعرض فيه.\n"
        "يوم جديد أو حفلة مكتملة تبقى قابلة للحجز تاني — هتسمع مني."
        if supports_seats
        else "كل يوم الفيلم بيتعرض فيه.\nوكل يوم جديد يفتح."
    )
    return _blocks(
        f"🎬 <b>راجع مراقبة كل الأيام</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n"
        f"{esc(branch)}{format_text}\n"
        f"كل الأيام المتاحة دلوقتي ({_days(count)})",
        note,
        "كل حاجة تمام؟ أكد من تحت.",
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
        "يوم جديد أو كراسي ترجع —\nوهتسمع مني."
        if supports_seats
        else "يوم جديد يفتح —\nوهتسمع مني."
    )
    return _blocks(
        f"✅ <b>المراقبة شغالة</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n"
        f"{esc(branch)}{format_text}\n"
        f"كل الأيام المتاحة ({_days(count)})",
        note,
        "ظبط التنبيه من <b>⚙️ إعدادات التنبيه</b>.",
    )


def confirm_new_day(branch: str, movie: str) -> str:
    return _blocks(
        f"🆕 <b>راجع مراقبة اليوم الجديد</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}",
        "أول يوم جديد يفتح للحجز للفيلم ده في الفرع ده.",
        "مفيش تنبيهات كراسي. اليوم الجديد بس.",
        "كل حاجة تمام؟ أكد من تحت.",
    )


def watch_created_new_day(branch: str, movie: str) -> str:
    return _blocks(
        f"✅ <b>مراقبة اليوم الجديد شغالة</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}",
        "يوم جديد يفتح للحجز —\nوهتسمع مني.",
        "مفيش انتهاء. شغالة لحد ما توقفها.",
    )


def watch_converted_new_day(branch: str, movie: str) -> str:
    return _blocks(
        f"✅ <b>حوّلناها لمراقبة يوم جديد</b>\n{DIVIDER}",
        f"<b>{esc(movie)}</b>\n{esc(branch)}",
        "يوم جديد يفتح للحجز —\nوهتسمع مني.",
        "مفيش انتهاء. شغالة لحد ما توقفها.",
    )


def _watching_promise(scope: str, supports_seats: bool) -> str:
    """The "we keep watching" line that closes every availability block."""

    if scope == "movie_all_dates":
        promise = "هفضل مراقب كل الأيام المتاحة."
        if not supports_seats:
            promise += "\nحفلات وأيام جديدة هتوصلك."
        else:
            promise += "\nيوم جديد أو حجز يفتح أو حفلة مكتملة تبقى قابلة للحجز تاني — هتوصلك."
    elif scope == "movie":
        promise = "هفضل مراقب الفيلم ده في اليوم ده."
        if not supports_seats:
            promise += "\nحفلة جديدة هتوصلك."
        else:
            promise += "\nحفلة جديدة أو حجز يفتح أو حفلة مكتملة تبقى قابلة للحجز تاني — هتوصلك."
    else:
        promise = "هفضل مراقب الحفلة دي."
        if not supports_seats:
            promise += "\nأي تغيير — هتسمع مني."
        else:
            promise += "\nحجز يفتح أو الحفلة تبقى قابلة للحجز تاني — هتوصلك."
    return promise


def _availability_header(date: str = "") -> str:
    header = "📊 <b>المتاح دلوقتي</b>"
    return f"{header}\n📅 {relative_date(date)}" if date else header


def _availability_session_line(
    time: str, hall: str, state: str, count: int | None
) -> str:
    return (
        f"🕐 {format_time(time)} · {esc(hall)} — "
        f"{_session_state(state, count)}"
    )


def availability_now(
    sessions: list[tuple[str, str, str, int | None]],
    status: str = "",
    seats: int | None = None,
    scope: str = "showtime",
    supports_seats: bool = True,
    date: str = "",
) -> str:
    """Current seat availability plus a promise to keep watching.

    ``sessions`` is ``(time, hall, status, seats)`` per screening.  It is
    appended to the "watch created" card so a new watch never feels like a
    blind subscription: the user sees what is bookable right now and is told
    that the watcher keeps running for new shows.  ``date`` adds the day line
    for screens that are not already tied to one visible date.
    """

    session_lines: list[str] = []
    if sessions:
        for time, hall, state, count in sessions[:6]:
            session_lines.append(
                _availability_session_line(time, hall, state, count)
            )
        if len(sessions) > 6:
            session_lines.append(f"…و{_showtimes(len(sessions) - 6)} كمان")
    elif status:
        session_lines.append(_session_state(status, seats))
    else:
        session_lines.append("مش قادرين نقرأ المتاح دلوقتي.")
    return _blocks(
        _availability_header(date),
        _stack(*session_lines),
        _watching_promise(scope, supports_seats),
    )


def availability_grouped(
    groups: list[tuple[str, list[tuple[str, str, str, int | None]]]],
    date: str = "",
    scope: str = "movie_all_dates",
    supports_seats: bool = True,
) -> str:
    """Availability for several branches on one day.

    ``groups`` is ``(branch label, sessions)`` in display order.  Only six
    branches and three sessions per branch are written to the card; every
    bookable session still gets a button, so the missing text never hides a
    usable link.
    """

    lines: list[str] = []
    shown = 0
    omitted = 0
    for branch, sessions in groups:
        if not sessions:
            continue
        if shown >= 6:
            omitted += 1
            continue
        lines.append(f"🏢 <b>{esc(branch)}</b>")
        for time, hall, state, count in sessions[:3]:
            lines.append(
                _availability_session_line(time, hall, state, count)
            )
        if len(sessions) > 3:
            lines.append(f"…و{_showtimes(len(sessions) - 3)} كمان")
        shown += 1
    if omitted:
        lines.append(f"…و{_branches(omitted)} كمان")
    if not lines:
        lines.append("مفيش حفلات متاحة في اليوم ده.")
    return _blocks(
        _availability_header(date),
        _stack(*lines),
        _watching_promise(scope, supports_seats),
    )


def availability_empty(date: str = "") -> str:
    when = relative_date(date) if date else "دلوقتي"
    return _blocks(
        _availability_header(date),
        f"مفيش حفلات متاحة {when}.",
        "المراقبة شغالة عادي، وأول ما حفلة تنزل أو حجز يفتح هتسمع مني.",
    )


def availability_unavailable(date: str = "") -> str:
    when = relative_date(date) if date else "دلوقتي"
    return _blocks(
        _availability_header(date),
        f"مش قادرين نقرأ المتاح {when}.",
        "المراقبة شغالة عادي، ومش هبعتلك حالة مش متأكد منها.",
    )


def branch_session_button_label(
    branch: str, time: str, hall: str | None = None
) -> str:
    """A per-session button label that still names the branch."""

    session = session_button_label(time, hall)
    name = str(branch or "").strip()
    label = f"{name} · {session}" if name else session
    return label if len(label) <= 64 else label[:63] + "…"


def all_dates_unavailable() -> str:
    return _blocks(
        f"📅 <b>مفيش أيام لسه</b>\n{DIVIDER}",
        "الفرع ده لسه ما نزّلش أيام.",
        "جرّب يوم معيّن، أو استنى الحجز يفتح.",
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
            "شيل واحدة من <b>مراقباتي</b> عشان تضيف غيرها.",
        )
    return _blocks(
        f"⚠️ <b>وصلت للحد المجاني</b>\n{DIVIDER}",
        f"<b>{_watches(limit)}</b> هو الحد المجاني.",
        f"ادعم المشروع مرة واحدة، من <b>{min_amount} جنيه</b>،\n"
        f"والحد يبقى <b>{_watches(supporter_limit)}</b>.",
        "أو شيل مراقبة قديمة من <b>مراقباتي</b>.",
    )


def watches_trimmed(removed: int, limit: int) -> str:
    return _blocks(
        f"✂️ <b>ظبطنا المراقبات</b>\n{DIVIDER}",
        f"شيلنا {_watches(removed)} عشان الحد الجديد: <b>{_watches(limit)}</b>.",
        "الأقرب في المواعيد فضلت معاك.",
        "زوّد غيرها من <b>ادعم المشروع</b>.",
    )


def duplicate_watch() -> str:
    return _blocks(
        f"👌 <b>المراقبة دي عندك</b>\n{DIVIDER}",
        "مفيش داعي تكررها.\nهبعتلك أول ما يحصل جديد 🔔",
    )
