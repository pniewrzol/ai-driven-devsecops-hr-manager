# Moduł nieobecności: kalendarz, filtrowanie, sortowanie i limity

**Stan:** propozycja PR na gałęzi rozwojowej z Keycloak (nie została scalona do `main`). Dokumentacja funkcjonalna po polsku.

## Zakres MVP

- Kalendarz miesięczny obejmuje pracowników widocznych według RBAC. Kolorowe znaczniki sygnalizują status, można wybrać dzień i zobaczyć jego wnioski.
- Lista wniosków ma wyszukiwanie pracownika, status, typ, zakres dat, sortowanie po dacie/statusie/numerze/pracowniku oraz **paginację po stronie serwera (20 rekordów, maks. 100)**. Lista posiada obszar z przewijaniem i przyklejonym nagłówkiem.
- Widok managera pokazuje wnioski uprawnionego zespołu. Zatwierdzanie odbywa się na podstawie tych samych uprawnień API co wcześniej. Administrator widzi wszystkie wnioski.
- Dni wolne: ustawowe święta RP (w tym ruchome) + dodatkowe daty ustawiane przez administratora. Administracyjny wpis wolnego nie zastępuje święta ustawowego.
- Limit na rok i pracownika: odrębna tabela `leave_entitlements`; administrator może zmienić limit, a system nie pozwala obniżyć go poniżej już zarezerwowanych i wykorzystanych dni. Wnioski oczekujące rezerwują dni; odrzucone nie.
- **Domyślny limit demonstracyjny to 26 dni w roku**, jeżeli administrator nie ustawił indywidualnego limitu. Nie jest to automatyczne ustalanie ustawowego wymiaru urlopu; pracownik może mieć prawo do 20 dni lub innego limitu.

## Metoda liczenia

Przyjęty model do prezentacji: **poniedziałek–piątek, 8 godzin dziennie**. Wyłączamy soboty, niedziele, ustawowe święta polskie (w tym Wigilię od 2025 r.) oraz dodatkowe dni wolne ustawione przez administratora. Na rok wniosku obliczamy dni osobno; przy przekroczeniu któregokolwiek limitu serwer odrzuca wniosek (HTTP 409). Nie można złożyć urlopu wypoczynkowego na 0 dni roboczych.

Uwaga prawna: polski kodeks pracy nakazuje udzielać urlopu w dniach wynikających z **indywidualnego grafiku pracy i w wymiarze godzinowym**. Ten model demonstracyjny nie jest pełnym narzędziem do naliczania urlopu dla pracowników zmianowych, na część etatu, z nieobecnościami wpływającymi na wymiar czy przeniesieniem zaległości. Dzień wolny za święto przypadające w sobotę **nie jest automatycznie przypisywany do konkretnej daty** — administrator może dodać termin wskazany przez pracodawcę.

Źródła:
- [Ministerstwo Rodziny — urlopy i zwolnienia](https://www.gov.pl/web/rodzina/urlopy-i-zwolnienia-od-pracy).
- [Ustawa o dniach wolnych od pracy — tekst ujednolicony](https://isap.sejm.gov.pl/isap.nsf/download.xsp/WDU20250000296/O/D20250296.pdf).

## Nowe API

| Metoda / adres | Zastosowanie | Dostęp |
|---|---|---|
| `GET /leaves/search` | `page`, `page_size`, `employee_id`, `approvals_only`, `status`, `leave_type`, `q`, `date_from`, `date_to`, `sort_by`, `sort_dir` | RBAC przed liczeniem/paginacją |
| `GET /leaves/balance?employee_id=...&year=...` | Roczne saldo urlopu | Pracownik, jego manager, admin |
| `GET /calendar/days-off?year=...` | Ustawowe i dodane dni wolne | Zalogowany |
| `POST /calendar/days-off` | Dodanie daty wolnej | Admin |
| `DELETE /calendar/days-off/{id}` | Usunięcie tylko dodatkowego wpisu | Admin |
| `GET /calendar/entitlement?employee_id=...&year=...` | Saldo i limit | RBAC |
| `PUT /calendar/entitlement` | Roczny limit urlopu | Admin |

### Migracja

`migrations/versions/20261127_04_calendar_entitlements.py` jest **addytywna** i tworzy dwie tabele. Nie kasuje kont, nie zmienia wniosków ani PDF. Uruchom ją wyłącznie w **testowej instancji nowej architektury Keycloak/PostgreSQL**, po backupie i weryfikacji wcześniejszych migracji. Przykład w izolowanym środowisku testowym:

```bash
docker compose run --rm --no-deps \
  -v "$PWD/deploy/secrets/hr-db-owner-password:/run/secrets/migration_password:ro" \
  -e HR_DATABASE_USER=hr_owner \
  -e HR_DATABASE_PASSWORD_FILE=/run/secrets/migration_password \
  app alembic upgrade head
```

**Nie wykonuj** tego w dotychczasowym lokalnym Compose z SQLite i osobnym PostgreSQL Auth. Nie używaj `docker compose down -v`; najpierw zakończ integrację PR #14.

### Testy i ograniczenia

`python -m pytest -q tests/test_calendar_business.py` sprawdza święta, uprawnienia, saldo, rezerwacje i paginację. `tests/test_portal.cjs` zachowuje testy bezpieczeństwa Keycloak. CI PR musi przejść przed integracją z `main`.

Ograniczenia do dalszej iteracji: kalendarz wyświetla maksymalnie 100 wniosków na dany miesiąc i sygnalizuje ucięcie, nie obsługuje jeszcze pełnego grafiku godzinowego, automatycznego naliczania zaległego urlopu ani eksportu CSV. Limit 26 jest ustawieniem demonstracyjnym. Obliczenia salda po zmianach dat wolnych mogą wpływać na istniejące wnioski — w systemie produkcyjnym należy dodać dziennik zmian oraz kontrolę współbieżności zatwierdzeń.
