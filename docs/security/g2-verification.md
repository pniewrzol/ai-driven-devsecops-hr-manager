# G2 — wyniki weryfikacji technicznej, 14.12.2026

Zakres obejmuje repozytorium i jednorazowe środowiska CI. [Pierwotny audyt](g2-technical-audit.md) opisuje stan przed poprawkami. [Testy baz i ról](g2-database-verification.md) opisują pierwsze pomiary. [PR #76](https://github.com/pniewrzol/ai-driven-devsecops-hr-manager/pull/76) gromadzi dalsze zmiany. Wyniki Actions należy sprawdzać dla ostatniego SHA tej gałęzi, a publikację dla SHA scalenia na main.

## Rejestr kontroli

| ID | Weryfikacja | Ograniczenia i decyzje |
| --- | --- | --- |
| R01, R03 | Pięć testów współbieżności PostgreSQL obejmuje decyzje, nakładanie dat, dodawanie i usuwanie PDF oraz zmianę limitu. | Warianty PDF i limitu potwierdzają oczekiwanie przez pg_blocking_pids. SQLite nie jest dowodem blokowania. |
| R02 | Testy wymuszają kolizję nazwy, błąd synchronizacji pliku, błąd INSERT, utratę potwierdzenia COMMIT i błąd unlink. | Plik istniejący lub potencjalnie zatwierdzony zostaje zachowany. Baza i system plików nie tworzą jednej transakcji. Po awarii wymagane jest uzgodnienie danych. |
| R04 | Macierz ról, IDOR, kontrola IAM przed wywołaniem dostawcy, walidacja tokenów i osobny Browser E2E z Keycloak. | Weryfikacja obejmuje scenariusze z testów. Konto operatora i rzeczywisty realm wymagają osobnego odbioru. |
| R05 | Raport HR pobiera dane zbiorczo. Test obciążeniowy poniżej. Listy pracowników i wniosków obsługują opcjonalny kursor. | Dotychczasowi klienci bez limitu nadal otrzymują pełną dozwoloną listę. |
| R06 | Jedno pole pliku, PDF do 5 MiB, strumień multipart do 6 MiB, również bez Content-Length. | Kolejne żądania mogą dodawać dalsze dokumenty. Kontrola sygnatury i znaczników nie zapewnia pełnej oceny treści. Brak globalnej kwoty. Właściciel określa limit zasobów, retencję i wymóg skanowania przed użyciem innych danych niż fikcyjne. |
| R07, R08 | Smoke sprawdza skuteczne prawa hr_app, obie wewnętrzne sieci baz, odtworzenie i powiązania plików. Wariant Remote Demo w CI sprawdza także zestaw sekretów dostępny dla UID 10001 po restarcie usług. | Odbiór docelowej VM opisano poniżej. |
| R09 | [Kontrola łańcucha dostaw](ci-supply-chain.md) obejmuje audyt źródeł, obrazów i sprawdzenie czterech tagów po publikacji. | Reguły z rejestru są zmienne. Publikacja nie jest atomowa. W razie niepełnego zestawu zachować poprzednią zweryfikowaną wersję. |
| R10 | Przy ośmiu jednoczesnych weryfikacjach tej samej generacji kluczy liczba ponownych odczytów JWKS spadła z 8 do 1. Introspekcja odbyła się 8 razy. Test obejmuje nowy oraz ponownie użyty kid. | Pomiar wykorzystuje lokalne klucze i symulowany transport. Nie mierzy przepustowości docelowego IAM. Niezależne kolejne błędy podpisu nadal mogą wymagać odświeżenia. |
| R11 | Sonda wewnętrzna sprawdza schemat HR i bieżące klucze OIDC przez TLS. Testy obejmują brak tabel i niedostępność JWKS. | Publiczne /health sprawdza tylko działanie procesu. |

## PostgreSQL i stronicowanie

Powtórzenie na jednorazowej bazie wskazanej przez TEST_POSTGRES_URL wymaga polecenia
`python -m pytest -q -s tests/test_postgres_migration.py -k under_load`.
Na PostgreSQL 16.16 dla 500 fikcyjnych osób po 60 wniosków z pięciu lat wykonano osiem raportów i osiem pobrań drugiej strony w czterech wątkach w 0,581 s. Zapytanie o 20 identyfikatorów pracownika w kolejności malejącej dało plan Limit → Index Scan, 151 trafień bufora i 0,973 ms czasu wykonania. To pojedyncza próba lokalna. Test sprawdza zakres danych i wyniki, bez progu zależnego od sprzętu. Nie dodano indeksu ani migracji na podstawie jednej próby.

Dla GET /employees i GET /leaves można podać `?limit=50`, a następnie `?limit=50&after_id=123`, gdzie 123 jest ostatnim otrzymanym ID. Zakres limitu to 1–100. Kursor nie zastępuje kontroli roli. Pusta lista oznacza koniec. Portal do wyszukiwania nadal używa /leaves/search.

## Uzgadnianie plików

1. Wstrzymać zapisy, zweryfikować właściwy projekt Compose, bazę oraz wolumen uploads. Wykonać spójną, zabezpieczoną kopię. Używać tej samej konfiguracji Compose co uruchomiona aplikacja.
2. W działającym kontenerze aplikacji wykonać `docker compose exec -T app python -m app.attachment_audit`. Polecenie nie modyfikuje plików ani rekordów i wypisuje tylko liczniki. Kod 0 oznacza zerowe liczniki. Błąd odczytu lub niezgodność blokują odbiór.
3. Dla missing_or_invalid i duplicate_names porównać rekordy i spójną kopię w izolacji. Dla unexpected_entries wyjaśnić typ wpisu bez podążania za dowiązaniami. Dla unreferenced potwierdzić brak aktywnego zapisu i brak odniesień w prawidłowej bazie. Dopiero po zgodzie operatora przenieść potwierdzone nadmiarowe pliki do chronionej kwarantanny poza uploads. Nie usuwać automatycznie.
4. Powtórzyć audyt i potwierdzić odczyt właściwego PDF z konta uprawnionego. Samo porównanie nazw nie potwierdza integralności zawartości.

## Odbiór operatora

[Dokumentacja infrastruktury](../deployment/remote-infrastructure-security.md#kopie-i-odtwarzanie) potwierdza wcześniejsze kopie. Brak protokołu odtworzenia tej wersji z rzeczywistej kopii. Do formalnego odbioru dołączyć datę, SHA i digesty, identyfikator dowodu oraz wyniki poniższych kontroli bez danych HR, sekretów i pełnych logów.

- Odtworzenie obu baz i PDF w odseparowanym środowisku bez aktywnego tunelu. Potwierdzić schemat, powiązania IAM, odczyt przykładowego dokumentu i audyt nazw.
- Efektywne ACL plików, sekrety dostępne dla usług, dostęp do administracji tylko z dozwolonych źródeł oraz egress zgodny z regułami operatora.
- Właściciel podejmuje decyzję dla pozostałych ograniczeń i zapisuje osobę odpowiedzialną oraz termin przeglądu. Brak wyniku pozostaje otwartą pozycją.

Kontrole CI nie potwierdzają stanu działającego demo. Ten dokument nie stanowi zgody na wdrożenie.
