# Remote Demo — HR Manager

Wariant demonstracyjny z fikcyjnymi danymi. Nie jest konfiguracją produkcyjną. Local Demo pozostaje bez zmian.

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

Skopiuj publiczny certyfikat CA (NIE klucz prywatny) z `deploy/local-ca/root.crt` na CHR bezpiecznym kanałem, sprawdź jego odcisk SHA-256 i zamontuj jako `/etc/caddy/hr-origin-ca.crt` w kontenerze centralnego Caddy. Dodaj blok z `deploy/Caddyfile.chr.example` do jego konfiguracji; zweryfikuj Caddyfile i przeładuj Caddy. Nie stosuj tls_insecure_skip_verify ani Cloudflare noTLSVerify.

W Cloudflare Zero Trust dodaj Published application route dla hr-manager.pn-it-services.eu, typ HTTP, URL caddy:8080 (nazwa kontenera lub rzeczywisty adres centralnego Caddy w sieci dostępnej dla cloudflared), HTTP Host Header hr-manager.pn-it-services.eu. Połączenie HTTP dotyczy tylko odizolowanego odcinka cloudflared–Caddy; TLS do VM jest weryfikowany przez Caddy. Nie publikuj portu 8080 centralnego Caddy do Internetu. Nazwa kontenera i adres CHR zależą od istniejącej konfiguracji RouterOS.

## Firewall

Na CHR dopuść wyłącznie połączenia TCP z rzeczywistego adresu źródłowego centralnego Caddy do 10.77.30.10:443, przed regułą blokującą ruch między projektami. Jeśli Caddy jest kontenerem, sprawdź jego adres i routing/NAT; ruch może przechodzić przez forward, a ruch samego routera przez output. Nie otwieraj całej sieci kontenerów ani WAN, nie dodawaj dst-nat z Internetu. Na VM/Docker ogranicz wejście na publikowany port 443 do źródła CHR (reguła przed akceptacją Docker w DOCKER-USER dla backendu iptables lub równoważny filtr dla nftables). Zweryfikuj z innego projektu, że port jest niedostępny. Konkretne reguły i kolejność wymagają sprawdzenia aktualnej konfiguracji CHR i Debiana.

## Weryfikacja

```bash
docker compose -p hr-manager-remote-demo -f compose.remote-demo.yaml ps
curl --cacert deploy/local-ca/root.crt --resolve hr-manager.pn-it-services.eu:443:10.77.30.10 https://hr-manager.pn-it-services.eu/identity/realms/hr/.well-known/openid-configuration
```

Publiczny portal: https://hr-manager.pn-it-services.eu/portal. Sprawdź logowanie, odświeżanie, wylogowanie i dostęp do PDF. Publiczne /identity/admin/ oraz /identity/realms/master/ muszą zwracać 403. Administracja Keycloak tylko przez lokalny dostęp operatora (np. SSH i narzędzia kcadm w kontenerze); nie wystawiaj panelu administracyjnego w tunelu. CI sprawdza czystą instalację, ponowienie, issuer, blokady oraz centralny Caddy z rzeczywistą weryfikacją CA; nie zastępuje testu na fizycznym CHR i Cloudflare.

Wyłącz trasę tunelu, gdy demo nie jest potrzebne. Nie importuj rzeczywistych danych osobowych.
