# Demo Control Center
Narzędzie dla administratora **istniejącej demonstracji HR Managera** (VM 123). Nie jest portalem publicznym ani zamiennikiem CI/CD. Kod głównej aplikacji i obrazy pozostają bez zmian.

## Instalacja (Debian 13)
Z osobnego, sprawdzonego checkoutu gałęzi zawierającej panel (nie zmieniaj checkoutu produkcyjnego):
```bash
sudo bash tools/demo-control/install.sh /home/user/projekty/hr-manager-remote-demo
```
Instalator pobierze pakiety systemowe FastAPI, Uvicorn, Jinja2 i poprosi o nowe lokalne hasło (min. 16 znaków). Ponowne uruchomienie instalatora aktualizuje panel, zachowuje hasło oraz zatwierdzone digesty. Opcja `--reset-password` jawnie wymusza nowe hasło. Nie zatrzymuje kontenerów HR. Wymaga istniejącej lokalnej CA, pliku bootstrap-admin Keycloak oraz prywatnego manifestu QA z UUID. Nie zapisuje haseł QA ani TOTP. Kopia hasła bootstrap-admin jest tylko dla roota; po jego zmianie odśwież konfigurację instalatorem.

Na laptopie uruchom (podstaw adres VM dostępny przez SSH):
```bash
ssh -N -L 8090:127.0.0.1:8090 user@ADRES_VM
```
Otwórz http://127.0.0.1:8090. Nie publikuj portu przez Caddy/Cloudflare. Panel działa wyłącznie na lokalnym HTTP w tunelu SSH; ciasteczko sesji HttpOnly/SameSite Strict, bez flagi Secure ze względu na HTTP loopback. Hasło panelu nie jest hasłem HR.

## Operacje
- Pulpit: stan pięciu kontenerów, digest, HTTPS, readiness, audyt załączników.
- Użytkownicy: tylko 19 znanych tożsamości demonstracyjnych i 6 QA powiązanych UUID z HR. Włączanie/wyłączanie, wylogowanie; hasło tymczasowe dostępne jednorazowo tylko dla kont demo. Nie zmieniaj haseł/TOTP QA. Po zmianie hasła zapisz je w swoim menedżerze haseł.
- Tryb prezentacji: aktywuje cztery konta, wyłącza sześć QA i kończy ich sesje; reszta bez zmian. Tryb QA aktywuje tylko sześć QA. Nie uruchamiaj podczas testów GitHub. Panel nie odpytuje GitHuba automatycznie.
- Scenariusze: generują maksymalnie trzy jednoznacznie oznaczone wnioski DCC dla pracowników IT, do 90 dni w przyszłość, z przesunięciem na dzień roboczy. Podgląd, sprawdzanie kolizji, brak usuwania. Potwierdzenie podglądu jest związane z sesją, parametrami i limitem 5 minut. Wykonanie wymaga wyłączonych kont QA. Plan nie jest rezerwacją; właściwe wykonanie ponownie sprawdza stan. Ponowienie pomija zgodne istniejące znaczniki, zgłasza konflikt niezgodnych rekordów i pozwala dokończyć zatwierdzenie własnego oznaczonego wniosku pozostawionego w PENDING. Wnioski i decyzje tworzone przez istniejące funkcje biznesowe w kontenerze, jako konkretni fikcyjni aktorzy. Jest to narzędzie administratora demonstracji, nie normalna sesja użytkownika.
- QA: podaj numeryczny identyfikator runu lub pełny URL przebiegu Actions tego repozytorium, najpierw podgląd, wyłącz QA, potwierdź brak trwających testów. Odrzuca wyłącznie PENDING z dokładnym markerem danego runu i przypisanym managerem QA. Nie kasuje załączników, nie zmienia zatwierdzonych wniosków. Przebiegi mogą zostać częściowo wykonane: sprawdź stan każdego rekordu przed ponowieniem.
- Historia: ostatnie 100 wpisów operacji panelu, bez haseł/tokenów, z identyfikatorem operacji, wynikiem i czasem lokalnym w UI (UTC na dysku). Surowe logi usług nie są pokazywane w WWW, ponieważ mogą zawierać dane wrażliwe. Logi panelu: `sudo journalctl -u hr-demo-control -u 'hr-demo-broker@*'`. Audyt na dysku: `/var/lib/hr-demo-broker/audit.jsonl`.

## Granica uprawnień
WWW działa jako osobny użytkownik bez grupy docker, bez praw do admin secret, bez roota i bez sudo. Broker uruchamiany per połączenie przez gniazdo systemd (0660 root:hr-demo), z twardą listą operacji, weryfikacją środowiska, blokadą równoległych operacji i limitem żądania. Klient nie podaje komend, ścieżek, SQL ani URL. Broker odmawia pracy na obrazach innych niż pięć digestów w pliku root:root 0600 `/etc/hr-demo-control/approved.json`. Pierwsza instalacja importuje wyłącznie wcześniej zaakceptowaną konfigurację `approved-initial.json`; aktualizacja zachowuje plik. Broker korzysta ze zweryfikowanej lokalnej CA; nie wyłącza TLS. Domyślna zgodność wsteczna wykorzystuje istniejące konto bootstrap-admin; opcjonalny tryb klienta serwisowego opisano poniżej. Instalacja wymaga zaufanego checkoutu i uprawnień administracyjnych. Nie udostępniaj portu ani użytkownika systemowego innym osobom. Dostęp do socketu oznacza możliwość wykonania wszystkich operacji panelu.

## Aktualizacja zatwierdzonego wydania
Po niezależnym sprawdzeniu CI, manifestu oraz ID obrazów (G4 preflight), wdrożeniu i weryfikacji usług wykonaj jako root:
```bash
sudo python3 /opt/hr-demo-control/approve.py /ścieżka/release.json PEŁNY_SHA --confirm-verified-release
```
Dla aktualizacji mieszanej, np. tylko app i keycloak, dodaj `--services app keycloak`. Niepodane komponenty zachowują poprzednie zatwierdzone digesty. Aktualizacja postgres wymaga wskazania db oraz identity-db. Polecenie nie pobiera obrazów ani nie zmienia usług; weryfikuje manifest i porównuje referencje wszystkich pięciu działających kontenerów, a następnie atomowo zapisuje zaakceptowane wartości. Nie jest samodzielnym dowodem pochodzenia CI ani zamiennikiem preflight. Nigdy nie zatwierdzaj obrazów wyłącznie na podstawie stanu uruchomionych kontenerów.

## Opcjonalny klient IAM o ograniczonych uprawnieniach
W realmie hr administrator może utworzyć osobny poufny klient OIDC `hr-demo-control` z włączonym service account i wyłączonymi przepływami interaktywnymi. Nadaj tylko uprawnienia potrzebne do listowania użytkowników, sprawdzania poświadczeń, zmiany stanu, hasła i kończenia sesji znanych kont demo/QA. Nie nadawaj ról master admin ani realm-admin; sprawdź konfigurację delegowanych uprawnień użytkowników w używanej wersji Keycloak. Dopiero po sprawdzeniu skuteczności i ograniczenia dostępu do innych kont uruchom instalator z `--service-account` i wprowadź sekret klienta w interaktywnym prompt. Broker używa wtedy tokenu client_credentials realmu hr; sekret jest przechowywany tylko w pliku 0600. Aktualizacja panelu zachowuje ten tryb. Nie następuje automatyczna zmiana konfiguracji Keycloak. Ścieżka bootstrap pozostaje dla dotychczasowych instalacji, do czasu przetestowania delegacji na środowisku testowym.

## Testy i odbiór
```bash
cd tools/demo-control
python -m unittest discover -s tests -p "*_tests.py" -v
bash -n install.sh
bash -n uninstall.sh
```
Testy offline używają atrap brokera, nie zmieniają danych. Na VM po instalacji: otwórz panel przez SSH, sprawdź pulpit, audyt i listę kont. Dopiero po kontroli wykonaj podgląd scenariusza i wybranej operacji. Skontroluj efekty w HR Managerze. Nie uruchamiaj E2E podczas operacji.

## Usunięcie
```bash
sudo bash tools/demo-control/uninstall.sh
```
Usuwa tylko panel i jego prywatną konfigurację, zachowuje audyt. Nie usuwa żadnych danych HR, kont, kontenerów ani pakietów systemowych.
