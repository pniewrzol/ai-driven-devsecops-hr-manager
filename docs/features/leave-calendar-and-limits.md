# Kalendarz i limity urlopowe

Ten moduł powstał na potrzeby projektu uczelnianego. Pozwala przeglądać nieobecności, filtrować wnioski i sprawdzać uproszczone saldo urlopu. Nie zastępuje programu kadrowo-płacowego.

## Jak liczymy urlop

- Przyjmujemy pracę od poniedziałku do piątku po 8 godzin.
- Nie liczymy sobót, niedziel, ustawowych świąt w Polsce ani dodatkowych dni wolnych zapisanych przez administratora.
- W kalendarzu są również święta ruchome i Wigilia, która jest dniem wolnym od 2025 roku.
- Gdy nie ustawiono innego limitu, pokazujemy **26 dni rocznie**. Jest to wartość przykładowa, a nie automatyczne ustalanie uprawnień według stażu.
- Wniosek zatwierdzony pomniejsza dostępny limit, a oczekujący rezerwuje dni. Odrzucony nie pomniejsza salda.
- Wniosek obejmujący dwa lata rozliczamy osobno w każdym roku.

Nie obsługujemy indywidualnych grafików, pracy zmianowej, urlopu w godzinach ani pełnego rozliczenia zaległości. Dodanie dnia wolnego po złożeniu wniosku może zmienić wyświetlane saldo.

## Co widzi użytkownik

**Pracownik** ma dostęp do własnych wniosków, kalendarza i salda. **Manager** widzi uprawniony zespół. **Administrator** może dodatkowo ustawiać roczne limity pracowników i organizacyjne dni wolne.

W tabelach są filtry, sortowanie i paginacja po 20, 50 lub 100 pozycji. Nie daje to dostępu do danych spoza własnej roli. Kalendarz może pokazać tylko część dużego miesiąca; pełne wyniki przeglądamy w tabeli wniosków.

## Najważniejsze endpointy

| API | Działanie |
| --- | --- |
| `GET /leaves/search` | Filtrowanie i paginacja wniosków |
| `GET /calendar/month` | Widok wybranego miesiąca |
| `GET /calendar/days-off` | Ustawowe i dodatkowe dni wolne |
| `POST /calendar/days-off` | Dodanie dnia wolnego przez ADMIN |
| `DELETE /calendar/days-off/{id}` | Usunięcie dodatkowego dnia |
| `GET /calendar/balance` | Saldo urlopu danego pracownika |
| `PUT /calendar/entitlements/{employee_id}/{year}` | Ustawienie limitu przez ADMIN |

Serwer sprawdza poprawność danych i uprawnienia, niezależnie od interfejsu.

## Baza i testy

Tabele `extra_days_off` i `leave_entitlements` dodaje migracja Alembic `20261127_04_calendar_entitlements.py`. Na istniejącej bazie nie powtarzamy migracji bez sprawdzenia rewizji i kopii zapasowej.

Testy dotyczą m.in. polskich świąt, limitów, odrzucania błędnych żądań, uprawnień i stronicowania. Polecenia do testowania aplikacji są w [README](../../README.md).

**Ograniczenie:** obliczenia są wystarczające do demonstracji, ale nie do prawdziwego naliczania urlopów pracowników.

## Logowanie i wygląd kalendarza

Po otwarciu lub odświeżeniu portalu przeglądarka sprawdza istniejącą sesję w Keycloak za pomocą OIDC `check-sso`. Jeżeli sesja Keycloak jest nadal ważna, użytkownik wraca do pulpitu bez ponownego wpisywania hasła. Tokeny są przechowywane tylko w pamięci otwartej strony, a nie w pamięci lokalnej przeglądarki. Po wylogowaniu lub wygaśnięciu sesji trzeba zalogować się ponownie.

Kolor **całego kafelka dnia** rozróżnia zatwierdzony urlop, nieobecność chorobową, inny rodzaj wniosku i oczekujące zgłoszenie. Jeżeli w danym dniu są różne aktywne typy lub statusy, kafelek ma oznaczenie mieszane; szczegóły pozostają dostępne po kliknięciu. Odrzucone wnioski nie nadają dniu koloru aktywnej nieobecności. Dni ustawowo i dodatkowo wolne **mają pierwszeństwo koloru całego kafelka** także przy nakładających się zdarzeniach, ale nadal pokazują liczbę wniosków; wszystkie szczegóły pozostają dostępne po kliknięciu. Zwolnienia chorobowe mają odrębny fioletowy kolor, a święta czerwony. Długie nazwy świąt są skracane tylko na kafelku, pełna nazwa pojawia się w szczegółach. Liczba wniosków ma poprawną polską odmianę, np. „1 wniosek”, „2 wnioski”, „5 wniosków”.

Widoczność wniosków nadal wynika z uprawnień API (pracownik, własny zespół managera, administrator). Kalendarz oznacza pierwsze 100 wyników wyszukania i informuje o ograniczeniu, gdy dostępnych jest więcej. To nie jest ewidencja rzeczywistej obecności pracowników.
