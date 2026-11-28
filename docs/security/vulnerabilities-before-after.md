# Macierz SEC — podatności przed i po naprawie

> **Porównanie historyczne.** Macierz przedstawia podatny prototyp i zabezpieczoną wersję Fazy 2. Fragmenty o hasłach i sesjach dotyczą tamtego etapu, a nie aktualnego logowania przez Keycloak. Opis obecnej wersji znajduje się w [sprawozdaniu](../SPRAWOZDANIE_DEVSECOPS.md).


**Scenariusz:** HR Leave Manager; porównanie `phase-1-vulnerable` (`89093b6`) z `phase-2-secured` (`0781502`).  
**Metoda:** przegląd kodu, STRIDE, lokalne testy regresji, raporty Semgrep/Bandit/pip-audit.  
**Zakres:** wymogi SEC ze scenariusza 1 w instrukcji akademickiej.

> Lokalizacje poniżej podają ścieżki i funkcje, a nie numery linii — numery mogą zmieniać się między wersjami. Oznaczenia OWASP Top 10 (2021) i CWE są klasyfikacją analityczną. Nie wykonano formalnej oceny CVSS.

## Macierz ustaleń

| ID / ryzyko | OWASP 2021 / CWE (orientacyjnie) | Przed — wersja podatna | Po — lokalizacja w kodzie | Dowód po zmianie |
|---|---|---|---|---|
| **SEC-001 Path Traversal** | A01 Broken Access Control / CWE-22 | `app/routes/attachments.py`: `GET /attachments/raw` składał ścieżkę z parametru klienta, umożliwiając odczyt laboratoryjnego markera poza `uploads`. **PoC potwierdzony.** | `app/routes/attachments.py`: `legacy_raw_download` zawsze zwraca 404; `download_attachment` pobiera rekord po ID, wymusza nazwę UUID PDF i sprawdza plik. | `test_path_traversal_tombstone` (404). |
| **SEC-002 Brak auth / IDOR załączników i wniosków** | A01 / CWE-862, CWE-639 | API pozwalało pobrać PDF bez logowania; brak sprawdzenia właściciela. **Pobranie bez auth potwierdzone testem.** | `app/auth.py`: `get_session` / `require_user`; `app/access.py`: `ensure_leave_access`; `app/routes/attachments.py`: `download_attachment`, `list_attachments`. | `test_anonymous_cannot_access`, `test_pdf_only_sick_and_file_validation`, `test_employee_sees_only_self`. |
| **SEC-003 Decyzja o statusie bez uprawnień** | A01 / CWE-863 | `app/routes/leaves.py`: `PATCH /leaves/{id}/status` bez kontroli roli. **Ustalenie z inspekcji kodu, bez oddzielnego bazowego PoC.** | `app/routes/leaves.py`: `update_status`; `app/access.py`: `require_manager_of`. Tylko przypisany manager/admin może rozpatrzyć wniosek. | `test_manager_visibility_and_approval`, `test_manager_cannot_approve_other_team`. |
| **SEC-004 Fałszywy / aktywny PDF** | A04 Insecure Design / CWE-434 | Upload sprawdzał tylko rozszerzenie `.pdf`; plik o dowolnej treści przechodził. **PoC potwierdzony.** | `app/routes/attachments.py`: `validate_pdf`, `upload_attachment`. Sygnatura `%PDF-`, `%%EOF`, blokada kilku wybranych akcji aktywnych oraz upload wyłącznie do `SICK`. | `test_pdf_only_sick_and_file_validation`, `test_pdf_reject_active_content`. |
| **SEC-005 Brak limitu wielkości pliku** | A04 / CWE-400 | `await file.read()` bez limitu aplikacyjnego. **Potwierdzono w kodzie; nie wykonano bazowego testu DoS.** | `app/routes/attachments.py`: `MAX_PDF_BYTES = 5 * 1024 * 1024`; odczyt do `MAX+1`, HTTP 413 po przekroczeniu. | `test_pdf_only_sick_and_file_validation` (oversize → 413). |
| **SEC-006 Ujawnienie PII z list pracowników/wniosków** | A01 / CWE-200, CWE-862 | `GET /employees`, `GET /leaves` udostępniały dane bez scoping ról. **Potwierdzone inspekcją kodu.** | `app/routes/employees.py`: `list_employees`; `app/routes/leaves.py`: `list_leaves`, `get_leave`; `app/access.py`: `ensure_employee_access`. | `test_employee_sees_only_self`, `test_admin_can_view_all_but_unauthorized_user_cannot_see_personal_data`. |
| **SEC-R1 Sesje/CSRF (mechanizm przekrojowy)** | A01/A07 Identification and Authentication Failures / CWE-287, CWE-352 | W Fazie 1 nie było loginu ani sesji, a więc ochrona CSRF oparta na cookies nie miała jeszcze zastosowania. | `app/auth.py`: hash haseł PBKDF2, token sesji, CSRF i cookie HttpOnly/SameSite; `app/routes/auth.py`: login/logout/me. | `test_anonymous_cannot_access`, `test_csrf_logout_and_session`. |

**Legenda statusów bazowych:** „PoC potwierdzony” oznacza dowód z historycznego testu w kontrolowanym laboratorium. „Inspekcja kodu” oznacza brak odpowiedniej kontroli wskazany na podstawie implementacji, nie wykonany exploit. SEC-002 i SEC-006 częściowo dotyczą tego samego pierwotnego problemu braku autoryzacji.

## Testy i wynik automatycznych skanerów

| Kontrola | Baseline — przed | Po naprawie | Interpretacja |
|---|---:|---:|---|
| Semgrep | 0 zgłoszeń (13 plików) | 0 zgłoszeń (17 plików) | Użyte reguły nie wskazały ustaleń |
| Bandit | 0 zgłoszeń (251 LOC) | 0 zgłoszeń (523 LOC) | Brak trafień w przeszukanych regułach Pythona |
| pip-audit | 0 zgłoszonych CVE (16 zależności) | 0 zgłoszonych CVE (16 zależności) | Ocena badanych wersji zależności |
| pytest | Bazowe testy podatności przechodziły, potwierdzając niebezpieczne zachowanie | **15 passed** | Testy nowej wersji weryfikują blokady i funkcjonalność |

Źródła liczb: `Phases/phase2-audit-deliverable/docs/security/evidence/pytest-baseline.txt`, `docs/security/evidence/baseline/`, `docs/security/evidence/after/`.

**Nie należy liczyć „6 wykryć SAST”**: sześć ustaleń pochodzi z przeglądu kodu i testów. Brak zgłoszeń automatycznych nie oznacza braku podatności.

## Ograniczenia remediacji

- Filtracja PDF jest **podstawowa**: nie stanowi pełnej analizy formatu ani skanowania antywirusowego (AV/CDR).
- Dostęp do danych jest egzekwowany przez logikę aplikacji, ale dla produkcji należałoby dodać bardziej rozbudowane audytowanie decyzji i ochronę przed brute force.
- Dla HTTPS należy ustawić `HR_COOKIE_SECURE=true`; TLS, WAF i CI/CD należą do Fazy 3.
- Ten dokument zestawia wyniki istniejących zapisanych testów; sam nie jest nowym testem penetracyjnym.

## Referencje repozytorium

- `Phases/phase2-audit-deliverable/docs/security/01_SECURITY_AUDIT.md` — ustalenia bazowe i ich poziom pewności.
- `Phases/phase2-audit-deliverable/docs/security/02_THREAT_MODEL.md` — STRIDE.
- `docs/security/PHASE2_FINAL_REPORT.md` — opis remediacji.
- `docs/security/AI_RED_TEAM_METHODOLOGY.md` — rola AI i rozróżnienie hipotez od dowodów.

**Wniosek:** wskazane wektory scenariusza akademickiego są objęte remediacją i testami regresji. Pozostaje ryzyko rezydualne wynikające z uproszczeń laboratoryjnych.
