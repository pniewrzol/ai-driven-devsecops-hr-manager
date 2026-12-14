# G2 — PostgreSQL i RBAC
Kontynuacja PR #74, bez zmian kontraktów API i migracji.

## Nowe testy
- PostgreSQL: dwa równoczesne nakładające się wnioski — jeden sukces, jedna odmowa 409, jeden rekord.
- PostgreSQL: zatwierdzenie wniosku podczas rozpoczętego uploadu — odmowa 409, brak rekordu i pliku.
- Macierz RBAC: właściciel, współpracownik, pracownik spoza zespołu, manager, HR, admin. Odczyt wniosku, historii, PDF, salda i wyszukiwanie; raporty HR, administracja, dostępność zespołu, decyzje.
- Smoke: rzeczywisty użytkownik hr_app, brak flag uprzywilejowanych, członkostwa hr_owner i TRUNCATE. Sprawdzenia w istniejącym teście źródła i odtworzenia.

Istniejący CI już uruchamia PostgreSQL, test równoległych decyzji managera i odtworzenie obu baz oraz PDF w osobnym projekcie Compose. Nie dublujemy tych testów. Wyniki nowego PR wymagają potwierdzenia CI. Testy macierzy używają SQLite i mock IAM; osobne Browser E2E weryfikuje prawdziwy Keycloak.

## Pozostałe
Test równoległego delete i zmiany limitu, dodatkowe przypadki IAM/IDOR, pomiary SQL i indeksów na reprezentatywnych danych, ograniczenia uploadu, readiness i awarie IAM, hardening runtime, powtarzalność CI i publikacji. Odtworzenie na CI nie zastępuje testu kopii działającej instalacji. Nie wykonywano operacji na serwerze demonstracyjnym.
