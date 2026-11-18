# Poprawka UI: obsługa PDF w zwolnieniach lekarskich (Faza 2)

> **Archiwalna instrukcja aktualizacji Fazy 2 (nie używać w Fazie 3).** Poprawka jest już częścią `main` i tagu `phase-2-secured`. Nie trzeba jej ponownie instalować w aktualnej wersji.

Pakiet zawiera wyłącznie `app/web/app.js` oraz `app/web/index.html`. Nie zawiera bazy SQLite, załączników ani backendu.

## Zmiany

- W formularzu nowego wniosku opcjonalny wybór PDF pojawia się wyłącznie dla rodzaju `SICK` (zwolnienie lekarskie), przed wysłaniem wniosku.
- Po utworzeniu zwolnienia plik jest przesyłany do powstałego wniosku. Jeśli sam upload się nie powiedzie, wniosek zostaje zapisany i wyświetla się możliwość ponownego przesłania pliku (bez tworzenia drugiego wniosku).
- Akcja „Dodaj PDF” na istniejącym zwolnieniu otwiera osobne okno dialogowe, bez przekierowania do formularza nowego wniosku.
- Akcja „Pokaż PDF” nadal otwiera istniejący załącznik.
- Dla wniosków `VACATION` i `OTHER` pole dodawania PDF pozostaje ukryte. Backend nadal odrzuca PDF dla tych rodzajów wniosków.
- Dodawanie PDF do istniejącego zwolnienia jest dostępne tylko dla wniosku `PENDING` i jego właściciela lub administratora (zgodnie z istniejącym backendem).

## Instalacja (historyczna, nie wykonywać dla aktualnej Fazy 3)

1. Zatrzymaj Uvicorn.
2. Zrób kopię plików `app/web/app.js` i `app/web/index.html`.
3. Rozpakuj ZIP do katalogu głównego `hr-leave-manager`, nadpisując te dwa pliki.
4. Uruchom `python -m pytest -q` i `./start-project.sh`.
5. W przeglądarce odśwież portal przez Ctrl+Shift+R.

## Testy pakietu

- `node --check app/web/app.js` — PASS.
- `python -m pytest -q` — 15 passed (po utworzeniu pustego katalogu `instance/` w środowisku testowym).

Nie umieszczaj w repozytorium plików SQLite i testowych załączników.

## Aktualna Faza 3

Rozwiązanie Fazy 3 zawiera już wybór wielu PDF-ów, ograniczenie zapisu i usuwania do `PENDING`, kontrolę RBAC/CSRF oraz polską walidację formularzy. Starego pakietu ZIP **nie należy** nakładać na aktualny kod ani ponownie uruchamiać migratora. Aktualna instrukcja: [README.md](README.md), [docs/ops/REVIEW_2026-11-18.md](docs/ops/REVIEW_2026-11-18.md).
