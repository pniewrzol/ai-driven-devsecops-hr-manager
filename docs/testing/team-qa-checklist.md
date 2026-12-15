# Checklista testów zespołowych — HR Leave Manager

**Wersja testowana:** commit `main` (wpisać SHA: `________`)  
**Data / tester:** `________`  
**Środowisko:** `________` (Compose, domena, przeglądarka, rozdzielczość)  
**Konta:** wyłącznie fikcyjne, oddzielne EMPLOYEE, MANAGER, HR i ADMIN<br>
**Status dokumentu:** scenariusze do wykonania; poniższe pola nie stanowią potwierdzenia wykonania testów.

## Zasady pracy i raportowania

- Przed testami utrwal **pełny SHA**, uruchomiony obraz, nazwę projektu Compose i wersje przeglądarek. Nie mieszaj wyników z różnych commitów.
- Przed testami niszczącymi: kopia bazy HR, bazy Keycloak i `uploads`; odtwarzanie tylko w osobnym środowisku testowym.
- Nie umieszczaj w raportach tokenów, haseł, plików `.env`, prawdziwych danych osobowych ani rzeczywistych dokumentów medycznych.
- Każdy punkt oznacz `PASS / FAIL / BLOCKED / N/A`. `N/A` wymaga wyjaśnienia. Do `FAIL` dołącz numer issue, kroki, oczekiwany/rzeczywisty rezultat i dowód.
- Sprawdzenia automatyczne i manualne są **odrębnymi** dowodami. Zielone CI nie zastępuje testu z rzeczywistą przeglądarką.

## A. Weryfikacja automatyczna — DevOps / Security

| ID | Test | Oczekiwany rezultat | Status | Dowód / SHA |
| --- | --- | --- | --- | --- |
| A01 | `python -m pytest -q` na testowej bazie PostgreSQL | Brak FAIL; wszystkie SKIP opisane | ☐ | |
| A02 | Testy offline Node (polecenie poniżej tabeli) | Brak FAIL | ☐ | |
| A03 | Workflow `CI/CD - Build, Test & Publish` | Wszystkie wymagane joby zielone | ☐ | |
| A04 | Workflow `QA - Isolated Browser E2E` | Logowanie, odświeżanie SSO, PDF, logout, TLS działają | ☐ | |
| A05 | Semgrep + pip-audit | Brak niezaakceptowanych ustaleń | ☐ | |
| A06 | Trivy — obraz aplikacji | Brak niezaakceptowanych podatności wg polityki pipeline | ☐ | |
| A07 | Budowa Docker i izolowany smoke-test | Uruchamianie, health i API bez błędów | ☐ | |
| A08 | Testy walidacji załączników (rozmiar, format, treść) | Złe pliki odrzucane, poprawne odczytywane | ☐ | |
| A09 | Testy kontroli uprawnień API (RBAC/IDOR) | Wgląd tylko we własne lub uprawnione zasoby | ☐ | |
| A10 | Testy statyczne UI / docs | Brak błędów, linki działają | ☐ | |

Testy offline Node, bez osobnego E2E:

```bash
tests=()
for file in tests/test_*.cjs; do
  [[ "$file" == tests/test_keycloak_browser.cjs ]] || tests+=("$file")
done
node --test "${tests[@]}"
```

**Uwaga:** `tests/keycloak-browser-smoke.sh` uruchamia kontenery i wolumeny testowe; nie uruchamiać na projekcie z danymi użytkownika.

## B. UI/UX — desktop, tablet i telefon

| ID | Scenariusz | Oczekiwany rezultat | Status | Dowód / issue |
| --- | --- | --- | --- | --- |
| V01 | Rozdzielczości 1440, 1280, 768 i 375 px | Brak nachodzenia elementów i poziomego przewijania całej strony | ☐ | |
| V02 | Nawigacja pracownika, managera, HR i admina | Widać tylko odpowiednie sekcje; aktywna pozycja jest czytelna | ☐ | |
| V03 | Wysuwane menu mobilne | Otwarcie/zamknięcie, Escape, zasłona, zmiana ekranu | ☐ | |
| V04 | Motyw jasny/ciemny i odświeżenie | Czytelne teksty, kontrasty, brak „białych” kart w trybie ciemnym | ☐ | |
| V05 | Dashboard i tabele | Statystyki, wiersze, filtry, paginacja i ikony nie nachodzą na siebie | ☐ | |
| V06 | Akcje jako ikony | Tooltip, widoczny focus, etykieta dostępności i poprawne działanie | ☐ | |
| V07 | Formularze, walidacja i dialogi | Polskie komunikaty, widoczny błąd, działa klawiatura | ☐ | |
| V08 | Kalendarz | Rozróżnienie urlopu, chorobowego, pracy zdalnej, świąt i zdarzeń mieszanych | ☐ | |
| V09 | Formularze i załączniki PDF | Polskie znaki, jednolity wygląd, brak uciętych pól | ☐ | |
| V10 | Zoom 200%, nawigacja Tab, czytnik ekranu | Fokus i opisy zrozumiałe; treść pozostaje dostępna | ☐ | |
| V11 | Przeglądarki Chromium, Firefox i WebKit | Spójna obsługa kluczowych ścieżek | ☐ | |

## C. Funkcjonalne — EMPLOYEE

| ID | Scenariusz | Oczekiwany rezultat | Status | Dowód / issue |
| --- | --- | --- | --- | --- |
| F01 | Login Keycloak / F5 | Sesja pozostaje aktywna po odświeżeniu | ☐ | |
| F02 | Wylogowanie i Wstecz | Powrót do ekranu portalu, bez dostępu do danych i bez automatycznego SSO | ☐ | |
| F03 | Wniosek VACATION | Utworzenie, właściwy status, aktualizacja salda | ☐ | |
| F04 | Wniosek SICK z poprawnym PDF | Załącznik zapisany, otwiera się poprawnie | ☐ | |
| F05 | Wniosek REMOTE_WORK | Widoczność w ewidencji i kalendarzu | ☐ | |
| F06 | Konflikt terminów / błędne daty | Poprawny komunikat; brak podwójnego wniosku | ☐ | |
| F07 | PDF systemowy: trzy typy | Dane pracownika, daty, status, polskie znaki i opis demo | ☐ | |
| F08 | Dodawanie/usuwanie załącznika oczekującego SICK | Poprawny rezultat i brak usunięcia cudzego pliku | ☐ | |
| F09 | Filtrowanie, sortowanie, paginacja | Spójne dane i liczby wyników | ☐ | |

## D. Funkcjonalne — MANAGER, ADMIN i HR

| ID | Rola / scenariusz | Oczekiwany rezultat | Status | Dowód / issue |
| --- | --- | --- | --- | --- |
| M01 | MANAGER: kolejka oczekujących | Wyłącznie podwładni z własnego zespołu | ☐ | |
| M02 | MANAGER: zatwierdzenie/odrzucenie | Status zmienia się jeden raz; powtórzenie nie przechodzi | ☐ | |
| M03 | MANAGER: obcy pracownik/zespół | Odmowa i brak wycieku danych | ☐ | |
| M04 | MANAGER: dostępność zespołu | Poprawne planowane WFH, nieobecności i dni wolne | ☐ | |
| M05 | ADMIN: dodanie pracownika | Poprawny rekord HR bez automatycznego hasła | ☐ | |
| M06 | ADMIN: powiązanie UUID Keycloak i roli HR | Dostęp według przypisanej roli | ☐ | |
| M07 | ADMIN: przypisanie managera | Zmiana zakresu dostępu zgodnie z zespołem | ☐ | |
| M08 | ADMIN: limit i dzień wolny | Zmiana kalendarza i limitów po zapisaniu | ☐ | |
| M09 | Manager zmienia osobę w kalendarzu | Własny pulpit i własny wniosek pozostają dostępne. Wybór pracownika na pulpicie ma tylko admin | ☐ | |
| H01 | Raport HR przed decyzją i po zatwierdzeniu 2 dni roboczych | Oczekujące 2 → 0, wykorzystane 0 → 2. Przy limicie 26 pozostają 24 dni | ☐ | |
| H02 | Miesiąc, manager i pracownik w raporcie oraz CSV | Tylko właściwe dni i osoby, 12 kolumn zgodnych z API, brak uwag pracownika | ☐ | |
| H03 | Zmiana nazwiska i limitu poniżej wykorzystania | Odmowa 409, brak częściowej zmiany i wpisu sukcesu. Poprawny zapis zmienia oba pola | ☐ | |
| H04 | Granice roli HR | Brak zarządzania kontami i decyzji managera. Pozostałe role nie mają dostępu do raportu ani CSV | ☐ | |

## E. Bezpieczeństwo — Security

| ID | Test | Oczekiwany rezultat | Status | Dowód / issue |
| --- | --- | --- | --- | --- |
| S01 | API bez Authorization | 401, bez danych | ☐ | |
| S02 | IDOR na wniosek/PDF/załącznik | 403/404 według kontraktu; brak zawartości cudzego zasobu | ☐ | |
| S03 | Próba zatwierdzenia jako EMPLOYEE | 403 | ☐ | |
| S04 | Próba dostępu managera do obcego zespołu | Odmowa | ☐ | |
| S05 | Niepoprawny, aktywny i >5 MiB PDF | Odrzucenie bez zapisu | ☐ | |
| S06 | Obce pochodzenie URL API / przekierowania | Brak wysyłania Bearer/tokenów poza origin | ☐ | |
| S07 | Wylogowanie OIDC | Koniec sesji SSO, brak tokenów w URL | ☐ | |
| S08 | Wygaszenie/odświeżanie tokenu | Odnowienie lub bezpieczne ponowne logowanie | ☐ | |
| S09 | Nagłówki PDF, cookies, TLS | Bezpieczne cache, HTTPS, brak wycieku sekretów | ☐ | |
| S10 | Enumeracja i injection na polach tekstowych | Brak wstrzykiwania HTML/SQL i ujawnienia poufnych błędów | ☐ | |
| S11 | Docker Compose, wolumeny, sieci, UID | DB niepubliczne, sekretów nie ma w repo, kontener non-root | ☐ | |
| S12 | Kopia i odtwarzanie na odizolowanym środowisku | Zgodność PostgreSQL HR/Keycloak oraz uploads | ☐ | |

Testy podatności wykonujemy **wyłącznie w uprawnionym środowisku testowym**, nie na cudzych usługach. Dla każdej odmowy odnotuj status HTTP i sprawdź, że treść odpowiedzi nie ujawnia danych.

## F. Warunki publikacji demonstracji przez GHCR i Cloudflare

- [ ] Zespół potwierdził testy automatyczne na jednym wskazanym SHA i wszystkie uruchomienia CI są zielone.
- [ ] Testy wizualne, funkcjonalne oraz bezpieczeństwa zostały wykonane dla wszystkich czterech ról.
- [ ] Krytyczne i wysokie błędy są poprawione oraz ponownie przetestowane; pozostałe odstępstwa mają uzasadnienie i właściciela.
- [ ] Uzgodniono wersję wydania, changelog, minimalne wymagania infrastrukturalne i instrukcję przywrócenia backupu.
- [ ] Przed publikacją uzgodniono oddzielny profil demonstracyjny, konfigurację domeny, zabezpieczenie dostępu i zasady aktualizacji.
- [ ] Nie używamy realnych danych HR ani medycznych; nie wystawiamy konsoli Keycloak bez przemyślanych ograniczeń dostępu.

**Decyzja o publikacji:** `TAK / NIE` — `________`  
**Zatwierdzający:** `________` | **Data:** `________`

## Szablon zgłoszenia błędu do GitHub Issues

```text
[TEST][ID] Krótki tytuł
Commit (SHA) / wersja obrazu:
Środowisko, rola, przeglądarka:
Warunki początkowe:
Kroki odtworzenia:
Oczekiwany rezultat:
Rzeczywisty rezultat:
Status HTTP / log (bez tokenów i haseł):
Dowód (zrzut / bezpieczny fragment logu):
Waga: Krytyczna / Wysoka / Średnia / Niska
Tester:
```
