# Praca zdalna i planowana dostępność zespołu (PR #28)

Ten moduł pomaga kierownikowi sprawdzić, kto **według zatwierdzonych wniosków** powinien pracować na miejscu, zdalnie lub mieć wolne. Nie mierzy obecności i nie zapisuje godzin rozpoczęcia pracy.

## Wniosek o pracę zdalną

Pracownik otwiera **Nowy wniosek → Praca zdalna**, wybiera daty i opcjonalnie wpisuje uwagi. Nowy wniosek otrzymuje status **Oczekujący**. Manager przypisany do pracownika albo administrator może go zatwierdzić lub odrzucić.

- Wniosek musi obejmować co najmniej jeden dzień roboczy (grafik pon.–pt., bez dni wolnych). Nie wymaga nowego pola bazy.
- Nie odejmuje dni z puli urlopowej. Limit urlopu dotyczy tylko typu `VACATION`.
- Daty nie mogą nachodzić na niezakończony lub zatwierdzony wniosek innego rodzaju, w tym urlop albo zwolnienie. Odrzucony wniosek nie blokuje daty.
- Zatwierdzona praca zdalna jest widoczna w kalendarzu na niebiesko; oczekująca na żółto. Dni mieszane mają paski. Święto zachowuje czerwone tło nawet przy wniosku.
- O zatwierdzeniu decydują istniejące uprawnienia konta HR. Manager nie może zatwierdzić wniosku osoby spoza zespołu.

## Dostępność zespołu

Zakładka **Dostępność zespołu** jest dostępna tylko dla managera i administratora. Można wybrać dzień lub odświeżyć widok.

- **Manager** widzi aktywne konta HR pracowników, którzy są przypisani bezpośrednio do niego. Widok nie obejmuje automatycznie jego samego.
- **Administrator** widzi wszystkie aktywne konta HR przypisane do rekordów pracowników.
- Wyświetlane stany: **Planowo w pracy**, **Praca zdalna**, **Urlop**, **Nieobecność chorobowa**, **Inna nieobecność**, **Dzień wolny**.
- Tylko **zatwierdzone** wnioski zmieniają planowaną dostępność. Oczekujący i odrzucony wniosek nie oznacza jeszcze nieobecności.
- Dni ustawowo i organizacyjnie wolne oraz weekendy mają pierwszeństwo i są prezentowane jako **Dzień wolny**.
- Nie pokazujemy powodów wniosków, treści zwolnienia, dokumentów PDF ani prywatnych notatek.

**Uwaga:** „Planowo w pracy” nie oznacza fizycznego potwierdzenia obecności. To jedynie brak zatwierdzonej nieobecności lub pracy zdalnej w ewidencji; system nie obsługuje zmian ani indywidualnych grafików.

## API i bezpieczeństwo

`GET /team/availability?day=YYYY-MM-DD` wymaga ważnego tokenu Keycloak i aktywnego konta HR z rolą MANAGER albo ADMIN. Po pominięciu daty serwer wybiera bieżący dzień według strefy `Europe/Warsaw`.

Odpowiedź zawiera datę, liczbę aktywnych pracowników, zbiorcze liczby oraz listę pracowników z nazwą i planowanym statusem. Nie ma w niej uzasadnień, plików PDF ani danych kont Keycloak. Dla pracownika endpoint zwraca HTTP 403, a dla anonimowego użytkownika HTTP 401. Odpowiedź ma `Cache-Control: private, no-store`.

## Wdrożenie i weryfikacja

Typ wniosku zapisujemy w istniejącym `leave_requests.leave_type` (`VARCHAR(30)`). **Nie jest wymagana migracja Alembic** ani reset bazy.

Do sprawdzenia przed scaleniem: złożenie i zatwierdzenie wniosku zdalnego, jego kolor w kalendarzu, brak odjęcia urlopu, blokada nakładającego się urlopu, ograniczenie managera do własnego zespołu, brak danych medycznych w odpowiedzi oraz zachowanie trybu ciemnego.

Automatyczne przypadki testowe: `tests/test_remote_work_team.py`, `tests/test_team_ui.cjs` i `tests/test_calendar_ui.cjs`.
