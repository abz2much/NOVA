"""The time in a command: "in 10 minutes", "at 7pm", "for an hour".

split() takes the time out of a sentence. It reads only a set time; anything
else (a vague time, a repeat, a condition) is named as such, so a command is
never run at a guessed time. Pure: no Home Assistant, no clock of its own.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from typing import Optional

MAX_AHEAD = timedelta(days=7)

# A time, a delay or a length of time, set or not. A bare number counts as a
# time only up to 12, and not in "50%".
_HOUR = (r"(?:(?:1[0-2]|0?[1-9])(?!\d|[.:]\d|\s*(?:%|percent|degrees|°))"
         r"|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|half\s+past|quarter)")
_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
          r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
LATER_RE = re.compile(
    r"\b(?:(?:in|for|after|within)\s+(?:\w+\s+){0,3})?(?:\d+\s*)?(?:secs?|seconds?|mins?|minutes?|hrs?|hours?)\b"
    r"|\b(?:in|for|after|within|every)\s+(?:\d+\s*[smh]|(?:\w+\s+){1,2}(?:days?|weeks?))\b"
    r"|\b(?:in|for|after)\s+a\s+(?:(?:little|short)\s+)?(?:bit|while|moment)\b"
    r"|\b(?:at|by|until|till|before|after|from|around)\s+(?:about\s+)?"
    r"(?:\d{1,2}(?:[:.]\d{2})?\s*(?:[ap]\.?m\b\.?|o'?clock)|\d{1,2}[:.]\d{2}|" + _HOUR
    + r")(?!\w)"
    r"|\b(?:in|at|by|for|until|till|before|after|from|every|this|next)\s+(?:the\s+)?"
    r"(?:midnight|noon|midday|sunset|sunrise|dusk|dawn|day|night|morning|afternoon|evening"
    r"|week|weekend|bed|bedtime|breakfast|lunch|dinner)\b(?!\s+room)"
    r"|\b(?:when|whenever|once|as\s+soon\s+as|if|unless)\b"
    r"|\b(?:mon|tues|wednes|thurs|fri|satur|sun|week)days?\b"
    r"|\b(?:daily|nightly|weekly|weekends?|each\s+\w+)\b"
    r"|\b\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MONTH + r"\b|\b" + _MONTH + r"\s+\d"
    r"|\bon\s+the\s+\d{1,2}(?:st|nd|rd|th)\b"
    r"|\b(?:later|soon|overnight|tonight|tomorrow)\b(?:\s+(?:morning|afternoon|evening|night))?"
    r"|\bfrom\s+(?:now|today)\b")

ONES = {word: n for n, word in enumerate(
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen".split(), 1)}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}
_WORD_NUMBER = (r"(?:(?:" + "|".join(_TENS) + r")(?:[\s-](?:" + "|".join(list(ONES)[:9])
                + r"))?|" + "|".join(sorted(ONES, key=len, reverse=True)) + r"|an?)")
_AMOUNT = r"(?:\d+(?:\.\d+)?|" + _WORD_NUMBER + r")"
_UNIT = r"(?:seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h|days?|weeks?)\b"
_UNIT_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
_PART = _AMOUNT + r"(?:\s+and\s+a\s+half)?\s*" + _UNIT
_LENGTH = (r"(?:(?:about|just|the\s+next)\s+)?(?P<NAME>half\s+an?\s+hour|(?:a\s+)?quarter\s+of\s+an\s+hour"
           r"|three\s+quarters\s+of\s+an\s+hour"
           r"|" + _PART + r"(?:\s+and\s+a\s+half|(?:,?\s+and)?\s+" + _PART + r")?)")

_CLOCK_HOUR = r"(?:\d{1,2}|" + "|".join(list(ONES)[:12]) + r")"
# The minutes in "seven thirty" and "eight oh five".
_MINUTES = (r"(?:oh\s+(?:" + "|".join(list(ONES)[:9]) + r")|(?:" + "|".join(_TENS)
            + r")(?:[\s-](?:" + "|".join(list(ONES)[:9]) + r"))?|" + "|".join(list(ONES)[9:])
            + r")")
_CLOCK = (r"(?P<NAME>midnight|noon|midday|half\s+past\s+" + _CLOCK_HOUR
          + r"|quarter\s+(?:past|to)\s+" + _CLOCK_HOUR
          + r"|\d{1,2}[:.]\d{2}|" + _CLOCK_HOUR + r"(?:\s+" + _MINUTES + r"\b)?)"
          r"(?:\s*(?P<NAME_half>[ap])\.?m\b\.?|\s*o'?clock)?"
          # "at ten to eight" and "at 7 or 8" are not ten o'clock and seven.
          r"(?![\w:%°-]|\.\d|\s*(?:percent|degrees)|\s+(?:to|past|or)\b|\s+\d)")
_PARTS = "morning|afternoon|evening|night"
_DAY = (r"(?P<NAME>today|tonight|tomorrow(?:\s+(?:" + _PARTS + r"))?|this\s+(?:" + _PARTS
        + r")|in\s+the\s+(?:" + _PARTS + r")|at\s+night)")


def _as(pattern: str, name: str) -> str:
    """The pattern with its group named, so one clause can use it twice."""
    return pattern.replace("NAME", name)


def _clause(pattern: str) -> re.Pattern:
    return re.compile(r"(?:^|\s|,)" + pattern + r"(?=$|\s|,)")


_IN_RE = _clause(r"(?:in|after)\s+" + _as(_LENGTH, "len") + r"(?:\s+from\s+now|'?s?\s+time)?")
_FROM_NOW_RE = _clause(_as(_LENGTH, "len") + r"\s+from\s+now")
_FOR_RE = _clause(r"for\s+" + _as(_LENGTH, "len"))
_AT_RE = _clause(r"(?:" + _as(_DAY, "day") + r",?\s+)?at\s+" + _as(_CLOCK, "clock")
                 + r"(?:\s+" + _as(_DAY, "day2") + r")?(?:\s+" + _as(_DAY, "day3") + r")?")
_UNTIL_RE = _clause(r"(?:until|till)\s+(?:" + _as(_DAY, "day") + r"\s+at\s+)?"
                    + _as(_CLOCK, "clock") + r"(?:\s+" + _as(_DAY, "day2") + r")?"
                    + r"(?:\s+" + _as(_DAY, "day3") + r")?")


@dataclass(frozen=True)
class When:
    """start None means now. lasts or end: how long before it is put back."""
    start: Optional[datetime] = None
    lasts: Optional[timedelta] = None
    end: Optional[datetime] = None


class _Unclear(ValueError):
    """Its text is the reason split() gives."""


def _number(text: str) -> float:
    if text[0].isdigit():
        return float(text)
    if text in ("a", "an"):
        return 1
    return sum(_TENS.get(word) or ONES[word] for word in re.split(r"[\s-]", text))


def _length(text: str) -> timedelta:
    if text.startswith("three quarters"):
        seconds = 2700.0
    elif text.startswith("half"):
        seconds = 1800.0
    elif "quarter" in text:
        seconds = 900.0
    else:
        seconds, unit = 0.0, 0
        for part in re.finditer(r"(" + _AMOUNT + r")(\s+and\s+a\s+half)?\s*(" + _UNIT + ")", text):
            unit = _UNIT_SECONDS[part.group(3)[0]]
            seconds += (_number(part.group(1)) + (0.5 if part.group(2) else 0)) * unit
        if text.endswith("half"):
            seconds += unit / 2
    if seconds <= 0:
        raise _Unclear("vague")
    if seconds > MAX_AHEAD.total_seconds():
        raise _Unclear("too_far")
    return timedelta(seconds=seconds)


def _later(moment: datetime, by: timedelta) -> datetime:
    """Real time passed, whatever the clocks do in between."""
    return (moment.astimezone(timezone.utc) + by).astimezone(moment.tzinfo)


def _hour(text: str) -> int:
    return int(text) if text.isdigit() else ONES[text]


def _clock(match: re.Match, after: datetime, now: datetime) -> datetime:
    """The first moment after ``after`` that the words can mean."""
    text, half = match.group("clock"), match.group("clock_half")
    day = " ".join(match.group(g) or "" for g in ("day", "day2", "day3"))
    minute, exact = 0, False            # exact: no am or pm is needed
    if text in ("midnight", "noon", "midday"):
        hour, exact = (0 if text == "midnight" else 12), True
    elif text.startswith("half"):
        hour, minute = _hour(text.split()[-1]), 30
    elif text.startswith("quarter"):
        hour = _hour(text.split()[-1])
        minute = -15 if re.search(r"\sto\s", text) else 15
    elif re.search(r"[:.]", text):
        spoken, minutes = re.split(r"[:.]", text)
        hour, minute = int(spoken), int(minutes)
        exact = half is None and (len(spoken) == 2 and spoken[0] == "0" or hour > 12 or hour == 0)
    else:
        spoken, _, minutes = text.partition(" ")
        hour = _hour(spoken)
        minute = int(_number(minutes.removeprefix("oh ").strip())) if minutes else 0
    if minute > 59 or hour > 23 or (not exact and not 1 <= hour <= 12):
        raise _Unclear("vague")

    night = "night" in day                         # tonight, tomorrow night
    if exact:
        hours = [hour]
    else:
        am, pm = hour % 12, hour % 12 + 12
        if half:
            hours = [am if half == "a" else pm]
        elif "morning" in day:
            hours = [am]
        elif "afternoon" in day or "evening" in day:
            hours = [pm]
        elif night:
            # Five tonight is this evening; one tonight is after midnight.
            hours = [am, pm] if am == 5 else [am if am < 5 else pm]
        elif "tomorrow" in day:
            raise _Unclear("am_pm")
        else:
            hours = [am, pm]

    options = []
    fixed = "today" in day or "this" in day or "tomorrow" in day or "tonight" in day
    for offset in ([1 if "tomorrow" in day else 0] if fixed else range(3)):
        for each in hours:
            # One o'clock tonight is after midnight.
            extra = 1 if night and fixed and each < 6 else 0
            date = now.date() + timedelta(days=offset + extra)
            base = datetime.combine(date, time(each), tzinfo=now.tzinfo)
            moment = base + timedelta(minutes=minute)        # wall time
            if moment.timestamp() > after.timestamp():
                options.append(moment)
    if not options:
        raise _Unclear("vague")
    return min(options, key=datetime.timestamp)


def split(text: str, now: datetime) -> tuple[str, When | str]:
    """The command without its time, and the time; or, in place of the time,
    "am_pm" (either would fit), "too_far" or "vague". text is lower case,
    now is local time."""
    found = {}
    rest = text
    for name, pattern in (("until", _UNTIL_RE), ("for", _FOR_RE), ("in", _IN_RE),
                          ("now", _FROM_NOW_RE), ("at", _AT_RE)):
        match = pattern.search(rest)
        if match:
            found[name] = match
            rest = f"{rest[:match.start()]} {rest[match.end():]}"
    rest = re.sub(r"\s+", " ", rest).strip(" ,")
    starts = [name for name in ("in", "now", "at") if name in found]
    if (not found or len(starts) > 1 or ("until" in found and "for" in found)
            or LATER_RE.search(rest)):
        return rest, "vague"
    try:
        start = end = lasts = None
        if "at" in found:
            start = _clock(found["at"], now, now)
        elif starts:
            start = _later(now, _length(found[starts[0]].group("len")))
        if "for" in found:
            lasts = _length(found["for"].group("len"))
        if "until" in found:
            end = _clock(found["until"], start or now, now)
        last = end or _later(start or now, lasts or timedelta())
        if last.timestamp() - now.timestamp() > MAX_AHEAD.total_seconds():
            return rest, "too_far"
    except _Unclear as why:
        return rest, str(why)
    return rest, When(start, lasts, end)
