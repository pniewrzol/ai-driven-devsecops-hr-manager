# Faza 2 SEC — audyt bazowej wersji aplikacji

**Projekt:** HR Leave Manager (AI-Driven DevSecOps), scenariusz 1 — portal kadrowy
**Przedmiot audytu:** `HR_Leave_Manager_Faza_1_Portal_v2.zip` z rozmowy, nie zdalne repozytorium ani lokalna baza użytkownika
**SHA-256 archiwum:** `f5abb43d233f74043e0963cb8cfa486a7977055590686a896df41f71b8d26249`
**Zakres:** FastAPI, endpointy HR, walidacja załączników, SQLite, portal JavaScript, testy
**Środowisko:** analiza statyczna manualna + lokalny pytest na wyodrębnionym, izolowanym katalogu
**Status:** audyt wstępny, **bez remediacji**. Lokalna wersja użytkownika może różnić się od badanego archiwum.

## Cel i zgodność z wymaganiami

Zadaniem Fazy 2 jest analiza SAST, weryfikacja możliwych wektorów ataku (upload PDF, PII, Path Traversal), naprawienie błędów oraz ponowna kontrola działania. Ten pakiet realizuje **etap audytu bazowego**. Nie jest ukończoną Fazą 2 — przed remediacją trzeba wykonać skan Semgrep/Bandit/pip-audit, zachować wyniki, naprawić podatności, uruchomić testy regresyjne i sporządzić wyniki po zmianach.

## Wykonane działania i ograniczenia

- Odczyt kodu backendu, frontendu, schematów Pydantic, ORM i istniejących testów.
- `python -m pytest -v` → **15 passed** (zachowany plik `evidence/pytest-baseline.txt`).
- Testy istniejącego projektu potwierdzają laboratoryjnie: akceptację fałszywego PDF, pobranie załącznika bez logowania oraz Path Traversal do testowego markera.
- Semgrep, Bandit, pip-audit **nie były dostępne w środowisku audytu**; **nie wykonano automatycznych skanów SAST ani audytu CVE zależności**. Poniższe ustalenia to manual code review i wyniki pytest, nie wyniki Semgrep.
- Nie wykonywano ataków na żaden serwer publiczny; pliki testowe i przykłady danych są syntetyczne.

## Ustalenia

| ID | Wektor | Lokalizacja | Dowód | Wstępne ryzyko | OWASP Top 10 2021 | Status |
|---|---|---|---|---|---|---|
| SEC-001 | Path Traversal / arbitralny odczyt pliku | `app/routes/attachments.py:39-46` | `UPLOAD_DIR / filename` bez kontroli wyjścia poza katalog; test `test_known_flaw_legacy_path_traversal_reads_lab_marker` | Krytyczne w niechronionej ekspozycji | A01: Broken Access Control | Potwierdzone testem |
| SEC-002 | Brak uwierzytelnienia / IDOR w API | `app/routes/attachments.py:49-58`, `app/routes/leaves.py:22-35` | Endpoints nie mają auth ani sprawdzenia właściciela; test `test_known_flaw_attachment_can_be_downloaded_without_auth` | Krytyczne przy danych wrażliwych | A01: Broken Access Control | Potwierdzone kodem i testem dla załącznika |
| SEC-003 | Zmiana statusu bez uprawnień kierownika | `app/routes/leaves.py:38-49` | Dowolny klient HTTP może wywołać PATCH; brak kontroli roli | Wysokie | A01: Broken Access Control | Potwierdzone przeglądem kodu; brak osobnego testu autoryzacji |
| SEC-004 | Walidacja PDF wyłącznie po rozszerzeniu | `app/routes/attachments.py:18-27` | `.endswith('.pdf')` bez walidacji zawartości; test `test_known_flaw_fake_pdf_passes_filename_check` | Wysokie | A04: Insecure Design / A05: Security Misconfiguration (zależnie od modelu zagrożeń) | Potwierdzone testem |
| SEC-005 | Nieograniczony odczyt uploadu | `app/routes/attachments.py:25-27` | `await file.read()` odczytuje całość, brak limitu bajtów aplikacyjnych; ryzyko wyczerpania pamięci | Wysokie (zależne od ograniczeń reverse proxy/hosta) | A04: Insecure Design | Potwierdzone przeglądem kodu; brak testu obciążeniowego |
| SEC-006 | Publiczne dane pracowników/wniosków | `app/routes/employees.py:25-27`, `app/routes/leaves.py:22-35` | Pobieranie wszystkich emaili i opisów nieobecności bez autoryzacji; `/portal` oferuje wybór dowolnej osoby | Wysokie | A01: Broken Access Control | Potwierdzone przeglądem kodu |

Dodatkowo `app/routes/employees.py:12-22` pozwala niezalogowanemu klientowi tworzyć pracowników, a `app/routes/leaves.py:11-19` składać wniosek w imieniu dowolnego `employee_id`; należy włączyć te ścieżki do naprawy SEC-002.

## Obszary niepotwierdzone / niezgłaszane jako podatności

- **SQL Injection:** kod `select()` SQLAlchemy nie konkatenował wejścia do SQL w sprawdzonych endpointach; brak podstaw do potwierdzenia SQLi.
- **Stored/Reflected XSS:** pola wyświetlane z API są wstawiane przez `textContent`. Istniejące stałe `innerHTML` nie zawierają danych użytkowników. Nie potwierdzono XSS.
- **CVE zależności:** wymagania określają zakresy wersji bez lockfile; bez uruchomienia audytu zależności nie da się stwierdzić, czy określona wersja jest podatna.
- **CSRF:** aplikacja Fazy 1 nie używa uwierzytelniania sesyjnego. Ochronę CSRF trzeba zaprojektować **razem z nowymi sesjami cookie**, a nie opisywać jako dowiedziony exploit w obecnej architekturze.
- **Dostępność:** obecny panel umożliwia składanie wniosku i upload, ale nie ma pełnego interfejsu zatwierdzania. API ma endpoint PATCH do decyzji.

## Najważniejsze decyzje architektoniczne na remediację

1. Konta użytkowników powiązane z `Employee`, role `EMPLOYEE`, `MANAGER`, `ADMIN` i jawne relacje manager–pracownik. Nie ufać `employee_id` pochodzącemu z formularza bez walidacji względem sesji.
2. Serwerowe sesje oparte o losowe tokeny, wyłącznie zahashowane w bazie; cookie `HttpOnly`, `SameSite=Lax` lub `Strict`, `Secure` w HTTPS, poprawna rotacja/wygaśnięcie i logout. Hasła hashować Argon2id.
3. Zabezpieczenie operacji modyfikujących stan przed CSRF, np. token CSRF w nagłówku + weryfikacja Origin i tokenu; API dla portalu ma wysyłać token pobrany po uwierzytelnieniu.
4. Usunąć endpoint `GET /attachments/raw`; pliki wydawać wyłącznie po ID metadanych, z kontrolą dostępu, magazynem poza publicznie serwowanymi statykami i bez ufania oryginalnej nazwie.
5. Walidacja PDF wielowarstwowa: limit rozmiaru przez streaming, sygnatura + struktura PDF, lista dopuszczonych typów, bezpieczna nazwa serwerowa. Samo sprawdzanie nagłówka `%PDF-` nie wystarcza do pełnej walidacji bezpieczeństwa. Rozważyć skaner malware przy wdrożeniu.
6. Prywatność: filtrować listy po użytkowniku/roli, ograniczyć ujawniane pola PII, sanitizować logi i dodać testy odmowy dostępu.
7. Zmiany w schemacie bazy wykonać migracją i wykonać kopię `instance/hr_leave.db` oraz `uploads/` — nie usuwać danych użytkownika.

## Przydatne polecenia do osobnego skanowania na EndeavourOS

```bash
# Po przygotowaniu osobnej gałęzi i aktywacji venv:
python -m pip install semgrep bandit pip-audit
mkdir -p docs/security/evidence
semgrep scan --config p/python --config p/security-audit app --json > docs/security/evidence/semgrep-before.json
bandit -r app -f json -o docs/security/evidence/bandit-before.json || true
python -m pip_audit -r requirements.txt -f json -o docs/security/evidence/pip-audit-before.json || true
```

**Uwaga:** reguły Semgrep online wymagają dostępu do sieci, a lista CVE zależy od dokładnie zainstalowanych/rozwiązanych wersji. Przed analizą zapisów należy zweryfikować wersje narzędzi i kompletność raportów. Polecenia nie zostały uruchomione w tym audycie.
