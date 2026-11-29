# Faza 2 SEC — wyniki skanowania automatycznego (baseline)

> **Dokument historyczny („przed naprawą”).** Wymienione niżej „następne działania” zostały zrealizowane w Fazie 2. Aktualny stan i wyniki „po” opisuje `docs/security/phase-2-final-report.md`; raporty końcowe znajdują się w `docs/security/evidence/after/`.

Data analizy: 2026-11-14

## Zakres i wyniki

| Narzędzie | Zakres raportu | Znaleziska | Błędy narzędzia |
|---|---|---:|---:|
| Semgrep (`semgrep.json`) | 13 plików `app/` | 0 | 0 |
| Semgrep rozszerzony (`semgrep-extended.json`) | 13 plików `app/` | 0 | 0 |
| Bandit (`bandit.json`) | 251 LOC Python (`app/`) | 0 | 0 |
| pip-audit (`pip-audit.json`) | 16 rozwiązanych zależności | 0 | brak listy błędów w formacie raportu |

Semgrep 1.185.0, silnik OSS. Raporty Semgrep wymieniają te same 13 plików. Raport Bandit: `generated_at=2026-11-14T11:55:11Z`.

## Interpretacja

- Puste `results` oznacza brak dopasowań dla uruchomionych reguł, a nie dowód braku podatności.
- Bandit analizuje kod Pythona, nie weryfikuje pełnej logiki uwierzytelniania i autoryzacji, ani działania interfejsu WWW.
- pip-audit nie zgłasza znanych CVE w zestawie wersji rozwiązanym na potrzeby tego skanu. `requirements.txt` używa zakresów wersji, zatem należy porównać wynik z faktycznie zainstalowanym środowiskiem aplikacji oraz przygotować reprodukowalny lockfile.
- Wcześniejszy audyt manualny wykazał sześć obszarów ryzyka: SEC-001 Path Traversal, SEC-002 brak kontroli dostępu, SEC-003 decyzje bez uprawnień, SEC-004 walidacja uploadu, SEC-005 brak limitów uploadu, SEC-006 ujawnianie danych. Dowody z poprzednich testów dotyczą zwłaszcza Path Traversal, pobierania załączników bez autoryzacji i fałszywego pliku PDF.
- Ocena severity/priorytetów jest wstępna do czasu pełnego modelowania zagrożeń.

## Następne działania

1. Zachować wyniki jako dowód skanowania bazowego na gałęzi `feature/phase-2-sec`; przed publikacją przejrzeć pliki pod kątem sekretów i danych osobowych.
2. Udokumentować testy negatywne dostępu: anonimowy klient, pracownik A/B, manager, admin.
3. Wprowadzić uwierzytelnianie sesyjne, ciasteczka HttpOnly + Secure (dla HTTPS), SameSite, ochronę CSRF i serwerową autoryzację zasobów.
4. Zabezpieczyć przechowywanie i pobieranie załączników, typ i rozmiar plików, kontrolę właściciela; usunąć endpoint z dowolną ścieżką.
5. Powtórzyć testy regresyjne i skany (baseline vs secured), dokumentując zmiany oraz ograniczenia skanerów.

## Uwagi o repozytorium

Katalogi `instance/` i `uploads/` należy sprawdzić pod kątem plików już śledzonych przez Git (`git ls-files instance uploads`). `.gitignore` nie usuwa z historii plików dodanych wcześniej.
