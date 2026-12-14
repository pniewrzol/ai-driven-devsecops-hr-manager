# G2 — audyt techniczny i bezpieczeństwa (14.12.2026)

Punkt odniesienia: main po PR #72, CI 49270898970. Przegląd statyczny; nie jest to pentest ani odbiór infrastruktury produkcyjnej. G3/PR #73 niezależny.

## G2.3 — architektura i powierzchnia API
FastAPI i statyczny portal za Caddy; osobny Keycloak i dwie bazy PostgreSQL. Granice zaufania: przeglądarka–Caddy (TLS), Caddy–aplikacja/Keycloak (sieć frontend), aplikacja–HR DB, Keycloak–identity DB (osobne sieci wewnętrzne), aplikacja–Keycloak (HTTPS, weryfikacja tokenu), aplikacja–wolumen PDF. Mock IAM nie weryfikuje prawdziwego dostawcy tożsamości.

| Moduł | Metody i ścieżki | Polityka docelowa do regresji |
| --- | --- | --- |
| auth | GET /auth/config, POST /auth/login, GET /auth/me, GET/PATCH /auth/profile | config publiczny, login 410, pozostałe własne konto |
| employees | GET/POST /employees | odczyt własny/zespół/admin; zapis admin |
| leaves | GET/POST /leaves, GET /leaves/search, GET /leaves/{id}, PATCH /leaves/{id}/status, POST /leaves/{id}/cancel, POST /leaves/{id}/cancel-decision, GET /leaves/{id}/history | własny/zespół/admin odczyt; własne zgłoszenie i wycofanie; decyzja przypisany manager |
| documents/attachments | GET /leaves/{id}/document, GET/POST /leaves/{id}/attachments, GET/DELETE /attachments/{id}, GET /attachments/raw | kontrola rekordu nadrzędnego; mutacja PDF właściciel/admin tylko SICK PENDING; raw 404 |
| calendar | GET/POST /calendar/days-off, DELETE /calendar/days-off/{id}, GET /calendar/balance, PUT /calendar/entitlements/{employee_id}/{year}, GET /calendar/month | metadane po logowaniu; saldo wg zakresu; dni wolne admin; limit HR/admin |
| team | GET /team/availability | manager/admin |
| hr | GET /hr/directory, /hr/report, /hr/report.csv; PATCH /hr/employees/{id}; PUT /hr/employees/{id}/year/{year} | HR, zakres celowy bez dokumentów medycznych |
| management | GET/POST /management/accounts, PUT /management/accounts/{id}/identity, PATCH /management/accounts/{id}, PATCH /management/employees/{id}/manager, PATCH /management/employees/{id}, GET /management/audit | admin |
| iam | GET /iam/accounts/{id}/sessions; POST /iam/accounts/{id}/logout, /end-session, /password-change | własne konto/admin, zmiana hasła innego konta admin |
| notifications | GET /notifications, GET /notifications/unread, POST /notifications/read-all, POST /notifications/{id}/read | własne powiadomienia |
| public | GET /health, /, /portal, /portal/static/*; domyślne FastAPI OpenAPI/docs | bez danych HR; ocenić ekspozycję dokumentacji |

## G2.4–G2.7 — ustalenia
Identyfikatory poniżej są nowe, nie zastępują nieodzyskanych wcześniejszych G2-001–005.

| ID | Obserwacja statyczna | Działanie/status |
| --- | --- | --- |
| G2-R01 | Upload/delete sprawdzały PENDING bez wspólnej blokady z decyzją managera | Poprawka: blokada aktora, pracownika i wniosku; ponowny odczyt załącznika przy delete. Wymaga testu współbieżności PostgreSQL |
| G2-R02 | Refresh po commit wewnątrz bloku usuwającego plik w razie wyjątku mógł usunąć już zatwierdzony PDF | Refresh przeniesiony poza blok kompensacji; nie rozwiązuje niejednoznacznego wyniku commit ani awarii procesu |
| G2-R03 | Zmiana limitu nie odświeżała roli aktora pod blokadą; walidacja dopuszczała koercję | Poprawka: blokada aktora i strict integer; testy regresji |
| G2-R04 | Weryfikacja tokenu: RS256, issuer/audience, exp, azp, acr, introspekcja, aktywne konto; centralna kontrola dostępu | Pozytywna obserwacja kodu; pełna macierz negatywnych testów nadal potrzebna |
| G2-R05 | GET /leaves i /employees bez paginacji; raport HR wykonuje usage dla każdego pracownika | Ocena obciążenia i kompatybilności, nie zmieniać kontraktu bez pomiarów |
| G2-R06 | Limit 5 MiB dotyczy odczytu pliku po parsowaniu multipart; PDF walidowany heurystycznie | Ocenić limit na proxy/parser, limity liczby plików i kwoty; brak gwarancji bezpiecznego PDF |
| G2-R07 | PostgreSQL: osobna rola aplikacyjna, brak CREATE public; szerokie DML domyślne | Zweryfikować rzeczywiste grants, migracje, indeksy i odtwarzanie backupu |
| G2-R08 | Compose: wewnętrzne sieci DB, app read-only, cap_drop ALL, no-new-privileges; Caddy publikuje porty; Keycloak start root i zrzuca UID | Zweryfikować runtime wszystkich wariantów, ACL sekretów, egress, dostęp do admina za proxy |
| G2-R09 | Semgrep dynamiczne reguły, axe poza lockfile, publikacja zestawu obrazów nieatomowa | Nadal otwarte z G2.2; nie dublować workflow |
| G2-R10 | Introspekcja każdego tokenu i odświeżanie JWKS przy nieznanym kid | Zmierzyć odporność na obciążenie i awarie IAM |
| G2-R11 | GET /health sprawdza proces, nie gotowość DB/IAM | Ustalić osobny readiness bez ujawniania danych |

## G2.8 — regresja i odbiór
Dodano testy walidacji limitów i odmowy operacji PDF dla obcego konta i po finalizacji. SQLite nie potwierdza blokad FOR UPDATE. Wymagane: istniejący CI bez błędów, testy dwóch niezależnych transakcji PostgreSQL, pełny przegląd uprawnień HR/ADMIN/MANAGER/EMPLOYEE, rzeczywiste IAM i kontrola wdrożenia bez operacji destrukcyjnych. Nie uznawać G2 za zakończony przed rozstrzygnięciem ustaleń i zapisaniem wyników. Nie wdrażano na serwerze.

Powyższe obserwacje opisują stan początkowy. Aktualne wyniki dla każdego ID zawiera [rejestr G2](g2-verification.md).
