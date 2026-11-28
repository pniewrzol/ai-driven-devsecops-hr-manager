# SEC-R1 — Uwierzytelnianie i CSRF (etap pośredni)

> **Dokument archiwalny.** Opisuje wcześniejsze sesje i CSRF. Obecnie do logowania służy Keycloak, a aplikacja HR sprawdza tokeny i role. Nie stosować niżej opisanych ustawień sesji jako instrukcji obecnej aplikacji.

> Archiwalny opis SEC-R1; nie jest instrukcją dla obecnej wersji. Zobacz główny README.


## Zakres
- Nowe tabele `accounts` i `login_sessions`, bez usuwania istniejących rekordów.
- Hasła PBKDF2-HMAC-SHA256 (600 000 iteracji, indywidualna sól, porównanie stałoczasowe).
- Losowy token sesji w ciasteczku `HttpOnly; SameSite=Strict`, token przechowywany w bazie tylko jako SHA-256, wygaśnięcie po 8 godzinach.
- CSRF synchronizer token zwracany z `/auth/login` i `/auth/me`, wymagany w `X-CSRF-Token` dla operacji zmieniających dane, kontrola nagłówka Origin.
- Logowanie `/auth/login`, odczyt sesji `/auth/me`, unieważnianie `/auth/logout`.
- Dostęp do endpointów biznesowych wymaga zalogowania; anonimowy dostęp otrzymuje 401.
- Formularz logowania w portalu; JavaScript dołącza nagłówek CSRF do żądań zmieniających dane.

## Rozgraniczenie R1/R2

**Nie uznawać jeszcze aplikacji za bezpieczną!** W SEC-R1 role są przechowywane, ale NIE są egzekwowane. Zalogowany użytkownik nadal może widzieć cudze dane, zmieniać statusy i używać podatnego `/attachments/raw`. Te problemy będą usunięte w **SEC-R2/R3**. Dodatkowe elementy przed produkcją: rate limiting logowania, pełna polityka sesji, TLS, testy przeglądarkowe i migracje Alembic.

## Użycie
1. Kopia zapasowa `instance/hr_leave.db` oraz `uploads/` przed aktualizacją.
2. Instalacja zależności z `requirements-dev.txt` w `.venv` (nie w `.venv-security`).
3. `python create-account.py admin@example.test --role ADMIN`, bez hasła w argumentach polecenia.
4. Historyczny skrypt startowy usunięto; aktualny sposób uruchomienia opisuje główny README.
5. `python -m pytest -q tests/test_security_r1.py` — testy nowej funkcji.

## Uwaga o testach Fazy 1
Zachowano oryginalne scenariusze testowe (15 testów), ale fixture uwierzytelnia klienta i dołącza token CSRF. Trzy historyczne testy nadal dokumentują podatności dostępne dla zalogowanego użytkownika. Dodano cztery testy SEC-R1; łącznie 19 testów. W SEC-R2/R3 testy podatności należy zamienić na testy braku podatności.

## Cookies i HTTPS
`HR_COOKIE_SECURE=false` wyłącznie na localhost HTTP. Dla HTTPS wymagana konfiguracja `HR_COOKIE_SECURE=true` (SEC-R3/OPS). Nie należy wystawiać tej wersji w sieci.
