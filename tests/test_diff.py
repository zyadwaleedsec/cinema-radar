"""Watch diffing for seats, booking openings and movie scope."""

from __future__ import annotations

from models import AVAILABLE, NOT_AVAILABLE, SOLD_OUT, Showtime
from watcher import BOOKING_OPENED, NEW_SHOWTIMES, SEATS_AVAILABLE, compute_watch_events


def showtime(
    status: str,
    time: str = "10:45",
    hall: str = "MAX",
    seats=None,
    mid="HO1",
    url: str | None = "https://egy.voxcinemas.com/booking/0047-1",
) -> Showtime:
    return Showtime(
        provider="vox",
        branch_id="almaza",
        date="2026-12-16",
        movie_id=mid,
        movie_name="Avengers",
        time=time,
        hall_type=hall,
        status=status,
        seats_available=seats,
        booking_url=url,
        showtime_id="0047-1",
    )


def watch(time: str = "10:45", hall: str = "MAX", mid="HO1", wid=1):
    return {
        "id": wid,
        "showtime": time,
        "hall_type": hall,
        "movie_id": mid,
    }


def movie_watch(mid="HO1", wid=1):
    return {
        "id": wid,
        "showtime": "*",
        "hall_type": "*",
        "movie_id": mid,
        "scope": "movie",
    }


def test_booking_opened() -> None:
    events = compute_watch_events([showtime(NOT_AVAILABLE)], [showtime(AVAILABLE)], [watch()])
    assert len(events) == 1
    assert events[0][1].kind == BOOKING_OPENED


def test_sold_out_to_seats() -> None:
    events = compute_watch_events(
        [showtime(SOLD_OUT, seats=0)],
        [showtime(AVAILABLE, seats=4)],
        [watch()],
    )
    assert len(events) == 1
    assert events[0][1].kind == SEATS_AVAILABLE
    assert events[0][1].seats_available == 4


def test_a_saved_seat_threshold_no_longer_filters_alerts() -> None:
    # Existing rows may still carry required_seats above 1.  VOX publishes no
    # live count, so the saved number must never hide a show that reopened.
    watch_with_four = {**watch(), "required_seats": 4}
    events = compute_watch_events(
        [showtime(SOLD_OUT, seats=0)],
        [showtime(AVAILABLE, seats=2)],
        [watch_with_four],
    )
    assert [event[1].kind for event in events] == [SEATS_AVAILABLE]
    assert events[0][1].seats_available == 2


def test_every_seat_count_rise_alerts_without_a_threshold() -> None:
    rising = compute_watch_events(
        [showtime(AVAILABLE, seats=2)],
        [showtime(AVAILABLE, seats=4)],
        [{**watch(), "required_seats": 4}],
    )
    assert [event[1].kind for event in rising] == [SEATS_AVAILABLE]
    assert rising[0][1].previous_seats == 2
    assert rising[0][1].seats_available == 4

    another_rise = compute_watch_events(
        [showtime(AVAILABLE, seats=4)],
        [showtime(AVAILABLE, seats=6)],
        [watch()],
    )
    assert [event[1].kind for event in another_rise] == [SEATS_AVAILABLE]
    assert another_rise[0][1].seats_available == 6


def test_unknown_seats_fail_open() -> None:
    events = compute_watch_events(
        [showtime(SOLD_OUT, seats=0)],
        [showtime(AVAILABLE, seats=None)],
        [{**watch(), "required_seats": 4}],
    )
    assert [event[1].kind for event in events] == [SEATS_AVAILABLE]


def test_movie_watch_alerts_when_one_hall_rises() -> None:
    previous = [
        showtime(AVAILABLE, time="10:45", seats=2),
        showtime(AVAILABLE, time="13:30", hall="STANDARD", seats=0),
    ]
    current = [
        showtime(AVAILABLE, time="10:45", seats=4),
        showtime(AVAILABLE, time="13:30", hall="STANDARD", seats=0),
    ]
    events = compute_watch_events(previous, current, [{**movie_watch(), "required_seats": 4}])
    assert [event[1].kind for event in events] == [SEATS_AVAILABLE]
    assert events[0][1].seats_available == 4


def test_movie_watch_alerts_for_every_showtime_that_reopens() -> None:
    previous = [
        showtime(SOLD_OUT, time="10:45", seats=0),
        showtime(SOLD_OUT, time="13:30", hall="STANDARD", seats=0),
    ]
    split_two = [
        showtime(AVAILABLE, time="10:45", seats=2),
        showtime(AVAILABLE, time="13:30", hall="STANDARD", seats=2),
    ]
    required = {**movie_watch(), "required_seats": 4}
    events = compute_watch_events(previous, split_two, [required])
    assert [event[1].kind for event in events] == [SEATS_AVAILABLE]
    assert events[0][1].seats_available == 4
    assert events[0][1].times == ("10:45", "13:30")

    one_hall = [
        showtime(AVAILABLE, time="10:45", seats=4),
        showtime(SOLD_OUT, time="13:30", hall="STANDARD", seats=0),
    ]
    events = compute_watch_events(previous, one_hall, [required])
    assert [event[1].kind for event in events] == [SEATS_AVAILABLE]
    assert events[0][1].seats_available == 4


def test_no_change_no_event() -> None:
    assert compute_watch_events([showtime(AVAILABLE)], [showtime(AVAILABLE)], [watch()]) == []


def test_new_showtime_grouped_once_per_watch() -> None:
    events = compute_watch_events(
        [showtime(AVAILABLE, time="10:45")],
        [showtime(AVAILABLE, time="10:45"), showtime(AVAILABLE, time="13:30")],
        [watch(), watch(wid=2)],
    )
    new = [e for e in events if e[1].kind == NEW_SHOWTIMES]
    assert len(new) == 2  # one grouped event per watcher
    assert new[0][1].times == ("13:30",)


def test_unknown_showtime_does_not_alert() -> None:
    events = compute_watch_events([showtime("UNKNOWN")], [showtime("UNKNOWN")], [watch()])
    assert events == []


def test_movie_watch_aggregates_booking_opened_across_halls() -> None:
    previous = [
        showtime(NOT_AVAILABLE, time="10:45", hall="MAX"),
        showtime(NOT_AVAILABLE, time="13:30", hall="Standard"),
    ]
    current = [
        showtime(AVAILABLE, time="10:45", hall="MAX", seats=20),
        showtime(AVAILABLE, time="13:30", hall="Standard", seats=30),
    ]
    events = compute_watch_events(previous, current, [movie_watch()])
    assert len(events) == 1
    watch_row, event = events[0]
    assert watch_row["id"] == 1
    assert event.kind == BOOKING_OPENED
    assert event.times == ("10:45", "13:30")
    assert event.seats_available == 50


def test_movie_watch_aggregates_freed_seats() -> None:
    previous = [
        showtime(SOLD_OUT, time="10:45", hall="MAX", seats=0),
        showtime(SOLD_OUT, time="13:30", hall="Standard", seats=0),
    ]
    current = [
        showtime(AVAILABLE, time="10:45", hall="MAX", seats=2),
        showtime(AVAILABLE, time="13:30", hall="Standard", seats=4),
    ]
    events = compute_watch_events(previous, current, [movie_watch()])
    assert [(e[1].kind, e[1].times) for e in events] == [(SEATS_AVAILABLE, ("10:45", "13:30"))]
    assert events[0][1].seats_available == 6
    assert events[0][1].previous_status == SOLD_OUT


def test_movie_watch_does_not_duplicate_single_hall_changes() -> None:
    previous = [showtime(NOT_AVAILABLE, time="10:45", hall="MAX")]
    current = [showtime(AVAILABLE, time="10:45", hall="MAX", seats=5)]
    events = compute_watch_events(previous, current, [movie_watch()])
    assert len(events) == 1
    assert events[0][1].kind == BOOKING_OPENED
    assert events[0][1].times == ("10:45",)


def test_showtime_scope_ignores_other_halls() -> None:
    previous = [
        showtime(NOT_AVAILABLE, time="10:45", hall="MAX"),
        showtime(NOT_AVAILABLE, time="13:30", hall="Standard"),
    ]
    current = [
        showtime(AVAILABLE, time="10:45", hall="MAX", seats=5),
        showtime(AVAILABLE, time="13:30", hall="Standard", seats=9),
    ]
    events = compute_watch_events(previous, current, [watch(time="10:45", hall="MAX")])
    assert len(events) == 1
    assert events[0][1].showtime.hall_type == "MAX"


def test_booking_link_appearing_alerts_a_showtime_watch() -> None:
    # The grey placeholder turns into a real, bookable session: the link and
    # the AVAILABLE status arrive together.
    previous = [showtime(SOLD_OUT, url=None)]
    current = [showtime(AVAILABLE, url="https://egy.voxcinemas.com/booking/0047-1")]
    events = compute_watch_events(previous, current, [watch()])
    assert [event[1].kind for event in events] == [BOOKING_OPENED]


def test_booking_link_on_a_still_sold_out_session_does_not_alert() -> None:
    # VOX can attach a booking link while the seat map is still full.  A link
    # alone must never tell the user that seats are usable.
    previous = [showtime(SOLD_OUT, url=None)]
    current = [showtime(SOLD_OUT, url="https://egy.voxcinemas.com/booking/0047-1")]

    assert compute_watch_events(previous, current, [watch()]) == []
    assert compute_watch_events(previous, current, [movie_watch()]) == []


def test_sold_out_link_waits_for_the_status_to_become_available() -> None:
    # The link may appear first; the alert waits for VOX to stop calling the
    # session sold out, then reports returned seats once.
    link = "https://egy.voxcinemas.com/booking/0047-1"
    previous = [showtime(SOLD_OUT, url=None)]
    linked_but_full = [showtime(SOLD_OUT, url=link)]

    assert compute_watch_events(previous, linked_but_full, [watch()]) == []

    events = compute_watch_events(
        linked_but_full,
        [showtime(AVAILABLE, url=link)],
        [watch()],
        previously_bookable={"10:45|MAX"},
    )
    assert [event[1].kind for event in events] == [SEATS_AVAILABLE]
    assert events[0][1].previous_status == SOLD_OUT


def test_booking_link_appearing_alerts_a_movie_watch() -> None:
    previous = [
        showtime(SOLD_OUT, time="10:45", hall="MAX", url=None),
        showtime(SOLD_OUT, time="13:30", hall="Standard", url=None),
    ]
    current = [
        showtime(AVAILABLE, time="10:45", hall="MAX"),
        showtime(AVAILABLE, time="13:30", hall="Standard"),
    ]
    events = compute_watch_events(previous, current, [movie_watch()])
    assert len(events) == 1
    assert events[0][1].kind == BOOKING_OPENED
    assert events[0][1].times == ("10:45", "13:30")


def test_booking_link_appearing_on_a_live_session_is_not_duplicate_news() -> None:
    previous = [showtime(AVAILABLE, seats=10, url=None)]
    current = [showtime(AVAILABLE, seats=10)]
    assert compute_watch_events(previous, current, [watch()]) == []
    assert compute_watch_events(previous, current, [movie_watch()]) == []


def test_refunded_session_reports_seats_came_back() -> None:
    # The session had a link before, sold out, and now has one again.
    previous = [showtime(SOLD_OUT, url=None)]
    current = [showtime(AVAILABLE, seats=8)]

    events = compute_watch_events(
        previous,
        current,
        [watch()],
        previously_bookable={"10:45|MAX"},
    )

    assert [event[1].kind for event in events] == [BOOKING_OPENED]
    assert events[0][1].reopened is True
    assert events[0][1].previous_status == SOLD_OUT


def test_first_time_opening_is_not_marked_as_reopened() -> None:
    previous = [showtime(SOLD_OUT, url=None)]
    current = [showtime(AVAILABLE, seats=8)]

    events = compute_watch_events(previous, current, [watch()])

    assert [event[1].kind for event in events] == [BOOKING_OPENED]
    assert events[0][1].reopened is False


def test_refunded_movie_watch_reports_seats_came_back() -> None:
    previous = [
        showtime(SOLD_OUT, time="10:45", hall="MAX", url=None),
        showtime(SOLD_OUT, time="13:30", hall="Standard", url=None),
    ]
    current = [
        showtime(AVAILABLE, time="10:45", hall="MAX", seats=4),
        showtime(AVAILABLE, time="13:30", hall="Standard", seats=6),
    ]

    events = compute_watch_events(
        previous,
        current,
        [movie_watch()],
        previously_bookable={"10:45|MAX", "13:30|Standard"},
    )

    assert len(events) == 1
    assert events[0][1].kind == BOOKING_OPENED
    assert events[0][1].reopened is True
    assert events[0][1].previous_status == SOLD_OUT
