# HR Leave Manager — Phase 2 SEC (secured laboratory version)

FastAPI + SQLite + HTML/JS. Scenariusz 1: urlopy i fikcyjne zwolnienia lekarskie. Wdrożono logowanie, sesje HttpOnly, CSRF, RBAC i ograniczony upload PDF.

## Szybki start w EndeavourOS

1. **Zatrzymaj Uvicorn.** Wykonaj kopię `instance/` i `uploads/` (`cp -a instance uploads ../hr-leave-backup/` po uprzednim utworzeniu katalogu). Zachowaj istniejące `instance/` i `uploads/`, nie nadpisuj ich plikami z ZIP kodu.
2. W katalogu projektu: `python -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt`.
3. `./prepare-upgrade.sh` — archiwizacja ewentualnych starszych testów z Fazy 1, bez usuwania danych. Następnie `python -m pytest -q` — oczekiwane 15 testów.
4. `python seed_demo.py --db instance/hr_leave.db --uploads uploads` — opcjonalnie doda konta i fikcyjne dane, tworzy kopię SQLite. Operacja jest idempotentna dla kont i wniosków.
5. `./start-project.sh` → `http://127.0.0.1:8001/portal`.

### Konta demonstracyjne

**Hasło wszystkich nowych kont** (lokalny lab): `Demo-HR-2026!ChangeMe`

| E-mail | Rola | Przypisani pracownicy |
|---|---|---|
| manager.it@example.test | MANAGER | Anna Kowalska, Adam Nowak |
| manager.hr@example.test | MANAGER | Ewa Maj, Tomasz Lis |
| anna.kowalska@example.test | EMPLOYEE | tylko własne wnioski |
| adam.nowak@example.test | EMPLOYEE | tylko własne wnioski |
| ewa.maj@example.test | EMPLOYEE | tylko własne wnioski |
| tomasz.lis@example.test | EMPLOYEE | tylko własne wnioski |

Istniejący `admin@example.test` nie ma resetowanego hasła.

## Pliki

- `app/` — kod backendu i portalu.
- `tests/` — testy bieżącej wersji; historyczne scenariusze podatnego projektu w `docs/security/legacy_phase1_tests/`.
- `seed_demo.py` — fikcyjne konta i wnioski, kopia bezpieczeństwa bazy i PDF demo.
- `docs/security/PHASE2_FINAL_REPORT.md` — raport przed/po, STRIDE, ograniczenia.
- `run-security-scans.sh` — końcowe skanowanie na lokalnym EndeavourOS.

**Ważne:** w ZIP kodu nie ma kopii Twojej SQLite ani dokumentów. Baza i załączniki demonstracyjne są dostarczone w **osobnym** ZIP, tylko na użytek lokalny. Nie wysyłaj plików `.db` ani `uploads/` do GitHub.

**Zamknięcie Fazy 2:** po lokalnym skanie powtórnym i manualnym teście UI zapisz kod na gałęzi `feature/phase-2-sec`; dopiero potem PR do main. Bez zakończenia tych czynności etap wdrożenia jest ukończony, ale audyt końcowy pozostaje do potwierdzenia.
