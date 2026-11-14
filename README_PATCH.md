# SEC-R1 — poprawka podglądu PDF

Zmienione pliki: `app/web/app.js`, `app/routes/attachments.py`, `tests/test_api.py`.

- `GET /leaves/{leave_id}/attachments`: lista plików przypiętych do wniosku.
- `GET /attachments/{attachment_id}`: `Content-Disposition: inline`, aby przeglądarka mogła wyświetlić PDF.
- Panel: `Pokaż PDF` otwiera faktycznie przypięty plik w nowej karcie; `Dodaj PDF` pozwala dosłać plik do wniosku.
- Zachowano poprawkę HTTP 204 po wylogowaniu.
- Testy: 20 passed.

Instalacja: zatrzymaj Uvicorn, rozpakuj archiwum w katalogu głównym `hr-leave-manager`, nadpisz wskazane pliki, uruchom `python -m pytest -q`, potem `./start-project.sh`. Odśwież stronę Ctrl+Shift+R.

Nie zawiera ani nie usuwa pliku SQLite ani załączników.

Uwaga: SEC-R1 pozostaje fazą przejściową. Nowy endpoint listy załączników wymaga uwierzytelnienia, ale nie sprawdza własności wniosku — RBAC i IDOR zostaną zaadresowane w SEC-R2. Nie udostępniaj aplikacji publicznie.
