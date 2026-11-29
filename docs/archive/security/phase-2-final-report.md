# HR Leave Manager — Faza 2 SEC, raport implementacji

> **Raport historyczny Fazy 2.** Zachowujemy opis ówczesnych napraw i wyników testów, bez przedstawiania ich jako obecnej wersji logowania. Aktualnie używamy Keycloak i PostgreSQL. Bieżące podsumowanie: [sprawozdanie projektu](../../devsecops-report.md).


## Zakres i źródła

Scenariusz 1 „Portal Kadrowy” (AI-Driven DevSecOps). Zakres: FastAPI, SQLite, portal WWW, konta pracowników i managerów, dane demo, ochrona PII i dokumentów, sesje HttpOnly/CSRF, RBAC. Faza 3 (Docker/cloud/CI-CD) jest poza zakresem.

**Wersja bazowa:** tag `phase-1-vulnerable` (`89093b6`). **Wersja po zmianach:** tag `phase-2-secured` (merge commit `0781502` na `main`; PR #1, scalony 2026-11-14). Materiały archiwalne SEC-R1 pokazują stan pośredni, a nie aktualną politykę uprawnień. Podatności dotyczą kontrolowanego lokalnego laboratorium.

## Rejestr zmian przed/po

| ID | Stan przed | Stan po | Weryfikacja |
|---|---|---|---|
| SEC-001 Path Traversal | `/attachments/raw?filename=...` umożliwiał przechodzenie po katalogach | Endpoint zwraca `404`, odczyt pliku wyłącznie przez identyfikator z bazy i wewnętrzną nazwę UUID | `test_path_traversal_tombstone` |
| SEC-002 IDOR / brak autoryzacji | zalogowane konto mogło pobierać cudze załączniki | kontrola własności wniosku, a dla managera przypisanego zespołu | `test_pdf_only_sick_and_file_validation`, `test_manager_cannot_approve_other_team` |
| SEC-003 Zmiana statusu bez uprawnień | każde konto z sesją mogło rozpatrzyć dowolny wniosek | wyłącznie manager przypisanego pracownika lub admin | `test_manager_visibility_and_approval` |
| SEC-004 Walidacja tylko rozszerzenia | plik `.pdf` nie musiał być PDF | nagłówek `%PDF-`, znacznik EOF, blokada wybranych akcji aktywnych, rozszerzenie `.pdf` | `test_pdf_only_sick_and_file_validation`, `test_pdf_reject_active_content` |
| SEC-005 Nieograniczony upload | jednorazowy odczyt bez limitu | limit 5 MiB z odczytem maks. `MAX+1` bajtów | `test_pdf_only_sick_and_file_validation` |
| SEC-006 Ujawnianie PII | `/employees`, `/leaves` bez filtrów ról | filtrowane zapytania oraz kontrola zasobu | `test_employee_sees_only_self`, `test_admin_can_view_all...` |
| SEC-R1 Sessje/CSRF | bez uwierzytelniania (Faza 1) | sesje HttpOnly, SameSite=Strict, synchronizer token CSRF; konta i PBKDF2 | `test_anonymous_cannot_access`, `test_csrf_logout_and_session` |

Mapowanie orientacyjne: OWASP Top 10 2021 A01 Broken Access Control, A04 Insecure Design, A05 Security Misconfiguration; CWE-22, CWE-862/863, CWE-434, CWE-400, CWE-639. **Nie wykonano formalnego CVSS**.

## Logika biznesowa

- Wnioski: `VACATION`, `SICK`, `OTHER`. Dodawanie PDF tylko do `SICK`; inne typy: `400`.
- Kontrola kolizji terminów (wnioski `REJECTED` nie blokują nowych); walidacja kolejności dat.
- Manager widzi siebie i przypisanych pracowników; zatwierdza wyłącznie wnioski przypisanych podwładnych. Admin widzi wszystkich.
- Własne wnioski: pracownik oraz manager. Przegląd szczegółów, PDF, historia i statusy.
- Demo: 2 managerów, 4 pracowników, 8 wniosków oraz fikcyjne PDF-y (seed idempotentny); wcześniejsze rekordy pozostawiono bez modyfikowania.

## Model zagrożeń i granice zaufania

Przeglądarka → sesja Cookie HttpOnly → FastAPI (Origin + CSRF dla mutacji) → SQLAlchemy/SQLite → katalog plików PDF poza statycznym WWW.

- Spoofing: hashowane hasła, losowe identyfikatory sesji, wygaśnięcie.
- Tampering: weryfikacja CSRF i polityka uprawnień.
- Repudiation: ograniczenie protokołu — brak pełnego audytu decyzji/centralnego dziennika.
- Information disclosure: scoping danych i minimalizacja wycieków (`404` dla cudzych zasobów).
- DoS: limit dokumentu 5 MiB; brak globalnego rate-limit logowania.
- Elevation of privilege: role egzekwowane na serwerze, nie w HTML.

## Dowody

Próba lokalna: 15 testów pytest zakończonych `PASS`; smoki na kopii dostarczonej SQLite: login pracownika i managerów, liczby dostępnych pracowników i wniosków, odczyt demo PDF. Wynik był zapisany w historycznym raporcie testów.

Skany **przed naprawą** są w `evidence/baseline`: Semgrep OSS 0, Bandit 0, pip-audit 0 (nie dowodzą braku luk). **Skany po naprawie zostały wykonane na laptopie** i ich pliki znajdują się w `docs/security/evidence/after/`: Semgrep OSS — 0 znalezisk i 0 błędów (17 przeskanowanych plików), Bandit — 0 znalezisk i 0 błędów (523 LOC), pip-audit — 0 zgłoszonych podatności w 16 rozwiązanych zależnościach. Są to wyniki użytych reguł i wersji, nie dowód pełnego bezpieczeństwa.

## Ograniczenia / nieobjęte produkcyjnym hardeningiem

1. Detekcja PDF jest uproszczona (sygnatura/EOF/wybrane ryzykowne akcje), nie zastępuje pełnego parsera, AV/CDR ani sandboxingu.
2. Brak rate-limit logowania, rejestrowania decyzji audytowych i polityki retencji danych medycznych.
3. Ochrona ciasteczka `Secure` musi być włączona na HTTPS przez `HR_COOKIE_SECURE=true`; lokalnie działa HTTP tylko na loopback.
4. Stare wpisy `attachments` z przesłanej bazy mogą wskazywać na pliki nieprzesłane w załączniku (sam plik `.db` nie zawiera zawartości PDF). Takie pozycje wymagają oryginalnych plików z katalogu `uploads/`.
5. Wyniki skanów po naprawach zapisano w `docs/security/evidence/after/`; przy każdej istotnej zmianie kodu należy je ponowić i przejrzeć. Zero zgłoszeń nie gwarantuje pełnego bezpieczeństwa.

## Kryteria akceptacji

- [x] Logowanie i sesje HttpOnly z CSRF.
- [x] RBAC Employee/Manager/Admin i przypisania podwładnych.
- [x] Zablokowanie Path Traversal i IDOR w załącznikach.
- [x] Przesyłanie PDF tylko przy SICK z ograniczeniem wielkości.
- [x] Testy funkcjonalne i bezpieczeństwa kodu.
- [x] Dane demonstracyjne i kopia bazy, bez nadpisania oryginału.
- [x] Uruchomienie Semgrep/Bandit/pip-audit na poprawionej wersji; raporty `docs/security/evidence/after/` bez znalezisk (automatyczna analiza ma ograniczenia).
- [x] Ręczna weryfikacja portalu przez użytkownika na docelowym laptopie: pracownik, decyzje managera, formularz i obsługa PDF (potwierdzone w przebiegu projektu; bez zautomatyzowanego testu E2E w przeglądarce).
- [x] Kod zabezpieczony zmergowany przez PR #1 do `main` i oznaczony tagiem `phase-2-secured`.

## Status kontroli wersji i przekazanie do OPS

PR #1 został scalony 2026-11-14; `main` i utworzona gałąź `feature/phase-3-ops` wskazywały wtedy commit `0781502`. Tag `phase-1-vulnerable` pozostawia podatny punkt odniesienia. Aktualizacje porządkowe dokumentacji nie zmieniają historycznego tagu `phase-2-secured`.

Konta i hasła demonstracyjne pozostawiono świadomie na potrzeby zaliczenia. Aplikacja i dane demonstracyjne są przeznaczone wyłącznie do izolowanego laboratorium.

## Uzupełnienia dokumentacyjne SEC

- [Metodyka „Wirtualnego Red Teamera”](ai-red-team-methodology.md) — rola AI, metoda, przykładowe (odtworzone, nie archiwalne) prompty, dowody i ograniczenia.
- [Macierz podatności przed/po](vulnerabilities-before-after.md) — SEC-001…SEC-006, OWASP/CWE, lokalizacje kodu, status bazowy, remediacja i testy regresji.

Oba dokumenty są uzupełnieniem raportu SEC, a nie nowym wynikiem skanowania. Historyczne tagi nie ulegają zmianie.

## Odniesienie do Fazy 3 (18 listopada 2026)

Niniejszy raport pozostaje **historycznym raportem Fazy 2 SEC**. Nie aktualizujemy historycznej liczby testów, kont ani wyników SAST tak, jakby były wynikami obecnej Fazy 3. W tamtym okresie gałąź `feature/phase-3-ops` przeniosła konta i sesje z SQLite do osobnej PostgreSQL, dodała kontener non-root, CI/CD, rozszerzone testy oraz wielokrotne załączniki PDF z możliwością ich usuwania przed finalizacją. Późniejsze wydania zastąpiły ten układ przez Keycloak i dwie bazy PostgreSQL; gałąź historyczna została usunięta, ale zmiany są widoczne w historii Git. Opis bieżącej implementacji, znanych ograniczeń i weryfikacji jest w [implementation-review-2026-11-18.md](../ops/implementation-review-2026-11-18.md) oraz [local-operations.md](../../operations/local-operations.md). Oddzielne wyniki CI należy pobierać z konkretnego GitHub Actions run, nie z tego historycznego raportu.
