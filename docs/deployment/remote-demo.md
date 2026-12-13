# Remote Demo — HR Manager

Wariant demonstracyjny z fikcyjnymi danymi. Nie jest konfiguracją produkcyjną. Local Demo pozostaje bez zmian.

Opis architektury i wyników odbioru: [infrastruktura i bezpieczeństwo](remote-infrastructure-security.md).

## Architektura

Przeglądarka → Cloudflare HTTPS → cloudflared na CHR → centralny Caddy (HTTP 8080 w prywatnej sieci kontenerów) → TLS z weryfikacją CA → VM 10.77.30.10:443 → Caddy projektu → HR / Keycloak. Publiczny issuer: https://hr-manager.pn-it-services.eu/identity/realms/hr.

Na VM działają dwa odrębne listenery projektu: 127.0.0.1:443 (bootstrap i wewnętrzny dostęp, mapowany do 443 kontenera) oraz 10.77.30.10:443 (publiczny origin, mapowany do 8443 kontenera). Publiczny listener przekazuje tylko wymagane ścieżki OIDC realmu hr, login-actions i zasoby Keycloak; pozostałe ścieżki identity otrzymują 403. Nie ufa prywatnemu adresowi źródłowemu jako dowodowi uprawnień operatora. Keycloak, FastAPI i PostgreSQL nie publikują własnych portów. Wewnętrzny DNS Docker kieruje nazwę publiczną do prywatnego listenera Caddy dla komunikacji aplikacji z Keycloak.

## Instalacja na Debianie

Upewnij się, że VM ma adres 10.77.30.10 i wolny port 443 na tym adresie i na loopback. Na tej samej VM nie uruchamiaj jednocześnie Local Demo (konflikt portu loopback). Zatrzymaj Local Demo przez `docker compose -f compose.demo.yaml stop` w jego katalogu, bez usuwania danych.

```bash
sudo apt install -y acl git python3 openssl curl
git clone https://github.com/pniewrzol/ai-driven-devsecops-hr-manager.git hr-manager-remote-demo
cd hr-manager-remote-demo
bash scripts/deploy-remote-demo.sh
```

Wymagany Docker Engine i Compose v2 oraz opublikowane obrazy GHCR dla SHA aktualnego checkoutu. Instalator tworzy osobny projekt Compose i własne sekrety, certyfikaty oraz fikcyjne dane. Nie migruje danych Local Demo. Nie zmieniaj domeny po utworzeniu realmu i powiązań kont. Ponowne uruchomienie nie nadpisuje danych; po ręcznych zmianach zestawu demonstracyjnego może odmówić dalszej operacji. Nie usuwaj wolumenów w celu naprawienia błędu.

`deploy/secrets/demo-credentials.csv` zawiera hasła demonstracyjne (0600). Przekazuj wyłącznie właściwym uczestnikom; nie publikuj pliku ani sekretów administratora.

## Centralny Caddy i Cloudflare

Skopiuj publiczny certyfikat CA (NIE klucz prywatny) z `deploy/local-ca/root.crt` na CHR bezpiecznym kanałem, sprawdź jego odcisk SHA-256 i zamontuj jako `/etc/caddy/hr-origin-ca.crt` w kontenerze centralnego Caddy. Dodaj blok z `deploy/Caddyfile.chr.example` do jego konfiguracji; zweryfikuj Caddyfile i przeładuj Caddy. Jeśli API administracyjne jest wyłączone, przeładuj przez kontrolowany restart kontenera w oknie serwisowym; sprawdź także pozostałe usługi obsługiwane przez proxy. Nie stosuj tls_insecure_skip_verify ani Cloudflare noTLSVerify.

W Cloudflare Zero Trust dodaj Published application route dla hr-manager.pn-it-services.eu, typ HTTP, URL caddy:8080 (nazwa kontenera lub rzeczywisty adres centralnego Caddy w sieci dostępnej dla cloudflared), HTTP Host Header hr-manager.pn-it-services.eu. Połączenie HTTP dotyczy tylko odizolowanego odcinka cloudflared–Caddy; TLS do VM jest weryfikowany przez Caddy. Nie publikuj portu 8080 centralnego Caddy do Internetu. Nazwa kontenera i adres CHR zależą od istniejącej konfiguracji RouterOS.

## Firewall

Na CHR dopuść ruch TCP z dedykowanego łącznika tunelu do centralnego Caddy na port 8080, przed blokadą prywatnych sieci. Następnie dopuść wyłącznie połączenia TCP z rzeczywistego adresu źródłowego centralnego Caddy do 10.77.30.10:443, przed regułą blokującą ruch między projektami. Jeśli Caddy jest kontenerem, sprawdź jego adres i routing/NAT; ruch może przechodzić przez forward, a ruch samego routera przez output. Nie otwieraj całej sieci kontenerów ani WAN, nie dodawaj dst-nat z Internetu. Na VM/Docker ogranicz wejście na publikowany port 443 do źródła CHR (reguła przed akceptacją Docker w DOCKER-USER dla backendu iptables lub równoważny filtr dla nftables). Zweryfikuj z innego projektu, że port jest niedostępny. Konkretne reguły i kolejność wymagają sprawdzenia aktualnej konfiguracji CHR i Debiana.

## Weryfikacja

```bash
docker compose -p hr-manager-remote-demo -f compose.remote-demo.yaml ps
curl --cacert deploy/local-ca/root.crt --resolve hr-manager.pn-it-services.eu:443:10.77.30.10 https://hr-manager.pn-it-services.eu/identity/realms/hr/.well-known/openid-configuration
```

Publiczny portal: https://hr-manager.pn-it-services.eu/portal. Sprawdź logowanie, odświeżanie, wylogowanie i dostęp do PDF. Publiczne /identity/admin/ oraz /identity/realms/master/ muszą zwracać 403. Administracja Keycloak tylko przez lokalny dostęp operatora (np. SSH i narzędzia kcadm w kontenerze); nie wystawiaj panelu administracyjnego w tunelu. CI sprawdza czystą instalację, ponowienie, issuer, blokady oraz centralny Caddy z rzeczywistą weryfikacją CA; nie zastępuje testu na fizycznym CHR i Cloudflare.

Wyłącz trasę tunelu, gdy demo nie jest potrzebne. Nie importuj rzeczywistych danych osobowych.

## Aktualizacja i wycofanie

Instalator służy do bootstrapu. Po zmianie danych demonstracyjnych może odmówić ponowienia. Aktualizację działającej instalacji wykonujemy bez ponownego importu i bez usuwania wolumenów.

Przed aktualizacją sprawdź zielony przebieg Phase 3 CI dla docelowego SHA na main, publikację GHCR i wyniki E2E. Zapisz wersje wszystkich uruchomionych obrazów, wykonaj spójną kopię obu baz, załączników, konfiguracji i sekretów. Zachowaj także wolumeny Caddy z kluczami CA (chronione jak sekrety). Snapshot VM w oknie bez zapisów może ułatwić rollback, ale nie zastępuje niezależnego backupu.

### Aktualizacja wyłącznie aplikacji

Przy pierwszym wdrożeniu wersji z MFA zaktualizuj Keycloak i aplikację w tym samym oknie serwisowym. Kolejność i przygotowanie kont opisuje [procedura migracji do MFA](../operations/keycloak-hr-administration.md#aktualizacja-istniejącego-realmu-do-mfa).

Poniższy przykład dotyczy zmian bez migracji i bez zmian pozostałych usług. Wymaga czystego checkoutu oraz działającej instalacji. Wpisz zatwierdzony pełny SHA zamiast przykładowego tekstu.

```bash
cd ~/projekty/hr-manager-remote-demo
git status
git fetch origin main
old_commit=$(git rev-parse HEAD)
umask 077
backup=$(mktemp -d "$HOME/hr-update.XXXXXX")
cp -p .env "$backup/env"
printf '%s\n' "$old_commit" > "$backup/commit"
sha256sum deploy/local-ca/root.crt > "$backup/ca.sha256"
unset HR_IMAGE_TAG COMPOSE_ENV_FILES COMPOSE_PROFILES
compose() { docker compose -p hr-manager-remote-demo -f compose.remote-demo.yaml "$@"; }
compose ps
compose images > "$backup/images.txt"
compose exec -T app python -m alembic current
# Zatrzymaj się, jeśli checkout nie jest czysty lub rewizja jest inna.
```

Po potwierdzeniu zgodności:

```bash
target=PELNY_ZATWIERDZONY_SHA
git switch --detach "$target" &&
HR_IMAGE_TAG="$target" compose config --quiet &&
HR_IMAGE_TAG="$target" compose pull app &&
sed -i "s/^HR_IMAGE_TAG=.*/HR_IMAGE_TAG=$target/" .env &&
compose up -d --no-deps --force-recreate app
```

W pliku .env musi już istnieć wpis HR_IMAGE_TAG. Pozostałe kontenery zachowują swoje faktyczne obrazy; następne ogólne compose up może je jednak zaktualizować do nowego wspólnego tagu. Dlatego zapisujemy ich rzeczywiste wersje. Pełną aktualizację stosu planujemy oddzielnie, sprawdzając zgodność PostgreSQL, Keycloak, Caddy i migracji.

```bash
compose ps
compose logs --tail=80 app
sha256sum -c "$backup/ca.sha256"
```

Powtórz testy originu, publicznego /health, logowania, wylogowania, PDF i blokad administracji. Przy problemie z wersją aplikacji bez migracji przywróć poprzedni checkout i plik .env w tej samej sesji:

```bash
git switch --detach "$(cat "$backup/commit")" &&
cp -p "$backup/env" .env &&
compose up -d --no-deps --force-recreate app
```

Jeżeli poprzedni obraz został usunięty z GHCR, potrzebna jest jego zachowana kopia. Po zmianach schematu nie stosujemy tego prostego rollbacku bez sprawdzenia kompatybilności i planu odtworzenia danych.

## Lokalna administracja Keycloak

Na samej VM prywatny listener jest dostępny na 127.0.0.1:443. Publiczny adres pozostaje zablokowany dla administracji. Zweryfikuj lokalny listener:

```bash
curl -I --noproxy '*' --cacert deploy/local-ca/root.crt \
  --resolve hr-manager.pn-it-services.eu:443:127.0.0.1 \
  https://hr-manager.pn-it-services.eu/identity/admin/
```

Dla lokalnej przeglądarki dodaj na VM wpis 127.0.0.1 hr-manager.pn-it-services.eu w /etc/hosts (usuń go po zakończeniu, jeśli chcesz ponownie testować publiczną trasę). Zainstaluj wyłącznie zweryfikowany własny publiczny certyfikat CA:

```bash
sudo install -m 0644 deploy/local-ca/root.crt \
  /usr/local/share/ca-certificates/hr-manager-origin-ca.crt
sudo update-ca-certificates
```

Jeśli Firefox nadal nie ufa CA, zaimportuj ten sam plik w ustawieniach prywatności, Certyfikaty → Organy certyfikacji. Nie wyłączaj HSTS ani sprawdzania TLS. Otwórz /identity/admin/ pod właściwą domeną. Nie publikuj panelu w tunelu. Dostęp CLI przez kcadm.sh w kontenerze jest alternatywą.

## Diagnostyka publikacji

- NXDOMAIN: sprawdź nazwę trasy i publiczny DNS, następnie lokalny resolver i cache.
- 502: sprawdź osobno origin na VM, centralny Caddy i połączenie z cloudflared; porównaj liczniki reguł CHR i logi.
- Unknown issuer: porównaj SHA256 certyfikatu CA źródła i kopii na proxy; nie wyłączaj TLS.
- Publiczne 403 dla administracji IAM: oczekiwane zachowanie.


## Migracja IPAM

Incydent z 11 grudnia 2026: dynamiczny Keycloak mógł zająć statyczny adres Caddy. CI #187 odrzucił zakres z Local Demo w podsieci Remote Demo. Poprawka wydziela pulę dynamiczną, pozostawia adres Caddy i KC_PROXY_TRUSTED_ADDRESSES bez zmian. Nie jest to migracja SQL. Nie uruchamiaj bootstrapu na zmodyfikowanych danych.

Przed migracją: potwierdź zielony CI na main i publikację czterech obrazów dla docelowego SHA. Wstrzymaj zapisy, zrób pełny spójny backup obu DB, uploads, Caddy, sekretów i konfiguracji; zapisz rzeczywiste tagi wszystkich kontenerów, nazwane wolumeny, checkout, .env i odcisk CA. Sprawdź, czy nie ma obcych kontenerów w sieci projektu. Ustal okno przerwy.

W istniejącym katalogu hr-manager-remote-demo po zatwierdzonym checkout:

```bash
unset HR_IMAGE_TAG HR_FRONTEND_SUBNET HR_FRONTEND_IP_RANGE HR_CADDY_IP COMPOSE_ENV_FILES COMPOSE_PROFILES
compose() { docker compose -p hr-manager-remote-demo -f compose.remote-demo.yaml "$@"; }
# Zachowaj poprzedni .env w prywatnym katalogu backupu.
# Dla istniejącej standardowej podsieci Remote Demo:
# HR_FRONTEND_SUBNET=172.30.1.0/24
# HR_CADDY_IP=172.30.1.2
# HR_FRONTEND_IP_RANGE=172.30.1.128/25
# Edytuj .env: jeden wpis każdego klucza, bez zmiany sekretów.
# Ustaw HR_IMAGE_TAG na zatwierdzony pełny SHA.
compose config --quiet
compose config --format json | python3 scripts/validate_frontend_ipam.py
compose pull
compose ps -a
# Po potwierdzeniu kopii i konfiguracji:
compose down
compose up -d --wait --wait-timeout 300
compose ps
docker network inspect hr-manager-remote-demo_frontend
```

Nigdy down -v. Nie usuwaj wolumenów ani nie regeneruj CA. Sprawdź IPAM, statyczny adres Caddy, dynamiczne adresy app/Keycloak, odcisk certyfikatu w wolumenie, obie bazy, portal oraz blokady IAM. Po planowanym restarcie VM powtórz sprawdzenie i Remote QA z zewnętrznego klienta. W razie błędu nie kasuj danych; przywróć poprzedni checkout i .env, odtwórz sieć bez -v oraz poprzednie obrazy (jeśli schemat zgodny). Jeśli wcześniejsze obrazy miały różne tagi, odtwórz każdy z zapisanej konfiguracji, nie zakładaj jednego wspólnego tagu. Stary IPAM może ponownie powodować konflikt — doraźnie start Caddy przed usługami dynamicznymi. Backup/restore wymagany przy niezgodności danych.
