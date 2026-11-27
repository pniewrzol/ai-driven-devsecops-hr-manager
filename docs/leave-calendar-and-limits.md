# Kalendarz urlopowy, limity i filtrowanie

## Cel

Moduł rozszerza portal HR o kalendarz, dodatkowe dni wolne, roczne limity
urlopu oraz wyszukiwanie wniosków z sortowaniem i paginacją. Wprowadzono go na
gałęzi z Keycloak i PostgreSQL. **Nie uruchamiać skryptów resetu danych.**

## Zasady demonstracyjne

- Domyślny grafik: poniedziałek–piątek, 8 godzin dziennie.
- Święta polskie są obliczane dla wskazanego roku (w tym ruchome: Wielkanoc,
  Poniedziałek Wielkanocny, Zielone Świątki, Boże Ciało). Od 2025 roku Wigilia
  jest uwzględniana jako ustawowy dzień wolny.
- Soboty i niedziele są wolne z grafiku. Nie ma jeszcze indywidualnych grafików,
  zmianowości, niepełnych etatów ani rozliczania urlopu w godzinach.
- Administrator może dodać i usunąć **dodatkowy organizacyjny dzień wolny**.
  Nie można dodać drugi raz święta ustawowego ani dnia weekendowego.
- Limit urlopu jest przypisany do pracownika i roku. Jeżeli administrator nie
  ustalił limitu, demonstracyjny domyślny limit to **26 dni**, niezależnie od
  stażu. To uproszczenie laboratoryjne, a nie automatyczne ustalanie prawa
  do urlopu. Nie należy używać do prawdziwych rozliczeń kadrowych.
- Saldo = limit − zatwierdzone dni − dni z wniosków oczekujących. Wnioski
  odrzucone nie zmniejszają salda. Przy tworzeniu i zatwierdzaniu odbywa się
  sprawdzenie dostępności. PostgreSQL blokuje wiersz pracownika w transakcji
  podczas tworzenia rezerwacji.
- Wnioski obejmujące dwa lata zmniejszają limit odpowiednich lat osobno.
- Dni wolne dodane po zatwierdzeniu wniosku wpływają na prezentowane saldo.
  Produkcyjnie wymagana byłaby wersjonowana ewidencja harmonogramów i zdarzeń.

## Widoki portalu

- **Kalendarz:** miesiące, informacje o świętach i wnioskach, wybór pojedynczego
  pracownika lub dostępnego zespołu oraz stan limitu wybranej osoby.
- **Wnioski urlopowe:** filtry statusu, rodzaju, dat i pracownika, sortowanie
  po dacie, numerze, statusie i nazwisku oraz strony po 20/50/100 wpisów.
- **Do zatwierdzenia:** oddzielne filtry, sortowanie i paginacja dla managerów
  i administratorów. Manager nie uzyskuje dostępu poza swoim zespołem.
- **Administrator:** dodawanie/usuwanie dni organizacyjnych i zmiana rocznego
  limitu pracownika. Operacje wymagają roli ADMIN na backendzie.

Przeglądanie kalendarza dla całego zespołu może pokazać jedynie pierwszych
100 wniosków w miesiącu; interfejs informuje o ograniczeniu, a pełne wyniki
są dostępne w stronicowanej wyszukiwarce.

## Nowe API

| Metoda i ścieżka | Zastosowanie |
|---|---|
| `GET /leaves/search` | `page`, `page_size`, `status`, `leave_type`, `employee_id`, `name`, `date_from`, `date_to`, `sort_by`, `direction` |
| `GET /calendar/month?year=&month=` | Dni wolne w miesiącu i saldo wybranego pracownika |
| `GET /calendar/days-off?year=` | Święta ustawowe i dodatkowe dni wolne |
| `POST /calendar/days-off` | Dodanie dodatkowego dnia (ADMIN) |
| `DELETE /calendar/days-off/{id}` | Usunięcie dodatkowego dnia (ADMIN) |
| `GET /calendar/balance?employee_id=&year=` | Saldo pracownika (RBAC) |
| `PUT /calendar/entitlements/{employee_id}/{year}` | Nadanie/zmiana limitu (ADMIN) |

Istniejące API `GET /leaves` pozostaje bez zmian dla zgodności z klientami
i testami; nowy portal korzysta z endpointu `/leaves/search`.
Backend waliduje filtry/sortowanie i ogranicza strony do 100 pozycji.
Kalendarz i saldo korzystają z tych samych uprawnień, co pozostałe API.

## Aktualizacja bazy danych

Dodano **niedestrukcyjną** migrację Alembic
`20261127_04_calendar_entitlements.py`, tworzącą tabele:

- `extra_days_off` — data, opis.
- `leave_entitlements` — pracownik, rok i przyznane dni; unikalny
  pracownik + rok.

Po wykonaniu backupu **aktualnej bazy PostgreSQL HR oraz PDF-ów**, we wdrożeniu
z Keycloak uruchom zwykłe `alembic upgrade head` zgodnie z instrukcją
wdrożenia. Nie należy uruchamiać tej migracji na starszym środowisku
SQLite + własne sesje; migracja opiera się na architekturze PR #14.

Rollback automatyczny nowych tabel jest zablokowany, aby nie utracić
ustawionych limitów i organizacyjnych dni wolnych. Odtworzenie wymaga
sprawdzonego backupu.

## Testy akceptacyjne

1. Sprawdź polskie święta oraz ruchome święta w roku 2026.
2. Ustaw limit 2 dni, złóż wniosek na dwa dni robocze, sprawdź zablokowanie
   trzeciego dnia i zatwierdź przez managera.
3. Dodaj organizacyjny dzień wolny; liczba wymaganych dni powinna się
   zmniejszyć, a po usunięciu wzrosnąć.
4. Sprawdź, że pracownik nie może dodawać dni wolnych ani zmieniać limitu
   oraz nie może filtrować wniosków obcego pracownika.
5. Sprawdź przeglądanie stron, sortowanie, filtr imienia i nazwiska oraz
   zakres dat na koncie managera i administratora.
6. Sprawdź przewijanie szerokiej tabeli na telefonie i obsługę klawiaturą.

**Uwaga dotycząca prawa pracy:** moduł przyjmuje uproszczone założenia
do projektu uczelnianego. W prawdziwym systemie trzeba uwzględnić rozkład
czasu pracy konkretnej osoby, urlop proporcjonalny i limit godzinowy.
