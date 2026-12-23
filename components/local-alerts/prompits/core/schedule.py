"""When something runs next: times of day on business days, with a calendar the caller plugs in.

A calendar says which days count (a market's trading days, an office's working days). The helpers here know nothing
about any market: the caller passes a calendar, the times of day and the time zone they are read in. Everything is
pure and takes `now` from its caller, so a run that was missed while its program was off is still found later: `due`
lists every day whose time passed after the last run, oldest first, and the caller decides how many to catch up.

`When` is a whole rule a person can say: some times of day, on which days (every day, weekdays, chosen weekdays, the
calendar's business days, or a list of dates), read in one time zone, until an optional last day. `next_runs` gives the
next few moments (a draft shows them before anything is made) and `missed` the moments that passed while the program
was off. Clock times survive daylight saving: a time that doesn't exist that day runs at the first moment after it, and
a time that happens twice runs once, the first time. Built from the dispatcher's `_compute_next_occurrence`
(prompits/dispatcher/boss.py), which keeps its own copy for the jobs it schedules.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Iterable, List, Optional, Protocol, Sequence
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MOST_DAYS = 370  # how far the helpers look for a business day before they give up (a year and a little)


class Calendar(Protocol):
    def is_business_day(self, day: date) -> bool:
        ...


@dataclass(frozen=True)
class WeekdayCalendar:
    """Monday to Friday, less `days_off`, plus `extra_days` (a weekend day that counts, such as a make-up day)."""
    days_off: frozenset = field(default_factory=frozenset)
    extra_days: frozenset = field(default_factory=frozenset)
    weekend: tuple = (5, 6)

    @classmethod
    def of(cls, days_off: Iterable = (), extra_days: Iterable = (), weekend: Sequence[int] = (5, 6)) -> 'WeekdayCalendar':
        return cls(frozenset(map(as_date, days_off)), frozenset(map(as_date, extra_days)), tuple(weekend))

    def is_business_day(self, day: date) -> bool:
        if day in self.extra_days:
            return True
        return day.weekday() not in self.weekend and day not in self.days_off


def as_date(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def as_time(value) -> time:
    if isinstance(value, time):
        return value
    hours, minutes = str(value).split(':')[:2]
    return time(int(hours), int(minutes))


def aware(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        raise ValueError('Give the moment with its time zone.')
    return moment


def next_business_day(day: date, calendar: Calendar, *, include: bool = False) -> date:
    """The first business day after `day` (or `day` itself when `include` and it counts)."""
    current = day if include else day + timedelta(days=1)
    for _ in range(MOST_DAYS):
        if calendar.is_business_day(current):
            return current
        current += timedelta(days=1)
    raise ValueError('The calendar has no business day within a year.')


def previous_business_day(day: date, calendar: Calendar, *, include: bool = False) -> date:
    """The last business day before `day` (or `day` itself when `include` and it counts)."""
    current = day if include else day - timedelta(days=1)
    for _ in range(MOST_DAYS):
        if calendar.is_business_day(current):
            return current
        current -= timedelta(days=1)
    raise ValueError('The calendar has no business day within a year.')


def moment_on(day: date, at, zone: str) -> datetime:
    """`at` (a time of day, or 'HH:MM') on `day` in the time zone `zone`, in UTC."""
    return datetime.combine(day, as_time(at), ZoneInfo(zone)).astimezone(timezone.utc)


def next_run(after: datetime, times: Sequence, zone: str, calendar: Calendar) -> datetime:
    """The first of `times` on a business day strictly after `after`, in UTC."""
    after = aware(after)
    ordered = sorted(map(as_time, times))
    if not ordered:
        raise ValueError('Name at least one time of day.')
    day = after.astimezone(ZoneInfo(zone)).date()
    if calendar.is_business_day(day):
        for at in ordered:
            moment = moment_on(day, at, zone)
            if moment > after:
                return moment
    return moment_on(next_business_day(day, calendar), ordered[0], zone)


def last_run(at_or_before: datetime, time_of_day, zone: str, calendar: Calendar) -> datetime:
    """The latest `time_of_day` on a business day at or before `at_or_before`, in UTC."""
    at_or_before = aware(at_or_before)
    day = at_or_before.astimezone(ZoneInfo(zone)).date()
    if calendar.is_business_day(day) and moment_on(day, time_of_day, zone) <= at_or_before:
        return moment_on(day, time_of_day, zone)
    return moment_on(previous_business_day(day, calendar), time_of_day, zone)


def due(since: Optional[date], now: datetime, time_of_day, zone: str, calendar: Calendar, *, most: int = 5) -> List[date]:
    """The business days, oldest first, whose `time_of_day` has passed by `now` and that come after `since` (the last
    day already done; None when nothing was done yet, which makes only the latest day due). At most `most` days: the
    newest ones, so a program off for a month catches up on its last few days only."""
    latest = last_run(now, time_of_day, zone, calendar).astimezone(ZoneInfo(zone)).date()
    if since is None:
        return [latest]
    since = as_date(since)
    days: List[date] = []
    day = latest
    while day > since and len(days) < most:
        days.append(day)
        day = previous_business_day(day, calendar)
    return sorted(days)


# ---- a whole rule: When ------------------------------------------------------------------------------------------

EVERY_DAY, WEEKDAYS, DAYS_OF_WEEK, BUSINESS_DAYS, DATES = 'every_day', 'weekdays', 'days_of_week', 'business_days', 'dates'
DAY_KINDS = (EVERY_DAY, WEEKDAYS, DAYS_OF_WEEK, BUSINESS_DAYS, DATES)
WEEKDAY_NAMES = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')
MOST_TIMES = 24     # times of day one rule may name
MOST_DATES = 366    # dates one rule may name
MOST_MISSED = 400   # moments `missed` gives at most (the newest)


def zone_of(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(str(name))
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError(f'{name!r} is not a time zone this computer knows.') from None


@dataclass(frozen=True)
class When:
    """Some times of day on some days, read in `zone`.

    - `days`: EVERY_DAY, WEEKDAYS (Monday to Friday), DAYS_OF_WEEK (`weekdays`: 0 for Monday to 6 for Sunday),
      BUSINESS_DAYS (the days the calendar passed to the helpers counts) or DATES (only `dates`).
    - `day_zone`: the zone a business day is judged in, when the calendar keeps another zone's days (that place's own
      date); the rule's own zone when left out.
    - `until`: the last day it runs (in `zone`), or None for no end.
    """
    times: tuple
    days: str = EVERY_DAY
    zone: str = 'UTC'
    weekdays: frozenset = field(default_factory=frozenset)
    dates: tuple = ()
    until: Optional[date] = None
    day_zone: Optional[str] = None

    @classmethod
    def of(cls, *, times: Iterable, days: str = EVERY_DAY, zone: str = 'UTC', weekdays: Iterable = (), dates: Iterable = (),
           until=None, day_zone: Optional[str] = None) -> 'When':
        """A checked rule: times as 'HH:MM' or times of day, weekdays as 0 to 6 or 'mon' to 'sun'."""
        ordered = tuple(sorted(set(map(as_time, times))))
        if not ordered:
            raise ValueError('Name at least one time of day.')
        if len(ordered) > MOST_TIMES:
            raise ValueError(f'Name at most {MOST_TIMES} times of day.')
        if days not in DAY_KINDS:
            raise ValueError('Choose which days: ' + ', '.join(DAY_KINDS) + '.')
        zone_of(zone)
        if day_zone is not None:
            zone_of(day_zone)
        chosen = frozenset(_weekday(day) for day in weekdays)
        if days == DAYS_OF_WEEK and not chosen:
            raise ValueError('Choose at least one day of the week.')
        listed = tuple(sorted(set(map(as_date, dates))))
        if days == DATES and not listed:
            raise ValueError('Name at least one date.')
        if len(listed) > MOST_DATES:
            raise ValueError(f'Name at most {MOST_DATES} dates.')
        return cls(ordered, days, str(zone), chosen if days == DAYS_OF_WEEK else frozenset(),
                   listed if days == DATES else (), as_date(until) if until else None, day_zone)

    def counts(self, day: date, moment: datetime, calendar: Optional[Calendar]) -> bool:
        """Whether a run at `moment`, on `day` of the rule's own zone, falls on a day the rule runs."""
        if self.until is not None and day > self.until:
            return False
        if self.days == EVERY_DAY:
            return True
        if self.days == WEEKDAYS:
            return day.weekday() < 5
        if self.days == DAYS_OF_WEEK:
            return day.weekday() in self.weekdays
        if self.days == DATES:
            return day in self.dates
        if calendar is None:
            raise ValueError('A rule on business days needs a calendar.')
        judged = moment.astimezone(ZoneInfo(self.day_zone)).date() if self.day_zone else day
        return calendar.is_business_day(judged)


def _weekday(value) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 6:
        return value
    text = str(value).strip().lower()[:3]
    if text in WEEKDAY_NAMES:
        return WEEKDAY_NAMES.index(text)
    raise ValueError(f'{value!r} is not a day of the week.')


def wall_time(day: date, at, zone: str) -> datetime:
    """`at` on `day` as a clock in `zone` shows it, in UTC. A time the clock skips that day (daylight saving starting)
    is the first moment after it; a time the clock shows twice (daylight saving ending) is the first of the two."""
    place = zone_of(zone)
    clock = datetime.combine(day, as_time(at))
    first = clock.replace(tzinfo=place, fold=0).astimezone(timezone.utc)
    if first.astimezone(place).replace(tzinfo=None) == clock:
        return first
    # Skipped: the clock jumps over it. The first moment after it is when the jump lands, between the two readings.
    low = min(first, clock.replace(tzinfo=place, fold=1).astimezone(timezone.utc))
    high = max(first, clock.replace(tzinfo=place, fold=1).astimezone(timezone.utc))
    while high - low > timedelta(seconds=1):
        middle = low + (high - low) / 2
        if middle.astimezone(place).replace(tzinfo=None) >= clock:
            high = middle
        else:
            low = middle
    return high.replace(microsecond=0)


def _moments(when: When, after: datetime, calendar: Optional[Calendar]):
    """Every moment of the rule strictly after `after`, in order, for as long as the rule has days left."""
    after = aware(after).astimezone(timezone.utc)
    place = ZoneInfo(when.zone)
    if when.days == DATES:
        days = iter(d for d in when.dates if d >= after.astimezone(place).date() - timedelta(days=1))
    else:
        start = after.astimezone(place).date() - timedelta(days=1)
        days = (start + timedelta(days=k) for k in range(MOST_DAYS * 2))
    for day in days:
        if when.until is not None and day > when.until:
            return
        for at in when.times:
            moment = wall_time(day, at, when.zone)
            if moment > after and when.counts(day, moment, calendar):
                yield moment


def next_runs(when: When, after: datetime, calendar: Optional[Calendar] = None, count: int = 3) -> List[datetime]:
    """The next `count` moments the rule runs strictly after `after`, in UTC; fewer when it ends sooner."""
    found: List[datetime] = []
    for moment in _moments(when, after, calendar):
        found.append(moment)
        if len(found) >= count:
            break
    return found


def next_run_of(when: When, after: datetime, calendar: Optional[Calendar] = None) -> Optional[datetime]:
    """The next moment the rule runs strictly after `after`, or None when it has ended."""
    runs = next_runs(when, after, calendar, 1)
    return runs[0] if runs else None


def missed(when: When, since: datetime, now: datetime, calendar: Optional[Calendar] = None, *,
           most: int = MOST_MISSED) -> List[datetime]:
    """The moments the rule ran past after `since` and at or before `now`, oldest first: the runs a program that was
    asleep or off still owes. At most `most`, the newest; the caller decides which of them to run."""
    now = aware(now).astimezone(timezone.utc)
    since = max(aware(since).astimezone(timezone.utc), now - timedelta(days=MOST_DAYS))
    found: List[datetime] = []
    for moment in _moments(when, since, calendar):
        if moment > now:
            break
        found.append(moment)
    return found[-most:] if most else []


__all__ = ['BUSINESS_DAYS', 'Calendar', 'DATES', 'DAYS_OF_WEEK', 'DAY_KINDS', 'EVERY_DAY', 'WEEKDAYS', 'WeekdayCalendar',
           'When', 'as_date', 'as_time', 'due', 'last_run', 'missed', 'moment_on', 'next_business_day', 'next_run',
           'next_run_of', 'next_runs', 'previous_business_day', 'wall_time', 'zone_of']
