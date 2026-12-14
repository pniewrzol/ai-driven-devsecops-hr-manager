# G2 — PostgreSQL i RBAC
Kontynuacja PR #74, bez zmian kontraktów API i migracji.

## Nowe testy
- PostgreSQL: dwa równoczesne nakładające się wnioski — jeden sukces, jedna odmowa 409, jeden rekord.
- PostgreSQL: zatwierdzenie wniosku podczas rozpoczętego uploadu — odmowa 409, brak rekordu i pliku.
- Macierz RBAC: właściciel, współpracownik, pracownik spoza zespołu, manager, HR, admin. Odczyt wniosku, historii, PDF, salda i wyszukiwanie; raporty HR, administracja, dostępność zespołu, decyzje.
- Smoke: rzeczywisty użytkownik hr_app, brak flag uprzywilejowanych, członkostwa hr_owner i TRUNCATE. Sprawdzenia w istniejącym teście źródła i odtworzenia.

Istniejący CI już uruchamia PostgreSQL, test równoległych decyzji managera i odtworzenie obu baz oraz PDF w osobnym projekcie Compose. Nie dublujemy tych testów. Testy macierzy używają SQLite i mock IAM; osobne Browser E2E weryfikuje prawdziwy Keycloak.

## Regresja blokad i zgodność schematu

W PostgreSQL 16 odtworzono cykl oczekiwania. Upload trzymał blokadę konta pracownika i czekał na wiersz pracownika. Decyzja managera trzymała wiersz pracownika i przy zapisie powiadomienia potrzebowała blokady `KEY SHARE` na koncie odbiorcy do kontroli klucza obcego.

Przy decyzjach, operacjach PDF i zmianach limitu konto aktora jest teraz odczytywane z `FOR NO KEY UPDATE`. Ta blokada dopuszcza kontrolę klucza obcego, a nadal wyklucza równoczesną zmianę roli, dezaktywację i usunięcie konta. Kolejność pozostaje taka sama — konto, pracownik, a dla operacji na wniosku także wniosek. Pracownik i wniosek zachowują `FOR UPDATE`. Test PDF sprawdza przez `pg_blocking_pids`, że transakcja uploadu faktycznie czeka na decyzję, oraz potwierdza jedno powiadomienie o zatwierdzeniu.

W GitHub Actions brak `TEST_POSTGRES_URL` powoduje błąd testów PostgreSQL. Test zgodności uruchamia `alembic check` na osobnym schemacie po migracji do `head`. Model odwzorowuje indeks `ix_leave_entitlements_employee_year` z migracji `20261127_04`. Nie zmieniono istniejących baz ani migracji.

## Pozostałe
Test równoległego delete i zmiany limitu, dodatkowe przypadki IAM/IDOR, pomiary SQL i indeksów na reprezentatywnych danych, ograniczenia uploadu, readiness i awarie IAM, hardening runtime, powtarzalność CI i publikacji. Odtworzenie na CI nie zastępuje testu kopii działającej instalacji. Nie wykonywano operacji na serwerze demonstracyjnym.
