# Audyt DevSecOps — HR Leave Manager, Faza 3

> **Dokument archiwalny (18.11.2026).** Ten audyt dotyczył starszej wersji z SQLite HR i własnym systemem logowania. Zostawiamy oryginalne wyniki jako dowód pracy. Obecny system korzysta z Keycloak i dwóch baz PostgreSQL. Aktualny opis: [sprawozdanie](../../devsecops-report.md) i [obsługa lokalna](../../operations/local-operations.md). Chmura nadal nie jest wdrożona.


Data przeglądu: **18 listopada 2026**. Zakres: aktualny kod na `feature/phase-3-ops`, FastAPI, uwierzytelnianie, RBAC, załączniki, Dockerfile, `compose.yaml`, GitHub Actions CI/CD, lokalna architektura SQLite HR + PostgreSQL Auth oraz dokumentacja. Materiał jest przeznaczony na **projekt akademicki**, nie na certyfikację systemu produkcyjnego.

**Metoda:** manualny code/config review według OWASP ASVS (kontrole uwierzytelniania, kontroli dostępu, walidacji i plików), zasada minimalnych uprawnień, least privilege w kontenerach, identyfikacja trust boundaries, testy regresyjne API i kontrolowany fault injection w jednorazowym CI. Ryzyka oznaczono według wpływu i prawdopodobieństwa (nie jest to formalna ocena CVSS).

## 1. Stan zabezpieczeń i ustalenia

| Kontrola | Ustalenia z kodu | Ocena |
|---|---|---|
| Konta i hasła | `Account` i `LoginSession` wyłącznie w PostgreSQL Auth; hasła PBKDF2-HMAC-SHA256, 600 tys. iteracji, losowa sól | Zaimplementowane |
| Sesje i CSRF | Losowe tokeny, po stronie serwera tylko hash tokena, cookie HttpOnly/SameSite Strict, synchronizer CSRF dla mutacji, Origin check | Zaimplementowane; sprawdzić reverse proxy z TLS |
| Role / IDOR | Rola ADMIN widzi całość, MANAGER własny zespół, EMPLOYEE własne dane; `404` dla zasobów obcych | Testowane API i manualnie |
| PDF | Whitelist SICK, status PENDING do dodawania/usuwania, UUID jako nazwa pliku, max 5 MiB na plik, kontrola RBAC + CSRF, `nosniff` i `no-store` dla odczytu | Zaimplementowane; screening PDF ograniczony |
| Baza / izolacja | SQLite HR, PostgreSQL Auth, odrębny Docker volume na PDF, żadnego hostowego portu `5432` | Lokalny PoC zaliczony |
| Dockerfile | Pinned digest obrazu Wolfi, oddzielny builder, użytkownik 10001, brak pip i plików danych w runtime, healthcheck | Hardening częściowy |
| Compose | Read-only filesystem, `no-new-privileges`, `cap_drop: ALL`, tmpfs `noexec`, kontenery oddzielone siecią bridge, limit 256 PID dla aplikacji | Hardening częściowy |
| CI/CD | Permissions: read; actions pinned SHA; pytest + Node tests; Semgrep `--strict`, pip-audit i Trivy HIGH/CRITICAL blokują build; GHCR wyłącznie po `main` | Zaimplementowane i sprawdzane na PR |
| Supply chain | Zależności z auditowanego freeze przechodzą do build; image build z przypiętej bazy | Postgres `postgres:17-alpine` pozostaje zmiennym tagiem |
| Liveness i readiness | `/health` sprawdza HTTP process; nowy `/ready` czyta tabele w **obu** bazach i zwraca 503 przy problemie; Docker HEALTHCHECK używa `/ready` | Do niezależnej walidacji CI na bieżącym PR |
| UI | Własny przełącznik motywu, domyślnie motyw systemowy i opcjonalny lokalny zapis; poprawione PDF link contrast | Testy kodu i manualne sprawdzenie po aktualizacji |

## 2. Wprowadzone poprawki tej iteracji

1. Kontrast PDF w jasnym motywie: ciemnoniebieskie podkreślone nazwy na jasnym, obramowanym tle. W ciemnym motywie jasnoniebieskie linki, czerwony przycisk usuwania; focus-visible dla klawiatury.
2. Przełącznik jasny/ciemny na formularzu logowania oraz w górnym pasku; obsługa `prefers-color-scheme`, `localStorage`, `aria-label` i `aria-pressed`. Bez wysyłania preferencji na serwer.
3. `/ready` jako kontrola dostępności `employees` w SQLite i `accounts` w PostgreSQL, bez wyświetlania błędów SQL lub DSN użytkownikowi. `/health` pozostaje testem życia procesu.
4. Docker HEALTHCHECK przestawiony na `/ready`, limit procesów dla kontenera `hr-app` w Compose.
5. Testy zadań: testy motywu, test walidacji markerów CSS/HTML, test readiness oraz kontrola awarii Auth PostgreSQL na **jednorazowych** wolumenach CI. Weryfikacja składni `docker compose config -q`.

Zmiany nie wymagają migracji bazy i nie modyfikują istniejących wolumenów. Nigdy nie uruchamiaj `scripts/reset_demo_dataset.py` w celu aktualizacji UI.

## 3. Rejestr ryzyk pozostających po poprawkach

| Priorytet | Ryzyko | Zalecane działanie |
|---|---|---|
| **Wysoki przed publiczną chmurą** | Brak rate limiting oraz lockout/rejestrowania prób logowania | Reverse-proxy rate limit i obserwowalność, a docelowo limiter aplikacyjny; nie wystawiać kont demo publicznie |
| **Wysoki przed publiczną chmurą** | Projekt korzysta z hasła demonstracyjnego współdzielonego między kontami | Wyłącznie środowisko laboratoryjne, dostęp ograniczony do testujących; przed wdrożeniem na publicznej domenie zmiana danych/hasła lub sieciowa blokada dostępu |
| **Wysoki przed publiczną chmurą** | Brak AV/CDR/pełnej analizy PDF oraz możliwości umieszczenia PDF w sandbox | Nie importować dokumentów prawdziwych osób, kontrolować pochodzenie plików i dostęp |
| **Średni** | Kontener PostgreSQL używa zmiennego tagu `postgres:17-alpine`; w bieżącej bazie CI Trivy blokuje tylko **obraz aplikacji** | Przypiąć digest PG po zatwierdzeniu wydania, dodatkowo skanować obraz PG i dokumentować wyniki |
| **Średni** | Brak logu audytowego, rate-limit globalnego i kontroli wyścigów przy równoczesnym zatwierdzaniu/usuwaniu | Do budowy produkcyjnej dodać zdarzenia, audyt i blokowanie transakcji |
| **Średni** | SQLite HR ma odwołanie do kont w **innej** bazie, więc nie istnieje międzybazowy FK | Weryfikować mapowanie ID w API i kopiach zapasowych; przywracać wszystkie 3 zasoby z tej samej migawki |
| **Średni** | Origin/Host CSRF za reverse proxy może wymagać dostosowania zaufanych nagłówków | Testować `HR_COOKIE_SECURE=true`, HTTPS, host, forward headers i mutacje przed udostępnieniem na zewnątrz; nie wyłączać CSRF |
| **Niski/operacyjny** | Lokalny motyw w `localStorage` nie przenosi się między przeglądarkami | Zamierzone — to ustawienie tylko interfejsu |
| **Niski/operacyjny** | `/ready` nie zastępuje alertingu ani regularnych backupów | Monitorować poświadczenia i połączenia, wdrożyć alerty i odtwarzanie |
| **Niski** | GCE, rootless Docker hosta, Caddy TLS, IAM, reguły VPC i backup off-VM **nie były jeszcze wdrażane** | Zrealizować osobno według runbooku i dostarczyć dowody z infrastruktury |

### Ograniczenie narzędzi skanujących

Semgrep + pip-audit + Trivy obejmują odpowiednio wybrane reguły kodu, biblioteki Python i obraz aplikacji. **Zielone CI nie dowodzi braku podatności.** Hadolint to osobny linter Dockerfile, Checkov obsługuje różne formaty IaC, lecz nie należy automatycznie zakładać, że `compose.yaml` będzie analizowany przez Checkov jak pełnoprawne Docker Compose. Dlatego CI korzysta dodatkowo z `docker compose config -q` i statycznej kontroli ograniczeń. Hadolint oraz polityki Compose można rozszerzyć przy kolejnej iteracji. <https://github.com/hadolint/hadolint> i <https://www.checkov.io/2.Basics/CLI%20Command%20Reference.html>.

## 4. Interpretacja wyników

Wynik PR powinien obejmować: `Application tests`, `Source and dependency security gate`, `Build, scan and smoke-test image`. Dopiero jeżeli wszystkie zakończą się sukcesem, można wykonać merge do `feature/phase-3-ops`; push na `main` pozostaje odrębnym krokiem i może uruchamiać publikację GHCR.

**Test ręczny po aktualizacji:** na ekranie logowania i w panelu zmień motyw dwukrotnie, odśwież, sprawdź zachowanie preferencji. Zweryfikuj link PDF, usunięcie dokumentu właściciela przy PENDING i brak możliwości managera, następnie `/health` i `/ready` (oba powinny zwracać 200). Nie zatrzymuj lokalnej bazy do testowania 503 — taki przypadek obsługuje izolowany test kontenerowy CI.

## 5. Następny etap: wdrożenie chmurowe

1. Zdefiniować dostęp ograniczony do laboratorium (GCE, firewall, IAP/OS Login).
2. Spiąć Compose z zatwierdzonym digestem GHCR, włączyć `HR_COOKIE_SECURE=true`, uruchomić HTTPS przez Caddy.
3. Sprawdzić RBAC, CSRF, logowanie, załączniki oraz brak portu `5432` wystawionego publicznie.
4. Wykonać spójne kopie PostgreSQL, SQLite i PDF; wykazać test odtworzenia do osobnych wolumenów.
5. Zebrać dowody infrastruktury do końcowego raportu studenckiego.
