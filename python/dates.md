# Python: dates

## Parse a month and day together with a year

**Applies:** python · **Seen on:** Python 3.10; Python 3.14.7, which warns that 3.15 changes the default · **Caught by:** a test with 29 February; `python -W error::DeprecationWarning` turns 3.14's warning into a failure · **Recorded cases:** 1

`strptime("February 29", "%B %d")` has no year to go on, so it uses 1900, which
is not a leap year, and raises `ValueError`. `date.replace(year=...)` fails the
same way for 29 February in any common year. Parse a month-day with a leap year
added (`f"{text} 2000"`, `"%B %d %Y"`). Then decide in code what 29 February
becomes in a common year, instead of letting it raise. Python 3.14 warns:
"Parsing dates involving a day of month without a year specified is ambiguous
and fails to parse leap day. The default behavior will change in Python 3.15".

```python
# BAD
date1 = datetime.datetime.strptime(birthday, "%B %d").replace(year=datetime.date.today().year).date()
```

```python
import datetime

LEAP_YEAR = 2000


def next_birthday(month_day, today):
    """The next birthday on or after today; 29 February is 1 March in a common year."""
    born = datetime.datetime.strptime(f"{month_day} {LEAP_YEAR}", "%B %d %Y").date()
    for year in (today.year, today.year + 1):
        try:
            candidate = born.replace(year=year)
        except ValueError:                        # 29 February, common year: a decision
            candidate = datetime.date(year, 3, 1)
        if candidate >= today:
            return candidate
    raise AssertionError("unreachable: next year always has a candidate")


assert next_birthday("February 29", datetime.date(2026, 10, 12)) == datetime.date(2027, 3, 1)
assert next_birthday("February 29", datetime.date(2027, 10, 12)) == datetime.date(2028, 2, 29)
assert next_birthday("October 6", datetime.date(2026, 10, 12)) == datetime.date(2027, 10, 6)
```

## Subtract aware datetimes in UTC, and roll the start, not the difference

**Applies:** python · **Seen on:** Python 3.14.10, `zoneinfo` with the system tzdata · **Caught by:** tests at fabricated moments in the weeks of a DST switch, one of them for a zone that switches on other dates · **Recorded cases:** 1

Two aware datetimes that carry the same `tzinfo` object subtract as wall clocks: Python
ignores their offsets, so across a DST switch the difference is an hour off.
`ZoneInfo("CET")` is cached, so every datetime built with it shares one object, and the
trap fires on the most natural code. Convert both to UTC before subtracting. A countdown
to a weekly event has a second trap: when the event is past, add the week to the start,
never to the difference, or the start you show (and convert to someone's local zone) is
last week's, an hour off whenever their DST rules differ from yours.

```python
# BAD
until = then - now                      # both carry ZoneInfo("CET"): wall-clock difference
if until.total_seconds() < 0:
    until += datetime.timedelta(days=7)  # then is still last week's start
```

```python
import datetime
import zoneinfo

CET = zoneinfo.ZoneInfo("CET")
THURSDAY, START = 3, datetime.time(20, 30)


def next_start(now):
    """The next Thursday 20:30 show time at or after the aware moment now."""
    show_now = now.astimezone(CET)
    day = show_now.date() + datetime.timedelta(days=(THURSDAY - show_now.weekday()) % 7)
    start = datetime.datetime.combine(day, START, tzinfo=CET)
    if start.astimezone(datetime.UTC) < now.astimezone(datetime.UTC):
        start = datetime.datetime.combine(day + datetime.timedelta(days=7), START, tzinfo=CET)
    return start                                  # the start rolled, never the difference


def time_left(now):
    """Real time left: both moments in UTC, whatever tzinfo they carry."""
    return next_start(now).astimezone(datetime.UTC) - now.astimezone(datetime.UTC)


now = datetime.datetime(2027, 3, 25, 21, 0, tzinfo=CET)       # Thursday, CET; CEST from Sunday
assert next_start(now) - now == datetime.timedelta(days=6, hours=23, minutes=30)  # wall clock
assert time_left(now) == datetime.timedelta(days=6, hours=22, minutes=30)         # real
new_york = zoneinfo.ZoneInfo("America/New_York")
assert next_start(now).astimezone(new_york).strftime("%H:%M %Z") == "14:30 EDT"
week_before = datetime.datetime(2027, 3, 11, 21, 0, tzinfo=CET)  # US on EDT since 14 March
assert next_start(week_before).astimezone(new_york).strftime("%H:%M %Z") == "15:30 EDT"
```
