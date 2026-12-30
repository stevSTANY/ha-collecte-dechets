"""Lecture des horaires de collecte (format « opening_hours » d'OpenStreetMap). Sans dépendance à Home Assistant.

Pour les collectes, seuls les jours comptent ; pour les déchèteries, « hours » lit aussi les heures. Exemples :
« Tu,Fr 05:45-12:45 », « week 1-52/2 Th », « Jan,Apr,Jul,Oct Mo[2] », « 2026 Dec 09,Dec 23 »,
« 2026 Jan 01-2026 Oct 31 week 01-53/2 Tu », « Dec 06-31 off "Fermeture" », « PH off ».
"""
from __future__ import annotations

from calendar import monthrange
from collections.abc import Callable, Iterable
from datetime import date, timedelta
from functools import lru_cache
import re
from typing import Any, NamedTuple

DAYS = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
EXTRA = "exception"
CLOSED = frozenset({"closed", "closing_exception", "public_holiday"})

_DAY = "(?:" + "|".join(DAYS) + ")"
_MONTH = "(?:" + "|".join(MONTHS) + ")"
_WEEK_ITEM = r"\d{1,2}(?:-\d{1,2}(?:/\d{1,2})?)?"
_WEEKS = re.compile(rf"\bweek\s+({_WEEK_ITEM}(?:\s*,\s*{_WEEK_ITEM})*)(?=\s|$)")
_NTH = r"(?:\[-?\d(?:,-?\d)*\])?"
_WEEKDAY_ITEM = rf"(?:PH|{_DAY}(?:-{_DAY})?{_NTH})"
_WEEKDAYS = re.compile(rf"(?:^|\s)({_WEEKDAY_ITEM}(?:\s*,\s*{_WEEKDAY_ITEM})*)$")
_TIMES = re.compile(r"(?:^|\s)(?:24/7|\d{1,2}:\d{2}-\d{1,2}:\d{2}(?:\s*,\s*\d{1,2}:\d{2}-\d{1,2}:\d{2})*)(?=\s|$)")
_YEARS = re.compile(r"(\d{4}(?:-\d{4})?(?:,\d{4}(?:-\d{4})?)*)(?=\s|$)")
_DATES = re.compile(
    rf"(?:(?P<y1>\d{{4}})\s+)?(?:(?P<m1>{_MONTH})\s*)?(?P<d1>\d{{1,2}})?"
    rf"(?:\s*-\s*(?:(?P<y2>\d{{4}})\s+)?(?:(?P<m2>{_MONTH})\s*)?(?P<d2>\d{{1,2}})?)?"
)

type Test = Callable[[date], bool]


class Rule(NamedTuple):
    test: Test
    off: bool
    has_year: bool
    times: list[tuple[int, int]]  # minutes depuis minuit ; vide = pas d'heure écrite


@lru_cache(maxsize=16)
def holidays(year: int) -> frozenset[date]:
    """Jours fériés de France métropolitaine."""
    a, b, c = year % 19, year // 100, year % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    k = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * k) // 451
    month, rest = divmod(h + k - 7 * m + 114, 31)
    easter = date(year, month, rest + 1)
    fixed = ((1, 1), (5, 1), (5, 8), (7, 14), (8, 15), (11, 1), (11, 11), (12, 25))
    return frozenset({date(year, *d) for d in fixed} | {easter + timedelta(days=n) for n in (1, 39, 50)})


def _numbers(text: str) -> set[int]:
    """« 1-17,19-52/2 » → numéros."""
    out: set[int] = set()
    for item in text.replace(" ", "").split(","):
        span, _, step = item.partition("/")
        first, _, last = span.partition("-")
        out.update(range(int(first), int(last or first) + 1, int(step or 1)))
    return out


def _weekday_test(text: str) -> Test:
    allowed: set[tuple[int, int | None]] = set()
    holiday = False
    for item in re.findall(_WEEKDAY_ITEM, text):
        if item == "PH":
            holiday = True
            continue
        names = re.findall(_DAY, item)
        first, last = DAYS.index(names[0]), DAYS.index(names[-1])
        nth = re.search(r"\[(.+)\]", item)
        ranks = [int(n) for n in nth[1].split(",")] if nth else [None]
        for step in range((last - first) % 7 + 1):
            allowed.update(((first + step) % 7, rank) for rank in ranks)

    def test(d: date) -> bool:
        from_end = -((monthrange(d.year, d.month)[1] - d.day) // 7 + 1)
        return holiday and d in holidays(d.year) or any(
            (d.weekday(), rank) in allowed for rank in (None, (d.day - 1) // 7 + 1, from_end)
        )

    return test


def _date(year: int, month: int, day: int | None) -> date:
    """Le jour demandé, ou le dernier du mois."""
    last = monthrange(year, month)[1]
    return date(year, month, min(day or last, last))


def _span_test(y1: int | None, m1: int, d1: int | None, y2: int | None, m2: int, d2: int | None) -> Test:
    if y1:
        start, end = _date(y1, m1, d1 or 1), _date(y2 or y1, m2, d2)
        if end < start and not y2:
            end = _date(y1 + 1, m2, d2)
        return lambda d: start <= d <= end
    first, last = (m1, d1 or 1), (m2, d2 or 31)
    if first <= last:
        return lambda d: first <= (d.month, d.day) <= last
    return lambda d: (d.month, d.day) >= first or (d.month, d.day) <= last


def _times(text: str) -> list[tuple[int, int]]:
    if re.search(r"\b24/7\b", text):
        return [(0, 1440)]
    out = []
    for h1, m1, h2, m2 in re.findall(r"(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})", text):
        start, end = int(h1) * 60 + int(m1), int(h2) * 60 + int(m2)
        out.append((start, 1440 if end in (0, 1439) or end < start else end))
    return sorted(out)


def _rule(text: str) -> Rule:
    """Lève ValueError si le texte n'est pas compris."""
    rest = re.sub(r'"[^"]*"', " ", text)
    rest, closed = re.subn(r"\b(?:off|closed)\b", " ", rest)
    times = _times(rest)
    rest = _TIMES.sub(" ", rest).replace(":", " ")
    rest = " ".join(re.sub(r"\s+\[", "[", rest).split())
    if not rest:
        return Rule(lambda d: True, bool(closed), False, times)
    tests: list[Test] = []

    weeks = _WEEKS.search(rest)
    if weeks:
        numbers = _numbers(weeks[1])
        tests.append(lambda d: d.isocalendar().week in numbers)
        rest = " ".join((rest[: weeks.start()] + " " + rest[weeks.end():]).split())

    weekdays = _WEEKDAYS.search(rest)
    if weekdays:
        tests.append(_weekday_test(weekdays[1]))
        rest = rest[: weekdays.start()].strip()

    has_year = False
    year: int | None = None
    years = _YEARS.match(rest)
    if years:
        has_year = True
        listed = {
            y for item in years[1].split(",") for y in range(int(item[:4]), int(item[-4:]) + 1)
        }
        rest = rest[years.end():].strip()
        if len(listed) == 1 and rest:
            year = listed.pop()  # l'année des dates qui suivent
        elif weeks:
            # « 2026 week 1 » : l'année des semaines, qui peut commencer fin décembre.
            tests.append(lambda d: d.isocalendar().year in listed)
        else:
            tests.append(lambda d: d.year in listed)

    if rest:
        spans: list[Test] = []
        month: int | None = None
        for item in re.split(r"\s*,\s*", rest):
            m = _DATES.fullmatch(item)
            if not m or not item or (m["m1"] is None and (month is None or m["d1"] is None)):
                raise ValueError(f"horaire non compris : {text!r}")
            month = MONTHS.index(m["m1"]) + 1 if m["m1"] else month
            if m["y1"]:
                year, has_year = int(m["y1"]), True
            d1 = int(m["d1"]) if m["d1"] else None
            month2 = MONTHS.index(m["m2"]) + 1 if m["m2"] else month
            d2 = int(m["d2"]) if m["d2"] else (None if m["m2"] else d1)
            spans.append(_span_test(year, month, d1, int(m["y2"]) if m["y2"] else None, month2, d2))
            month = month2
        tests.append(lambda d: any(span(d) for span in spans))

    if not tests:
        raise ValueError(f"horaire non compris : {text!r}")
    return Rule(lambda d: all(test(d) for test in tests), bool(closed), has_year, times)


def _split(text: str) -> Iterable[str]:
    return (part.strip() for part in re.split(r';(?=(?:[^"]*"[^"]*")*[^"]*$)', text) if part.strip())


def dates(
    schedules: list[dict[str, Any]], first: date, last: date, unknown: Callable[[str], None] | None = None
) -> tuple[set[date], set[date]]:
    """(jours de collecte, collectes annulées) d'un service entre deux dates, reports compris."""
    groups: dict[str, list[Test]] = {"regular": [], "closed": [], "extra": []}
    for schedule in schedules:
        kind = schedule.get("schedule_type")
        start = date.fromisoformat(schedule["start_at"][:10]) if schedule.get("start_at") else date.min
        end = date.fromisoformat(schedule["end_at"][:10]) if schedule.get("end_at") else date.max
        for text in _split(schedule.get("opening_hours") or ""):
            try:
                test, off, has_year, _ = _rule(text)
            except (ValueError, IndexError):
                if unknown:
                    unknown(text)
                continue
            group = "closed" if off or kind in CLOSED else "extra" if kind == EXTRA else "regular"
            # La fin d'une règle régulière est celle de l'année en cours, et la règle est reconduite :
            # la suivre viderait le calendrier chaque mois de décembre.
            until = date.max if has_year or group == "regular" else end
            groups[group].append(lambda d, test=test, start=start, until=until: start <= d <= until and test(d))
    out, cancelled = set(), set()
    for n in range((last - first).days + 1):
        d = first + timedelta(days=n)
        if any(t(d) for t in groups["extra"]):
            out.add(d)
        elif any(t(d) for t in groups["regular"]):
            (cancelled if any(t(d) for t in groups["closed"]) else out).add(d)
    return out, cancelled


def hours(text: str | None, first: date, count: int) -> dict[date, list[tuple[int, int]]] | None:
    """Heures d'ouverture de chaque jour, en minutes. Une règle remplace celles d'avant. None si pas compris."""
    try:
        rules = [_rule(part) for part in _split(text or "")]
    except (ValueError, IndexError):
        return None
    if not rules:
        return None
    out = {}
    for n in range(count):
        d = first + timedelta(days=n)
        rule = next((r for r in reversed(rules) if r.test(d)), None)
        out[d] = [] if rule is None or rule.off else rule.times or [(0, 1440)]
    return out


SPOKEN_DAYS = ("Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche")
SPOKEN_MONTHS = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)


def spoken(day: date, today: date) -> str:
    """« Aujourd'hui », « Demain », « Hier », sinon « Mercredi 6 janvier, dans 7 jours »."""
    left = (day - today).days
    if left in (-1, 0, 1):
        return ("Aujourd'hui", "Demain", "Hier")[left]
    number = "1er" if day.day == 1 else day.day
    when = f"dans {left} jours" if left > 0 else f"il y a {-left} jours"
    return f"{SPOKEN_DAYS[day.weekday()]} {number} {SPOKEN_MONTHS[day.month - 1]}, {when}"
