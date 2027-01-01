"""The time in a spoken or typed command, and the command without it."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

HOME = ZoneInfo("Europe/Dublin")
NOW = datetime(2027, 1, 1, 18, 0, tzinfo=HOME)
HOUR = timedelta(hours=1)


def at(hour, minute=0, day=1):
    return datetime(2027, 1, day, hour, minute, tzinfo=HOME)


@pytest.fixture
def tp(load):
    return load("timed_phrases")


@pytest.mark.parametrize("said,command,want", [
    ("turn off lamp in 10 minutes", "turn off lamp", (at(18, 10), None, None)),
    ("turn off lamp in ten mins", "turn off lamp", (at(18, 10), None, None)),
    ("turn off lamp in twenty five minutes", "turn off lamp", (at(18, 25), None, None)),
    ("turn off lamp in 1h", "turn off lamp", (at(19), None, None)),
    ("turn off lamp after 20 mins", "turn off lamp", (at(18, 20), None, None)),
    ("turn off lamp 10 minutes from now", "turn off lamp", (at(18, 10), None, None)),
    ("in half an hour, turn off lamp", "turn off lamp", (at(18, 30), None, None)),
    ("turn off lamp in a quarter of an hour", "turn off lamp", (at(18, 15), None, None)),
    ("turn off lamp in an hour and a half", "turn off lamp", (at(19, 30), None, None)),
    ("turn off lamp in 1 hour and 20 minutes", "turn off lamp", (at(19, 20), None, None)),
    ("turn off lamp in 1.5 hours", "turn off lamp", (at(19, 30), None, None)),
    ("turn off lamp at 7", "turn off lamp", (at(19), None, None)),
    ("turn off lamp at seven", "turn off lamp", (at(19), None, None)),
    ("turn off lamp at 5", "turn off lamp", (at(5, day=2), None, None)),
    ("turn off lamp at 5pm", "turn off lamp", (at(17, day=2), None, None)),
    ("turn off lamp at 7 p.m", "turn off lamp", (at(19), None, None)),
    ("turn off lamp at 7 o'clock", "turn off lamp", (at(19), None, None)),
    ("turn off lamp at 19.30", "turn off lamp", (at(19, 30), None, None)),
    ("turn off lamp at 7:30", "turn off lamp", (at(19, 30), None, None)),
    ("turn off lamp at 07:30", "turn off lamp", (at(7, 30, day=2), None, None)),
    ("turn off lamp at half past 7", "turn off lamp", (at(19, 30), None, None)),
    ("turn off lamp at quarter to eight", "turn off lamp", (at(19, 45), None, None)),
    ("turn off lamp at midnight", "turn off lamp", (at(0, day=2), None, None)),
    ("turn off lamp at noon", "turn off lamp", (at(12, day=2), None, None)),
    ("turn off lamp tonight at 9", "turn off lamp", (at(21), None, None)),
    ("turn off lamp at 9 tonight", "turn off lamp", (at(21), None, None)),
    ("turn off lamp at 7 in the morning", "turn off lamp", (at(7, day=2), None, None)),
    ("turn on lamp tomorrow at 7am", "turn on lamp", (at(7, day=2), None, None)),
    ("turn on lamp at 7 tomorrow morning", "turn on lamp", (at(7, day=2), None, None)),
    ("tomorrow at 19:30 turn on lamp", "turn on lamp", (at(19, 30, day=2), None, None)),
    ("turn on lamp for an hour", "turn on lamp", (None, HOUR, None)),
    ("turn on lamp until 9pm", "turn on lamp", (None, None, at(21))),
    ("turn on lamp at 7pm for an hour", "turn on lamp", (at(19), HOUR, None)),
    ("turn on lamp for an hour at 7pm", "turn on lamp", (at(19), HOUR, None)),
    ("turn on lamp at 7pm until 9pm", "turn on lamp", (at(19), None, at(21))),
    ("turn on lamp at 11pm until 6am", "turn on lamp", (at(23), None, at(6, day=2))),
    ("set hall to 20 at 7pm", "set hall to 20", (at(19), None, None)),
    ("turn off lamp in 3 days", "turn off lamp", (at(18, day=4), None, None)),
    ("turn off lamp at seven thirty", "turn off lamp", (at(19, 30), None, None)),
    ("turn off lamp at 6 thirty", "turn off lamp", (at(18, 30), None, None)),
    ("turn off lamp at eight oh five pm", "turn off lamp", (at(20, 5), None, None)),
    ("turn off lamp at ten forty five", "turn off lamp", (at(22, 45), None, None)),
])
def test_a_set_time_is_read(tp, said, command, want):
    assert tp.split(said, NOW) == (command, tp.When(*want))


@pytest.mark.parametrize("said,why", [
    ("turn on lamp tomorrow at 7", "am_pm"),
    ("turn off lamp in 9 days", "too_far"),
    ("turn off lamp in 99999999999 hours", "too_far"),
    *((f"turn off lamp {when}", "vague") for when in (
        "later", "in a bit", "tonight", "every day at 7", "at 7 every day", "at sunset",
        "when i leave", "by 7pm", "in 5-10 minutes", "for a while", "soon", "on monday at 7pm",
        "at 25:00", "at 13pm", "before 7pm", "in the morning", "at 7pm and at 9pm",
        "in 10 minutes for 5 minutes until 9pm", "in 0 minutes", "within 10 minutes",
        "tomorrow in 10 minutes", "at ten to eight", "at 7 or 8", "today at 5pm",
        "wednesday at 7pm", "at 7pm wednesday", "on 5 january at 7pm", "on the 5th at 7pm",
        "on january 5 at 7pm", "a week from today", "daily at 7pm", "at 7pm on weekdays",
        "at 7pm each night", "nightly at 7pm", "at 7pm if i'm out", "at 7pm unless i'm home")),
])
def test_any_other_time_is_turned_down(tp, said, why):
    assert tp.split(said, NOW)[1] == why


@pytest.mark.parametrize("hour,said,want", [
    (15, "at 5 tonight", at(17)), (18, "at 5 tonight", at(5, day=2)),
    (15, "at 1 tonight", at(1, day=2)), (15, "at 9 tonight", at(21)),
    (15, "tomorrow night at 5", at(17, day=2))])
def test_tonight_means_the_evening_while_it_is_still_ahead(tp, hour, said, want):
    assert tp.split(f"turn off lamp {said}", at(hour))[1].start == want


def test_clock_change_keeps_the_wall_time(tp):
    now = datetime(2027, 3, 27, 23, 0, tzinfo=HOME)
    when = tp.split("turn on lamp tomorrow at 7am", now)[1]
    assert when.start.astimezone(timezone.utc) == datetime(2027, 3, 28, 6, tzinfo=timezone.utc)


def test_a_delay_across_the_clock_change_is_real_time(tp):
    now = datetime(2027, 3, 28, 0, 30, tzinfo=HOME)
    when = tp.split("turn off lamp in an hour", now)[1]
    assert when.start.timestamp() - now.timestamp() == 3600
