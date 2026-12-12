"""Typed domain models shared by providers, watcher, discovery and the bot."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import Any

# Showtime status values.  VOX renders a session only after its day is on
# sale; a grey session means sold out, while a day with no sessions is the
# "not on sale yet" case.
AVAILABLE = "AVAILABLE"
SOLD_OUT = "SOLD_OUT"
NOT_AVAILABLE = "NOT_AVAILABLE"
UNKNOWN = "UNKNOWN"

STATUS_LABELS_AR = {
    AVAILABLE: "متاح",
    SOLD_OUT: "الحجز مكتمل",
    NOT_AVAILABLE: "لسه مفتحش",
    UNKNOWN: "مش معروف",
}

# Canonical screening formats.  The order matters: the more specific labels
# come first so ``IMAX`` is never parsed as ``MAX``.
FORMAT_LABELS_AR = {
    "IMAX": "آيماكس IMAX",
    "SCREENX": "ScreenX",
    "PREMIUM": "Premium",
    "STANDARD": "Standard",
    "DOLBY": "Dolby",
    "4DX": "4DX",
    "GOLD": "Gold",
    "KIDS": "Kids",
    "ONYX": "Onyx",
    "MAX": "MAX",
    "VIP": "VIP",
    "DBOX": "DBOX",
    "BALCONE": "Balcone",
    "SPECIAL": "Special",
    "THEATRE": "Theatre",
    "LUXE": "LUXE",
    "CINECOMFORT": "CineComfort",
    "PLUS": "Plus",
    "MX4D": "MX4D",
    "3D": "3D",
    "2D": "2D",
}
CANONICAL_FORMATS = tuple(FORMAT_LABELS_AR)


def format_key(value: object) -> str:
    """Normalise a provider hall/experience label to a canonical key.

    VOX writes ``Standard``, ``MAX`` and ``IMAX`` in title case, while the
    subscription filter may have been stored in any case.  Centralising the
    mapping keeps the filter, the buttons and the alert text in sync.
    """

    text = str(value or "").strip().upper()
    if not text or text == "*":
        return "*"
    for token in CANONICAL_FORMATS:
        if token in text:
            return token
    return text


def format_label(value: object) -> str:
    key = format_key(value)
    if key == "*":
        return "كل الفورمات"
    return FORMAT_LABELS_AR.get(key, str(value or key))


#: Hall order on a new-day alert.  The rooms people ask about first, then the
#: rest; anything unknown sorts last instead of jumping around between polls.
ALERT_HALL_ORDER = (
    "MAX",
    "STANDARD",
    "GOLD",
    "4DX",
    "IMAX",
    "SCREENX",
    "DOLBY",
    "ONYX",
    "PREMIUM",
    "VIP",
    "THEATRE",
    "LUXE",
    "CINECOMFORT",
    "DBOX",
    "BALCONE",
    "SPECIAL",
    "PLUS",
    "3D",
    "2D",
)
_ALERT_HALL_RANK = {name: index for index, name in enumerate(ALERT_HALL_ORDER)}


def alert_hall_rank(hall: object) -> int:
    """Sort key for the hall headings and buttons of a new-day alert."""

    return _ALERT_HALL_RANK.get(format_key(hall), len(ALERT_HALL_ORDER))


@dataclass(frozen=True)
class Branch:
    id: str
    name: str
    provider: str = "vox"
    url: str | None = None


@dataclass(frozen=True)
class Movie:
    id: str
    name: str
    slug: str
    provider: str = "vox"
    poster_url: str | None = None
    duration_minutes: int | None = None
    rating: str | None = None
    language: str | None = None
    synopsis: str | None = None
    trailer_url: str | None = None
    imax_status: str | None = None
    #: First day the cinema lists it for a coming-soon title.  ``None`` when the
    #: provider does not publish a release date on its listing page.
    release_date: str | None = None


@dataclass(frozen=True)
class Showtime:
    """One screening.

    ``time`` is normalised to 24h ``HH:MM``.  ``hall_type`` is the VOX
    experience (MAX, IMAX, GOLD, Standard, ...).  ``status`` is one of the
    module-level status constants.  ``seats_available`` is ``None`` when the
    upstream page does not expose a seat count.
    """

    provider: str
    branch_id: str
    date: str
    movie_id: str
    movie_name: str
    time: str
    hall_type: str
    status: str
    seats_available: int | None = None
    booking_url: str | None = None
    showtime_id: str | None = None

    @property
    def key(self) -> str:
        return f"{self.time}|{self.hall_type}"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Showtime:
        return cls(**{k: data.get(k) for k in cls.__dataclass_fields__})


@dataclass(frozen=True)
class BranchOverview:
    """One branch as returned by the provider's whole-branch endpoint."""

    branch: Branch
    dates: tuple[str, ...] = ()
    movies: tuple[Movie, ...] = ()
    showtimes: tuple[Showtime, ...] = ()
    fetched_date: str | None = None


@dataclass(frozen=True)
class TargetKey:
    provider: str
    branch_id: str
    date: str
    movie_id: str

    @property
    def key(self) -> str:
        return f"{self.provider}:{self.branch_id}:{self.date}:{self.movie_id}"

    @property
    def fetch_key(self) -> str:
        """Coalescing key: a whole branch+day page serves every movie."""

        return f"{self.provider}:{self.branch_id}:{self.date}"

    def __str__(self) -> str:  # pragma: no cover - convenience
        return self.key


@dataclass(frozen=True)
class WatchEvent:
    kind: str  # BOOKING_OPENED | SEATS_AVAILABLE | NEW_SHOWTIMES
    showtime: Showtime
    previous_status: str | None = None
    previous_seats: int | None = None
    seats_available: int | None = None
    is_new: bool = False
    times: tuple[str, ...] = ()
    #: Every session this alert is about.  A new-day card groups these by hall
    #: and gives each one its own booking button; ``showtime`` stays the
    #: earliest session for display and de-duplication.
    sessions: tuple[Showtime, ...] = ()
    #: The session was already bookable in an earlier poll.  A booking link
    #: that reappears is then refunded seats, not a first-time opening.
    reopened: bool = False


@dataclass(frozen=True)
class DiscoveryEvent:
    kind: str  # NEW_MOVIE | NEW_DATE_OPENED | NEW_SHOWTIMES | UPCOMING_MOVIE | NEW_FORMAT_OPENED
    branch: Branch
    movie: Movie
    date: str | None = None
    showtime: Showtime | None = None
    booking_url: str | None = None
    event_key: str = ""
    times: tuple[str, ...] = ()
    released: bool = False
    #: Every session this event is about.  ``showtime`` is the earliest one for
    #: display; a format filter must be able to see the rest (the earliest
    #: session is often Standard even when a MAX one exists).
    sessions: tuple[Showtime, ...] = ()
    #: Canonical hall types that just appeared on a day that already existed.
    formats: tuple[str, ...] = ()
    #: Formats that were already on that day before the new ones opened.
    previous_formats: tuple[str, ...] = ()
    #: Unix time the discovery scan detected this event.  Used only to log the
    #: end-to-end alert latency; 0 means the producer did not record it.
    detected_at: float = 0.0
    #: The session was already bookable before this link appeared again, so the
    #: alert is about refunded seats rather than a first-time booking opening.
    reopened: bool = False

    def to_dict(self) -> dict[str, Any]:
        """A JSON-safe snapshot used by the deferred discovery queue."""

        return {
            "kind": self.kind,
            "branch": asdict(self.branch),
            "movie": asdict(self.movie),
            "date": self.date,
            "showtime": self.showtime.to_dict() if self.showtime is not None else None,
            "booking_url": self.booking_url,
            "event_key": self.event_key,
            "times": list(self.times),
            "released": self.released,
            "sessions": [session.to_dict() for session in self.sessions],
            "formats": list(self.formats),
            "previous_formats": list(self.previous_formats),
            "detected_at": self.detected_at,
            "reopened": self.reopened,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DiscoveryEvent:
        """Rebuild a queued event; unknown future fields are ignored."""

        branch_data = data.get("branch") or {}
        movie_data = data.get("movie") or {}
        showtime_data = data.get("showtime")
        return cls(
            kind=str(data.get("kind") or ""),
            branch=Branch(
                **{
                    key: branch_data.get(key)
                    for key in Branch.__dataclass_fields__
                    if key in branch_data
                }
            ),
            movie=Movie(
                **{
                    key: movie_data.get(key)
                    for key in Movie.__dataclass_fields__
                    if key in movie_data
                }
            ),
            date=data.get("date"),
            showtime=Showtime.from_dict(showtime_data) if showtime_data else None,
            booking_url=data.get("booking_url"),
            event_key=str(data.get("event_key") or ""),
            times=tuple(data.get("times") or ()),
            released=bool(data.get("released")),
            sessions=tuple(
                Showtime.from_dict(session) for session in data.get("sessions") or ()
            ),
            formats=tuple(str(item) for item in data.get("formats") or ()),
            previous_formats=tuple(
                str(item) for item in data.get("previous_formats") or ()
            ),
            detected_at=float(data.get("detected_at") or 0.0),
            reopened=bool(data.get("reopened")),
        )


def showtime_map(showtimes: Iterable[Showtime]) -> dict[str, Showtime]:
    return {st.key: st for st in showtimes}
