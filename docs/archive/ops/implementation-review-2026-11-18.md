# Przegląd implementacji i testy akceptacyjne — Faza 3 OPS

> **Dokument archiwalny (18.11.2026).** Zapisuje wyniki testów i poprawek ówczesnej wersji z SQLite HR i osobnym PostgreSQL Auth. Nie należy wykonywać starych poleceń aktualizacji ani traktować ich jako instrukcji Keycloak. Aktualne informacje: [sprawozdanie](../../devsecops-report.md), [README](../../../README.md).


Data przeglądu: **18 listopada 2026**. Baza: `feature/phase-3-ops`. Poprawki: osobna gałąź `fix/phase3-ui-validation-docs-audit`. Przegląd objął: routing FastAPI, role i sesje, dwa silniki SQLAlchemy, upload/download/delete PDF, walidację schematów Pydantic, skrypty migracji/seedowania, interfejs HTML/CSS/JS, Dockerfile i Compose, workflow GitHub Actions oraz aktualne instrukcje OPS. Historyczne raporty Fazy 1/2 zachowano jako migawki, a nie przeredagowano jako wyniki Fazy 3.

## 1. Rozpoznane błędy i wykonane poprawki

| Obszar | Stan poprzedni | Zmiana | Kontrola |
|---|---|---|---|
| Puste daty | Reguła `input:invalid:not(:placeholder-shown)` kolorowała wymagane `input[type=date]` na czerwono **bez interakcji** | Usunięcie reguły globalnej i użycie `.field-invalid` dopiero w razie faktycznego błędu / invalid event | Testy UI statyczne i Node |
| Zakres dat | Komunikat walidacji miał nieczytelną kolorystykę w jasnym/ciemnym motywie | Wyróżniony czerwony komunikat z tłem, ramką i `role=alert`; `aria-describedby` i `aria-invalid` | Node: daty odwrotne, równe i korekta; pytest dla backendu 422 |
| Błąd natywny HTML5 | Handler `invalid` mógł wyczyścić wcześniej ustawiony `customError` | Ochrona własnego komunikatu przed nadpisaniem; czyszczenie oznaczenia przy zmianie danych | Node: required, customError |
| PDF-y w tabeli | Wiele przycisków, linki i akcje zlewały się | Grupowanie nazwy załącznika i akcji w czytelne elementy CSS z zawijaniem długich nazw | Statyczne testy HTML/CSS, weryfikacja ręczna |
| Polskie błędy | Niektóre błędy API nadal wyświetlały surowy język angielski | Dopisano tłumaczenia brakującego dostępu do usunięcia PDF, niedostępnego pliku i błędnej roli | Przegląd kodu |
| Etykiety i faza | Portal pokazywał `FAZA 2 SEC` mimo funkcjonalności OPS | Teksty portalu odpowiadają Faza 3 i wiele PDF | Testy statyczne |
| Instrukcja migracji | Stare `cp -a`/chown prowadziło do błędów uprawnień; bezpośrednie uruchomienie migratora powodowało `ModuleNotFoundError` | Poprawione polecenia: użytkownik UID 10001 i `python -m scripts.migrate_auth_db` | Zgodność z rzeczywistym lokalnym scenariuszem |
| Chmura i architektura | Runbook GCE zawierał **pojedynczy** kontener z samym SQLite, pomijając Auth PostgreSQL | Aktualny diagram, dwie usługi Compose, backup trzech magazynów i poprawiony scenariusz wdrożenia po digest | Przegląd dokumentacji; GCE nieuruchomione |
| CI | Sprawdzana tylko składnia JS; brak testów zachowania funkcji walidacji | `node --test tests/ui_validation.test.cjs` w workflow obok pytest i `node --check` | Wynik PR GitHub Actions |

**Nie zmieniono schematu SQLite/PostgreSQL ani kodu importera danych.** Przy aktualizacji samej aplikacji nie wykonuje się migracji ani resetu zestawu demonstracyjnego.

## 2. Zasady biznesowe i RBAC (aktualne)

| Akcja | EMPLOYEE | MANAGER | ADMIN |
|---|---|---|---|
| Wgląd we wnioski | Swoje | Swoje i podwładnych | Wszystkie |
| Tworzenie wniosków | Swoje | Swoje | Dowolnego pracownika |
| Zatwierdzanie i odrzucanie | Nie | Tylko przypisanych podwładnych | Tak |
| Odczyt PDF | Swoje | Podwładnych i własne | Wszystkie dostępne |
| Dodanie/usunięcie PDF dla `PENDING` | Własne `SICK` | Nie dla podwładnych | Tak |
| Usunięcie PDF po decyzji | Nie | Nie | Nie |
| Tworzenie kont i przypisywanie managerów | Nie | Nie | Tak |

Decyzje `APPROVED` i `REJECTED` pozostają finalne. Wyświetlanie PDF dla obcej osoby bez uprawnień kończy się `404` (minimalizowanie informacji), a bez logowania `401`. Menedżer HR **nie jest** specjalną rolą HR w systemie; ma takie same ograniczenia zespołowe jak manager IT i OPS. Rozszerzenie o osobną rolę HR wymagałoby nowej specyfikacji biznesowej.

## 3. Zgodność z feedbackiem prowadzącego

- **Username/password w osobnej bazie:** `accounts` i `login_sessions` są w PostgreSQL Auth; hasła są przechowywane jako hashe PBKDF2, nie jawne wartości.
- **Application database should be in Dockerfile:** interpretacja zgodna z utrwalaniem danych: SQLite HR znajduje się w wolumenie aplikacji, środowisko/biblioteki w obrazie, a nie dane zaszyte w Dockerfile. Należy tak opisać tę decyzję prowadzącemu.
- **Bezpieczeństwo uruchomienia:** FastAPI UID/GID 10001, wolumeny dla plików, prywatna sieć PostgreSQL, brak hostowego `5432`. Rozwiązanie jest demonstracją, a nie produkcyjnym systemem HR.

## 4. Testy wykonane wcześniej przez użytkownika (manualne, laptop)

- Logowanie ADMIN/MANAGER/EMPLOYEE: zaliczone.
- Portal ADMIN: kompletne wykazy, tworzenie pracowników/kont i przypisanie managera z listy (z portalu, **nie ze Swagger UI**): zaliczone.
- Separacja zespołów i uprawnienia do rozpatrywania: zaliczone.
- Zgłoszenia, kolizje `409`, nieprawidłowe daty `422`: API odrzuca, UX poprawiony w obecnym PR.
- Dwa PDF-y do jednego zwolnienia, usuwanie przez właściciela, odczyt i blokada u managera: zaliczone przed końcowym dopracowaniem etykiet.
- Brak autoryzacji do PDF: `401` bez sesji i `404` dla obcych; zaliczone.
- Restart, trwałość danych i izolacja SQLite/Auth: zweryfikowane przez użytkownika.
- W logach dwukrotny `403` przy logout; portal ma mechanizm jednorazowego odświeżenia tokenu CSRF w razie `403`. Nie traktujemy tego jako udowodnionego całkowitego wyeliminowania przyczyny.

## 5. Automatyzacja, stan do potwierdzenia na PR

- `python -m pytest -q`: RBAC, CSRF, PDF, auth split, migracja i generator testów.
- `node --check app/web/app.js`: składnia.
- `node --test tests/ui_validation.test.cjs`: wykonanie faktycznej logiki `polishFieldValidation` i `validateDates` na minimalnym symulatorze pól.
- Semgrep `p/security-audit` + `p/owasp-top-ten`, pip-audit; wynik negatywny blokuje obraz.
- Docker build, Trivy HIGH/CRITICAL i `scripts/ci-smoke.sh` (trwałość SQLite/Auth/PDF, UID, strefy bezpieczeństwa).
- Dokładne liczby testów, daty i wynik CI należy cytować z konkretnego GitHub Actions run przypisanego do PR. Nie wolno utożsamiać historycznych `TEST_RESULTS*.txt` ze stanem najnowszej gałęzi.

## 6. Znane ograniczenia / zadania po przeglądzie

1. **Chmura GCE**: wdrożenie, HTTPS, firewall, backup off-VM i przetestowany restore pozostają do wykonania. Runbook nie jest dowodem wykonania.
2. **PDF**: podpis PDF i filtr wybranych akcji to uproszczony screening; brak AV/CDR/sandbox. Kilka plików jest przesyłanych jako **kolejne niezależne żądania**, więc częściowe powodzenie jest możliwe. Należy weryfikować per-file errors.
3. **Równoległość i audit trail**: brak rozbudowanego rejestru zdarzeń i formalnego rozwiązania na konflikty równoczesnych decyzji lub usuwania tego samego pliku. Przy produkcji potrzebne byłyby transakcje/locking i niezmienne logi.
4. **Sesje**: serwerowy token CSRF chroni mutacje; równoległe karty i zmianę sesji należy ponownie sprawdzić manualnie. Brak rate-limit logowania.
5. **Dane**: SQLite nie ma FK do kont w PostgreSQL; przypisania są walidowane po stronie aplikacji. Wymagane są kompatybilne kopie obu baz i PDF.
6. **Weryfikacja wizualna**: Node testuje logikę funkcji, ale nie zastępuje pełnego testu przeglądarkowego. Sprawdź jasny/ciemny motyw, błędne i puste daty, wybór kilku PDF, ułożenie przycisków w tabeli.
7. **Nazwy statusów i tłumaczeń API**: istnieją nadal historyczne teksty odpowiedzi angielskich dla maszynowych klientów Swagger. Portal tłumaczy komunikaty; API nie obiecuje pełnej lokalizacji dla klientów zewnętrznych.

## 7. Akceptacja po aktualizacji kontenera

```bash
git switch feature/phase-3-ops
git pull --ff-only origin feature/phase-3-ops
docker compose build hr-app
docker compose up -d hr-app
docker compose ps
```

NIE uruchamiaj ponownie `scripts/migrate_auth_db.py` ani `scripts/reset_demo_dataset.py`, i NIE używaj `docker compose down -v`.

Test ręczny: **puste daty neutralne** → daty odwrócone → czerwony komunikat przy `Data do` → poprawa dat → komunikat i czerwona ramka znikają → zgłoszenie przechodzi. Dodatkowo test wielu PDF i ich akcji w tabeli. Zachowaj zrzuty z jasnego i ciemnego motywu oraz link do zielonego PR.


## Uzupełnienie: przełącznik motywu i gotowość infrastruktury

Po przeglądzie wizualnym dodano ręczny przełącznik jasnego/ciemnego motywu na ekranie logowania i w portalu (z zachowaniem preferencji OS jako domyślnej), poprawiono kontrast nazw PDF i przycisków usuwania oraz dodano testy JS sterowania motywem. W audycie OPS wprowadzono `/ready` obejmujące obie bazy, Docker HEALTHCHECK oparty o ten endpoint, ograniczenie PID w Compose i testy regresyjne awarii PostgreSQL w **jednorazowym środowisku CI**. Szczegółowy zakres i ograniczenia: [devsecops-audit-2026-11-18.md](devsecops-audit-2026-11-18.md).
