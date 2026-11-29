# PR #29 — generowanie szablonów PDF i dopracowanie wylogowania

## Zakres uzgodniony po testach manualnych PR #28 (29.11.2026)

### 1. Szablony PDF

- Dokumenty przygotowywane dla istniejących wniosków: **urlop wypoczynkowy**, **zwolnienie lekarskie**, **praca zdalna**.
- Dane: imię i nazwisko pracownika, daty, rodzaj wniosku, numer i status. Tylko fikcyjne dane demonstracyjne.
- Rozróżnienie między PDF wygenerowanym z danych wniosku a dołączonym przez pracownika załącznikiem zwolnienia.
- Zabezpieczenia: istniejący RBAC, generowanie po stronie serwera, poprawny MIME `application/pdf`, nagłówki `no-store`, poprawne polskie znaki, brak zasobów zewnętrznych. Bez ujawniania prywatnych notatek i dokumentów użytkownikom spoza zakresu dostępu.

### 2. UX logowania / wylogowania Keycloak

Z nagrania użytkownika: obecnie po kliknięciu **Wyloguj** pojawia się dodatkowe potwierdzenie „Logging out” po stronie Keycloak. Po nim przeglądarka przechodzi od razu do formularza logowania Keycloak.

Oczekiwany proces:
1. Kliknięcie **Wyloguj** kończy lokalny stan HR i sesję SSO Keycloak.
2. Bez dodatkowego ekranu potwierdzenia, o ile Keycloak potrafi jednoznacznie ustalić sesję do zakończenia.
3. Po zakończonym wylogowaniu powrót na `/portal`, gdzie jest **Zaloguj się**; bez automatycznego uruchamiania interaktywnego logowania.
4. Odświeżenie F5 / Ctrl+Shift+R oraz przycisk Wstecz nie przywracają chronionej zawartości.
5. Awaria lub anulowanie wylogowania nie mogą wyświetlać fałszywego komunikatu „Wylogowano pomyślnie”. Automatyczne przywrócenie aktywnej sesji po F5 (bez wylogowania) musi nadal działać.

**Uwaga techniczna:** dla Keycloak 26 zalecane przez dostawcę pominięcie potwierdzenia wymaga `id_token_hint` wraz z `post_logout_redirect_uri`. Nie przesyłamy hasła, access tokenu ani refresh tokenu w URL. Decyzję o sposobie przekazania ID tokenu i jego ekspozycji w adresie należy podjąć jawnie; obecne testy bezpieczeństwa zabraniają **jakichkolwiek tokenów w URL**. Nie wolno osłabiać tego sprawdzania bez jawnej analizy ryzyka.

### 3. Kryteria akceptacji

- Trzy różne, czytelne PDF-y, pobierane wyłącznie przez użytkowników uprawnionych do wniosku.
- Poprawne polskie znaki i wyświetlanie w przeglądarce/pobieranie.
- Logowanie, automatyczne przywracanie sesji, wylogowanie i przekierowania zgodne z opisem.
- Testy Python/JS, test przeglądarkowy Keycloak, kontrole bezpieczeństwa i Docker CI zielone.
- Sprawdzenie ręczne na istniejącym stosie bez resetowania PostgreSQL, Keycloak lub wolumenów.

## Implementacja PR #29

- `GET /leaves/{id}/document`: trzy szablony generowane przez ReportLab (PDF, w pamięci, z polskimi znakami i `Cache-Control: private, no-store`). Dostęp kontroluje `ensure_leave_access`. Nie obejmuje załączników ani prywatnych notatek.
- Przycisk **Pobierz wniosek PDF** na liście wniosków otwiera dokument przez autoryzowany `fetch` z tokenem Bearer.
- `font-liberation` jest instalowany w obrazie runtime, używany do polskich znaków. Nie są kopiowane prywatne czcionki.
- Wylogowanie RP-Initiated Logout wysyła `id_token_hint` w **treści formularza POST** do tego samego originu Keycloak, a nie w adresie URL. Przed wysłaniem czyści dane, PDF-y i tokeny w JS. Bez ID tokenu pozostaje zgodny z Keycloak wariant GET z potwierdzeniem.
- Testy: `tests/test_generated_pdf.py`, `tests/test_portal.cjs`, `tests/test_keycloak_browser.cjs`.

## Procedura lokalnej weryfikacji

1. Pobierz gałąź `feature/pr-29-pdf-logout-ux` i wykonaj `docker compose up -d --build` przy zachowaniu istniejącego `compose.override.yaml` i wolumenów.
2. Jako pracownik pobierz PDF wniosku urlopowego, chorobowego i pracy zdalnej; sprawdź nazwisko, daty, status, polskie znaki i rozróżnienie między dokumentem a załącznikiem.
3. Jako inny pracownik sprawdź brak dostępu do dokumentów zespołu (404); manager ma dostęp tylko do swojego zespołu.
4. Odśwież zalogowaną aplikację, upewnij się, że nie żąda hasła; kliknij Wyloguj, sprawdź automatyczny powrót na ekran `Zaloguj się` bez strony potwierdzenia Keycloak.
5. F5 i Wstecz nie mogą przywracać widoku HR. Sprawdź również, że logowanie po wylogowaniu wymaga uwierzytelnienia.

**Stan:** kod został zaimplementowany na gałęzi PR #29; testy CI i testy manualne są warunkiem scalenia.
