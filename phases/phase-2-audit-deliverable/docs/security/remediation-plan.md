# Plan remediacji — do realizacji po audycie bazowym

## Etap 0 — zabezpieczenie stanu

- W istniejącym repozytorium: `git status`; upewnić się, że `phase-1-web-v2` lub właściwy tag wskazuje sprawdzoną wersję portalu.
- Utworzyć gałąź `feature/phase-2-sec` z obecnej, poprawnej wersji; **nie nadpisywać wcześniejszego tagu**.
- Backup lokalnej bazy i załączników, najlepiej online SQLite Backup API przy działającej aplikacji lub po jej zatrzymaniu. Nie przesyłać backupu na GitHub.
- Zachować wyniki `pytest`, Semgrep, Bandit i pip-audit sprzed poprawek.

## Etap 1 — konta i sesje

- Migracja SQLite dla modeli User, Session, ManagerAssignment, AuditEvent; rozdzielić dane pracownika od loginu.
- Hasła: Argon2id, weryfikacja, brak haseł w logach; tworzenie pierwszego admina przez lokalną komendę bootstrap (bez stałego hasła).
- Cookie `HttpOnly`, `SameSite=Lax`, `Secure` na HTTPS, sesje serwerowe z losowym tokenem, token w bazie wyłącznie w postaci hashu, data ważności, wylogowanie.
- Token CSRF i kontrola Origin dla operacji zmieniających stan; testy pozytywne i negatywne.

## Etap 2 — uprawnienia biznesowe

- `GET /employees`: admin/manager tylko w odpowiednim zakresie, pracownik dane własne.
- `GET /leaves`: pracownik własne; manager przypisanych; admin wszystkie.
- `POST /leaves`: employee_id wynika z sesji dla pracownika; manager/admin według polityki.
- `PATCH /leaves/{id}/status`: wyłącznie manager przypisany do właściciela wniosku albo admin.
- Pobieranie i wysyłanie załączników do cudzych wniosków: kontrola obiektowa.

## Etap 3 — pliki, prywatność i limity

- Usunięcie `GET /attachments/raw`.
- Czytać PDF strumieniowo z limitem bajtów, bez zapisu niepełnego pliku; walidacja treści parserem, typów, rozszerzenia i dopuszczalnej struktury.
- Bezpieczna losowa nazwa serwerowa, brak polegania na `original_filename`, nieprzewidywalne identyfikatory.
- Zmniejszenie zakresu danych w odpowiedziach i logach.

## Etap 4 — testy i dowody

- Rozszerzyć `tests/test_security.py` o 401/403/404, CSRF, session expiry, role, IDOR, PDF, rozmiar i działanie portalu.
- Zaktualizować oryginalne testy `test_known_flaw_*`: na wersji zabezpieczonej muszą oczekiwać odmowy, nie potwierdzać podatności.
- Ponowić SAST, audyt zależności i testy funkcjonalne; porównać wyniki i udokumentować niewyeliminowane ryzyka.
- Dopiero potem merge do main, tag `phase-2-secured` i przekazanie do Fazy 3 OPS.
