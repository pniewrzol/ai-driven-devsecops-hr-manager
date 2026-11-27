"""Dni robocze i święta w Polsce — model demonstracyjny Pn–Pt, 8 h.

Nie zastępuje indywidualnego grafiku, rozliczeń godzinowych ani obsługi
zatrudnienia w niepełnym wymiarze. Święto przypadające w sobotę nie daje
automatycznie konkretnej daty zastępczej: taką datę dodaje administrator.
"""
from datetime import date, timedelta
from functools import lru_cache


@lru_cache(maxsize=128)
def easter_sunday(year: int) -> date:
    """Algorytm Meeusa/Jonesa/Butchera dla kalendarza gregoriańskiego."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


@lru_cache(maxsize=128)
def polish_holidays(year: int) -> dict[date, str]:
    easter = easter_sunday(year)
    fixed = {
        (1, 1): "Nowy Rok", (1, 6): "Trzech Króli",
        (5, 1): "Święto Pracy", (5, 3): "Święto Konstytucji 3 Maja",
        (8, 15): "Wniebowzięcie NMP", (11, 1): "Wszystkich Świętych",
        (11, 11): "Święto Niepodległości", (12, 25): "Boże Narodzenie",
        (12, 26): "Drugi dzień Bożego Narodzenia",
    }
    # Wigilia stała się dniem ustawowo wolnym od pracy w 2025 r.
    if year >= 2025:
        fixed[(12, 24)] = "Wigilia Bożego Narodzenia"
    result = {date(year, month, day): name for (month, day), name in fixed.items()}
    for delta, name in [
        (0, "Wielkanoc"), (1, "Poniedziałek Wielkanocny"),
        (49, "Zielone Świątki"), (60, "Boże Ciało"),
    ]:
        result[easter + timedelta(days=delta)] = name
    return result


def working_days(start: date, end: date, extra_days: set[date] | frozenset[date] = frozenset()) -> int:
    if end < start:
        raise ValueError("Nieprawidłowy zakres dat")
    if (end - start).days > 366 * 4:
        raise ValueError("Zakres nie może przekraczać czterech lat")
    count = 0
    day = start
    while day <= end:
        if day.weekday() < 5 and day not in extra_days and day not in polish_holidays(day.year):
            count += 1
        day += timedelta(days=1)
    return count


def split_working_days(start: date, end: date, extra_days: set[date]) -> dict[int, int]:
    return {
        year: working_days(max(start, date(year, 1, 1)),
                           min(end, date(year, 12, 31)), extra_days)
        for year in range(start.year, end.year + 1)
    }
