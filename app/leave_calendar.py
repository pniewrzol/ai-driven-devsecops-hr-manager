"""Polski kalendarz roboczy dla demonstracyjnego grafiku pon.–pt., 8 h/dzień.

Dni ustawowo wolne wynikają z ustawy o dniach wolnych od pracy; dodatkowe
dni zapisane przez administratora dotyczą wskazanej daty i całej organizacji.
Nie jest to silnik obsługujący zmianowość ani indywidualne grafiki.
"""
from datetime import date, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import ExtraDayOff

def easter_sunday(year: int) -> date:
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)

def polish_public_holidays(year: int) -> dict[date, str]:
    easter = easter_sunday(year)
    fixed = [
        (1, 1, "Nowy Rok"), (1, 6, "Trzech Króli"),
        (5, 1, "Święto Pracy"), (5, 3, "Święto Konstytucji 3 Maja"),
        (8, 15, "Wniebowzięcie NMP"), (11, 1, "Wszystkich Świętych"),
        (11, 11, "Święto Niepodległości"),
        (12, 25, "Boże Narodzenie"), (12, 26, "Drugi dzień Bożego Narodzenia"),
    ]
    if year >= 2025:
        fixed.append((12, 24, "Wigilia Bożego Narodzenia"))
    holidays = {date(year, month, day): label for month, day, label in fixed}
    holidays.update({
        easter: "Wielkanoc",
        easter + timedelta(days=1): "Poniedziałek Wielkanocny",
        easter + timedelta(days=49): "Zielone Świątki",
        easter + timedelta(days=60): "Boże Ciało",
    })
    return holidays

def days_off(db: Session, start: date, end: date) -> dict[date, str]:
    holidays: dict[date, str] = {}
    for year in range(start.year, end.year + 1):
        holidays.update(polish_public_holidays(year))
    for day in db.scalars(select(ExtraDayOff).where(
        ExtraDayOff.day >= start, ExtraDayOff.day <= end
    )):
        holidays[day.day] = day.description
    return holidays

def working_days_by_year(
    db: Session,
    start: date,
    end: date,
    *,
    holidays: dict[date, str] | None = None,
) -> dict[int, int]:
    if start > end:
        raise ValueError("Data końcowa jest wcześniejsza od początkowej.")
    if holidays is None:
        holidays = days_off(db, start, end)
    counts: dict[int, int] = {}
    day = start
    while day <= end:
        if day.weekday() < 5 and day not in holidays:
            counts[day.year] = counts.get(day.year, 0) + 1
        day += timedelta(days=1)
    return counts

def working_days(db: Session, start: date, end: date) -> int:
    return sum(working_days_by_year(db, start, end).values())
