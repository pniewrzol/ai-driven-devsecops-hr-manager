# G2 — weryfikacja kodu i ryzyko rezydualne

Stan na 14.12.2026. Punktem odniesienia jest `main` po PR #73 (`710a877`). [Audyt początkowy](g2-technical-audit.md) i [wyniki PostgreSQL](g2-database-verification.md) zawierają szczegóły pomiarów. Dowód ostatniej rewizji stanowi przebieg CI przypisany do PR oraz jego artefakty. Kontrole VM pozostają otwarte. Właściciel nie zatwierdził poniższych ryzyk.

## Wyniki i zakres

W izolowanym środowisku z PostgreSQL 16, SQLite i Pythonem 3.12 przeszły 252 testy. Jeden opcjonalny test wymaga osobnego realmu Keycloak. Pozostaje ostrzeżenie o wycofywaniu integracji Starlette TestClient z httpx. Właściwe logowanie OIDC z MFA, odświeżanie, TLS i wylogowanie obejmuje oddzielne zadanie Browser E2E. Wszystkie trzy konfiguracje Compose przeszły lokalną walidację IPAM. W [planie G4](../deployment/g4-deployment-plan.md) opisano kryteria dopuszczenia wydania.

Przegląd objął kontrolę obiektu nadrzędnego i roli, odnowienie decyzji pod blokadą, parametry SQLAlchemy, walidację pól i ograniczony wybór sortowania. Interfejs tworzy tekst przez DOM, a CSV zabezpiecza początki formuł. Chronione trasy zwracają `private, no-store`. Portal wysyła nagłówek Bearer do własnego origin, blokuje przekierowania i nie utrwala tokenów. Klasyczne CSRF z automatycznym ciasteczkiem API nie jest tu podstawowym modelem. Po przejściu na uwierzytelnianie ciasteczkiem trzeba ponownie ocenić CSRF. Oddzielnie chronimy przepływ OIDC z PKCE i stanem sesji. Logi i artefakty nie powinny zawierać nagłówków autoryzacji, danych HR, PDF, argumentów zapytań z danymi osobowymi ani sekretów.

## Rejestr kontroli

Wynik „zaliczono” dotyczy opisanej próby. Status odnosi się do miejsca pozostałych prac.

| ID i problem | Zabezpieczenie | Dowód i wynik | Ryzyko oraz działanie | Status i kontrola G4 |
| --- | --- | --- | --- | --- |
| G2-R01 · równoczesna decyzja i modyfikacja PDF | Wspólna kolejność blokad aktora, pracownika i wniosku. Ponowny odczyt przed usunięciem | `test_postgres_migration.py` zaliczył upload i delete podczas decyzji, zwrot 409 | Inny poziom izolacji może zmienić zachowanie. Utrzymać test dwóch sesji przy zmianie silnika | Regresja zaliczona. G4 tylko przy zmianie bazy |
| G2-R02 · utrata pliku po COMMIT | Wyłączne tworzenie, fsync, kompensacja przed COMMIT, zachowanie pliku przy utracie potwierdzenia | `test_attachment_recovery.py` zaliczył kolizję, awarie zapisu, potwierdzenia i usuwania | Możliwe sieroty po awarii. Uzgodnić bazę z wolumenem, stosować kwarantannę | Kod zweryfikowany. G4 tak, próba restore |
| G2-R03 · utrata aktualności roli i limitu | Ponowny odczyt aktora pod blokadą, ścisły typ i ochrona salda | `test_postgres_migration.py` zaliczył równoległą zmianę limitu z wynikiem 409. `test_g2_security_regression.py` zaliczył walidację | Ręczne zmiany SQL omijają aplikację. Ograniczyć DML i przejrzeć role | Kod zweryfikowany. G4 tak, grants |
| G2-R04 · granice IAM i dostępu do obiektów | RS256, issuer, audience, terminy, kontrola klienta i MFA, introspekcja, aktywne konto, RBAC i powiązanie z obiektem | `test_token_verification.py`, `test_iam_security.py`, `test_g2_role_matrix.py` zaliczone. Obejmuje odmowę przed kontaktem z IAM | Realm i mapowania VM mogą się różnić. Sprawdzić MFA, wygasanie i cztery role | Regresja zaliczona. G4 tak |
| G2-R05 · listy i koszt raportów | Kursor opcjonalny, zbiorcze salda, stronicowanie wyszukiwania | `test_hr_dashboard.py` i próba 30 tys. wniosków PostgreSQL zaliczone, pomiar poniżej | Tryb bez limitu pozostał dla zgodności. Monitorować czas i pamięć pod obciążeniem | Pomiar wykonany. G4 tak |
| G2-R06 · zasoby i zawartość PDF | Strumień 6 MiB, plik 5 MiB, kwoty per wniosek pod blokadą, walidacja nazwy i zawartości | `test_attachment_recovery.py` oraz wariant quota w PostgreSQL zaliczone. Ostatnie miejsce zajmuje tylko jedna transakcja | Brak globalnej kwoty i pełnego skanowania. Monitorować dysk, ustalić retencję i dopuszczalne dane | Ograniczono. G4 tak |
| G2-R07 · nadmiarowe prawa bazy i brak dowodu restore | Rozdział właściciela i aplikacji, osobne bazy, kontrola migracji i smoke po odtworzeniu | Lokalnie `alembic check` i migracje zaliczone. Bazowy CI 49362694044 zaliczył izolowany smoke | Uprawnienia i kompletność realnej kopii wymagają próby na osobnej VM | Test izolowany zaliczony. G4 tak |
| G2-R08 · izolacja, sekrety i dostęp administracyjny | Wewnętrzne sieci DB, ograniczenie capabilities, UID, odczyt sekretów per usługa | Trzy warianty Compose zaliczyły IPAM. Bazowy CI zaliczył bootstrap i ponowienie Remote Demo | Zweryfikować efektywne ACL, CA, routing, egress, dostęp do administracji i autostart | Otwarty odbiór operatora. G4 tak |
| G2-R09 · zmienne reguły i częściowa publikacja | SHA akcji, digesty baz, lock npm, dodatkowe reguły z sumami, manifest po sprawdzeniu kompletu | 6 reguł na 56 plikach bez trafień. 5 prób manifestu zaliczonych, lokalny rejestr odrzucił niepełny zestaw i zachował poprzedni | Zmienne pozostają pakiety rejestru, bazy CVE i pakiety OS. Zarchiwizować manifest oraz SBOM i sprawdzić digesty ponownie | Kontrole dodane. G4 tak, rzeczywiste wydanie |
| G2-R10 · obciążenie i awarie IAM | Cache kluczy i współdzielone odświeżenie, limity czasu, introspekcja każdego tokenu | `test_token_verification.py` zaliczony. Przy ośmiu weryfikacjach tej samej generacji jedno odświeżenie i osiem introspekcji w symulacji | Kolejne błędy podpisu i wolny IAM obciążają usługę. Obserwować opóźnienie i 503 | Regresja zaliczona. G4 tak |
| G2-R11 · proces żyje mimo awarii zależności | Sonda wewnętrzna DB i kluczy OIDC przez TLS, publiczny health ograniczony do procesu | `test_token_verification.py` zaliczył brak tabel i niedostępność JWKS | Nie wykrywa wszystkich usterek logowania. Połączyć alarm gotowości z testem sesji | Regresja zaliczona. G4 tak |

## Polityka dokumentów

Na potrzeby demo przyjęto do pięciu plików i 15 MiB na jeden wniosek SICK w stanie PENDING. Zmienne `HR_PDF_MAX_FILES_PER_LEAVE` i `HR_PDF_MAX_MIB_PER_LEAVE` przyjmują dodatnie liczby całkowite. Zmiana dotyczy kolejnych zapisów. Zmniejszenie limitu nie usuwa dokumentów. Jedno żądanie przyjmuje jeden plik, bez dodatkowych pól. Przekroczenie liczby daje 409, przekroczenie rozmiaru 413. Przy niespójności wpisu z plikiem nowy zapis zostaje wstrzymany. Przy wysyłaniu wielu PDF każde żądanie ma oddzielny wynik.

Demo przyjmuje wyłącznie fikcyjne PDF. Kontrola sygnatury i znaczników treści ma ograniczony zakres. Nie uruchamiamy stałego ClamAV dla tego zestawu. Wymaga aktualizacji sygnatur, pamięci, monitorowania i obsługi awarii. Przed rozważeniem danych rzeczywistych właściciel musi ustalić cel i terminy przechowywania dokumentów oraz kopii, kontrolę dostępu, budżet dyskowy, szyfrowanie i procedurę incydentów. Należy ocenić lokalne skanowanie przed udostępnieniem, z izolacją i blokadą wydania do czasu wyniku. Nie wolno przesyłać plików do zewnętrznych skanerów.

Do czasu zatwierdzenia retencji nie ma automatycznego kasowania. Operator zapisuje datę, przyczynę izolacji, identyfikator sprawy i termin ponownego przeglądu. Przywraca dokument z zaufanej kopii po weryfikacji powiązania, integralności i praw, następnie powtarza audyt. Oddzielnie zachowano istniejącą korektę załącznika oczekującego wniosku przez uprawnionego użytkownika.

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
