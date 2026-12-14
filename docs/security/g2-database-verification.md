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

## Dalsza weryfikacja G2 (14.12.2026)

| Ustalenie | Wynik i granice testu |
| --- | --- |
| G2-R01, R03 | Dwie niezależne sesje PostgreSQL. Po zatwierdzeniu wniosku równoległe usunięcie załącznika kończy się 409, rekord i bajty PDF pozostają bez zmian. Po złożeniu dwudniowego wniosku obniżenie limitu z 2 do 1 dnia kończy się 409. Test sprawdza saldo oraz rzeczywiste oczekiwanie na blokadę. |
| G2-R04 | Współpracownik, pracownik innego zespołu, manager i HR nie mogą odczytać ani zmienić sesji innego konta lub wymusić zmiany hasła. Odmowa następuje przed wywołaniem IAM. Testy obejmują też odmowę modyfikacji cudzego PDF. |
| G2-R05 | Raport HR pobiera limity, urlopy i dni wolne zbiorczo. W teście SQLite z 4 i 54 osobami przed zmianą było odpowiednio 12 i 112 zapytań. Po zmianie oba przypadki wymagają 5. Na PostgreSQL 16 przy 4, 54 i 500 fikcyjnych osobach z jednym zatwierdzonym urlopem na osobę uzyskano po 5 zapytań i poprawne sumy. To pomiar liczby zapytań, nie czasu odpowiedzi pod obciążeniem. Nie zmieniano indeksów. |
| G2-R06 | Endpoint przyjmuje jeden plik w polu `file` na żądanie, bez dodatkowych pól. Limit PDF wynosi 5 MiB. Strumień multipart jest ograniczony do 6 MiB wraz z metadanymi także bez Content-Length. Kolejne pliki do tego samego wniosku wymagają osobnych żądań. |
| G2-R08 | Dla aplikacji dodano nodev do tmpfs w trzech wariantach Compose. Smoke sprawdza CapEff i NoNewPrivs procesu, a także UID i system plików. |
| G2-R11 | Operator po migracji uruchamia `timeout 30 docker compose exec -T app python -m app.readiness`. Kod 0 oznacza odczyt schematu aplikacji i poprawną odpowiedź OIDC discovery oraz JWKS przez TLS. Błąd oznacza brak gotowości. Test nie wysyła tokenu, nie sprawdza logowania ani introspekcji. Publiczny `/health` pozostaje sondą procesu. |

## Zakres dalszej weryfikacji

Aktualne wyniki i pozostałe decyzje opisuje [rejestr kontroli G2](g2-verification.md).

- G2-R02 i R06 — awarie przy zapisie i sprzątanie osieroconych plików, kwoty oraz ocena walidacji zawartości PDF.
- G2-R05 i R10 — plany zapytań przy reprezentatywnej historii, paginacja, obciążenie i zachowanie IAM przy rotacji kluczy.
- G2-R07 i R08 — potwierdzenie procedur kopii, ACL i egress na docelowej infrastrukturze przez operatora. Smoke działa na zasobach jednorazowych.
- G2-R09 — zakres i wersjonowanie reguł SAST oraz procedura weryfikacji kompletności zestawu obrazów. Zobacz [kontrolę łańcucha dostaw](ci-supply-chain.md).

Wyniki należy powiązać z przebiegiem CI dla zatwierdzonego commita. Przegląd G2 pozostaje otwarty. Nie wykonywano operacji na serwerze demonstracyjnym.
