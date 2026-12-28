"""Lecture des horaires, sans Home Assistant ni réseau : python tests/run_schedule.py"""
import importlib.util, pathlib
from datetime import date
# Chargé seul : le dossier contient un calendar.py qui cacherait celui de Python.
s = importlib.util.spec_from_file_location("schedule", pathlib.Path(__file__).parents[1] / "custom_components/collecte_dechets/schedule.py")
schedule = importlib.util.module_from_spec(s); s.loader.exec_module(schedule)

A, B = date(2026, 12, 21), date(2027, 12, 31)


def run(*rules, first=A, last=B):
    unknown = []
    rows = [
        {"schedule_type": r[0], "opening_hours": r[1], "start_at": (r[2] + "T00:00:00.000+00:00") if len(r) > 2 else None,
         "end_at": (r[3] + "T00:00:00.000+00:00") if len(r) > 3 else None}
        for r in rules
    ]
    return [d.isoformat() for d in sorted(schedule.dates(rows, first, last, unknown.append))], unknown


def one(text, count=4, **k):
    days, unknown = run(("regular", text), **k)
    assert not unknown, unknown
    return days[:count]


assert one("Tu,Fr 05:45-12:45") == ["2026-12-22", "2026-12-25", "2026-12-29", "2027-01-01"]
assert one("Mo-We", 3) == ["2026-12-21", "2026-12-22", "2026-12-23"]
assert one("2026 week 1-53/2 Mo 13:00-22:00") == ["2026-12-28"]
assert one("2027 week 1-52/2 Mo", 2) == ["2027-01-04", "2027-01-18"]
assert one("2026-2027 week 1-17,19-52 Mo", 2) == ["2026-12-21", "2027-01-04"]
assert one("Jan,Apr,Jul,Oct Mo[2] 05:00-12:00") == ["2027-01-11", "2027-04-12", "2027-07-12", "2027-10-11"]
assert one("Mo [2,4]", 2) == ["2026-12-28", "2027-01-11"] and one("Mo[-1]", 2) == ["2026-12-28", "2027-01-25"]
assert one("2026 Dec 09,Dec 23 00:00-23:59") == ["2026-12-23"]
assert one("2025 Jan 17,2026 Jan 16,2027 Jan 15 06:00-23:59") == ["2027-01-15"]
assert one("Jan-Jul,Sep-Nov We")[0] == "2027-01-06" and "2027-08-04" not in one("Jan-Jul,Sep-Nov We", 99)
assert one("2024-2027 Dec: We[2,4] 09:00-19:00") == ["2026-12-23", "2027-12-08", "2027-12-22"]
assert one("2026 Jan 01-2026 Dec 31 week 01-53/2 Tu 00:00-24:00") == ["2026-12-29"]
assert one("Dec 30-Jan 2") == ["2026-12-30", "2026-12-31", "2027-01-01", "2027-01-02"]
assert one("Jan 04-31 Th", 9) == ["2027-01-07", "2027-01-14", "2027-01-21", "2027-01-28"]
# La règle de l'année est reconduite, une fermeture sans année s'arrête à sa date de fin.
assert run(("regular", "Fr", "2026-01-01", "2026-12-31"))[0][:3] == ["2026-12-25", "2027-01-01", "2027-01-08"]
assert run(("regular", "Fr"), ("closed", 'Dec 06-31 off "Fermeture"', "2026-12-06", "2026-12-31"))[0][0] == "2027-01-01"
# Férié : fermé puis reporté au lendemain.
days, _ = run(("regular", "Fr"), ("public_holiday", "PH off"), ("closing_exception", "2027 Jan 08 off"),
              ("exception", "2026 Dec 26 05:00-13:00"))
assert days[:2] == ["2026-12-26", "2027-01-15"], days[:3]
assert run(("regular", "We"), ("regular", "2027 Jan 13,Jan 27 off"))[0][3:5] == ["2027-01-20", "2027-02-03"]
assert date(2027, 3, 29) in schedule.holidays(2027) and date(2026, 5, 14) in schedule.holidays(2026)
assert run(("regular", "nimporte quoi"), ("regular", "Fr sunrise"), ("regular", "32 foo"))[1] and not run(("regular", "bla"))[0]
assert run(("regular", ""), ("regular", None)) == ([], [])
print("OK")
