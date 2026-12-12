# Infrastruktura i bezpieczeństwo Remote Demo

**Aktualizacja 12 grudnia 2026 r. — na podstawie dokumentacji infrastruktury v1.3.1 | Dokumentacja publiczna**

## Cel i zakres

HR Manager jest demonstracyjną aplikacją obsługującą wnioski pracownicze. Wdrożenie wykorzystuje fikcyjne dane i nie stanowi deklaracji gotowości produkcyjnej. Adresy, domeny, dane administracyjne i szczegóły infrastruktury współdzielonej pominięto celowo.

Celem jest odseparowanie projektu od sieci administracyjnej i innych obciążeń, publikacja bez bezpośredniego wystawiania portów aplikacji, baz i administracji IAM oraz zachowanie możliwości niezależnego wyłączenia publikacji.

## Architektura

```mermaid
flowchart TD
    U["Przeglądarka"] -->|HTTPS| CF["Cloudflare Edge"]
    CF <-->|Szyfrowany tunel wychodzący| T
    subgraph CHR["MikroTik CHR — routing i firewall"]
        T["Cloudflared — strefa tunelu"] -->|HTTP| P["Caddy — strefa proxy"]
    end
    subgraph VM["Proxmox VE — VM Debian"]
        O["Caddy origin"] -->|HTTP| A["FastAPI / HR"]
        O -->|HTTP| K["Keycloak / OIDC"]
        A --> D[("PostgreSQL HR")]
        K --> I[("PostgreSQL IAM")]
    end
    P -->|HTTPS — CA i nazwa serwera| O
```

| Warstwa | Technologia | Funkcja |
| --- | --- | --- |
| Wirtualizacja | Proxmox VE / Debian | Izolowana VM |
| Sieć | MikroTik CHR | Stateful firewall i NAT |
| Publikacja | Cloudflare Tunnel | Tunel wychodzący |
| Proxy | Caddy × 2 | Routing, TLS i filtrowanie ścieżek |
| Tożsamość | Keycloak | OIDC |
| Dane | PostgreSQL × 2 | Rozdzielenie danych HR i IAM |
| Pakowanie | Docker Compose / GHCR | Powtarzalne wdrożenie i healthchecki |

## Segmentacja i zarządzanie

Według raportu operatora v1.3.1 CHR działa na RouterOS 7.25.3. Strefy projektów, DMZ i PROXY są rozdzielone na L3; VM mają rezerwacje DHCP. Router nadrzędny zapewnia routing dla zaufanego LAN/VPN; DHCP Option 121 dostarcza trasy, nie uprawnienia.

| Mechanizm | Realizacja opisana przez operatora |
|---|---|
| INPUT | Blokada DMZ/PROXY do routera, established/related, DHCP, administracja i diagnostyka, końcowy drop |
| FORWARD | Antyspoofing źródła, blokady publikacji przed established/related, wyjątki administracyjne i aplikacyjne, izolacja prywatnych sieci, końcowy drop |
| NAT | Maskarada projektów i cloudflared tylko do WAN; brak publicznego dst-nat |
| Hardening | Wyłączone zbędne usługi, domyślny admin, MAC discovery, Fast Path/FastTrack i IPv6 na CHR; trzy blokady IPv6; strict rp-filter; NTP |
| Zarządzanie | SSH/WinBox z zaufanych zakresów; VM SSH 22 i Portainer 9443 |
| Granice | IPv4 OUTPUT routera bez restrykcyjnej polityki; zaufane zakresy obejmują całe wskazane podsieci |

DMZ → PROXY TCP 8080, PROXY → HR TCP 443 z weryfikacją CA, LAN/VPN → HR TCP 22/9443/443 i ICMP. HR → WAN do Internetu, prywatne zakresy blokowane; inne projekty → HR bez nowych połączeń. Portainer to osobna usługa administracyjna (publikowane 9443 i 8000, CHR dopuszcza 9443 według raportu). Nie jest składnikiem stosu HR. Reguły nie zostały ponownie zweryfikowane bezpośrednio na routerze.

## Wdrożenie kontenerowe

Remote Demo korzysta z obrazów GHCR oznaczonych SHA commitu. Tag ułatwia odtworzenie wersji, ale nie jest równoważny przypięciu digestu.

| Usługa | Porty wewnętrzne TCP | Stan podczas odbioru |
| --- | --- | --- |
| app | 8080 | healthy |
| keycloak | 8080, 8443, 9000 (deklaracje obrazu) | healthy |
| db | 5432 | healthy |
| identity-db | 5432 | healthy |
| caddy | 443, 8443 | running |

Origin ma dwa listenery: pierwszy mapowany na loopback hosta dla bootstrapu i dostępu technicznego; drugi na interfejs sieci projektu, z dostępem routowanym ograniczonym polityką CHR do dedykowanego proxy. Porty aplikacji, Keycloak i baz nie są publikowane bezpośrednio na hoście.

Sieci database i identity_database są internal: true. Aplikacja jest read-only, cap_drop ALL, no-new-privileges; dane uploads i obie bazy w nazwanych wolumenach; Caddy utrzymuje caddy_data i caddy_config. Statyczny adres Caddy jest zarazem jedynym zaufanym adresem proxy Keycloak. Alias publicznej domeny obsługuje wewnętrzny prywatny listener.

## Incydent IPAM (11 grudnia)

Po restarcie VM Keycloak otrzymał statyczny adres przewidziany dla Caddy, gdy pula dynamiczna obejmowała cały subnet. Caddy zakończył się Exited (128), Address already in use. Doraźnie operator zatrzymał Keycloak, uruchomił Caddy i ponownie Keycloak. Nie była to awaria certyfikatu lub portu hosta. CI #187 (2821d99) potwierdził drugi problem: pula dynamiczna nie należała do podsieci Remote Demo. Publikacja GHCR została pominięta.

Zmiana proponowana w tym PR rozdziela statyczny adres proxy od puli dynamicznej we wszystkich trzech wariantach Compose, ujednolica szablony .env i dodaje walidator oraz test startu dynamicznych usług przed Caddy. Nie rozszerzamy zaufania Keycloak na całą podsieć. Migracja istniejącej sieci wymaga kontrolowanego down bez -v i ponownego up, z zachowaniem nazwanych wolumenów. Wynik CI poprawki i autostart po restarcie rzeczywistej VM wymagają potwierdzenia. [Procedura migracji](remote-demo.md#migracja-ipam).

## Kontrola dostępu i TLS

| Odcinek | Mechanizm | Ograniczenie |
| --- | --- | --- |
| Klient – Cloudflare | HTTPS, publiczny certyfikat | Zaufanie do dostawcy edge |
| Cloudflare – łącznik | Szyfrowany tunel | Token przechowywany lokalnie |
| Łącznik – centralny Caddy | HTTP w wydzielonej sieci | Brak TLS; wniosek z listenera i testu, brak osobnego zrzutu trasy |
| Centralny Caddy – origin | HTTPS, prywatne CA i weryfikacja nazwy | Wymaga prawidłowego CA |
| Origin – aplikacja i IAM | HTTP w sieciach Docker | Brak TLS |

Nie jest to szyfrowanie end-to-end. Weryfikacji TLS origin nie wyłączamy. Do proxy przekazujemy publiczny certyfikat CA, nigdy klucz prywatny.

Przykład zasady konfiguracji (wartości umowne):

```caddyfile
transport http {
    tls_server_name hr.example.invalid
    tls_trust_pool file /etc/caddy/origin-ca.crt
}
```

Centralne proxy blokuje administrację IAM i realm master. Origin dopuszcza wybrane ścieżki OIDC realmu aplikacyjnego, login-actions, discovery i zasoby statyczne, a pozostałe ścieżki /identity* zwracają 403. Autoryzacja HR jest osobnym mechanizmem; odpowiedź health nie potwierdza wszystkich ról.

## Testy odbiorowe

Wyniki udokumentowane w raporcie infrastruktury z 4 grudnia 2026 r. (nie są nowym niezależnym audytem).

| Test | Oczekiwano | Wynik |
| --- | --- | --- |
| HTTPS /health | 200 | 200 / status ok |
| Publiczna administracja IAM | 403 | 403 |
| Discovery realmu master | 403 | 403 |
| Discovery realmu aplikacyjnego | 200 | 200 |
| Internet i DNS z VM | Dostęp | PASS |
| Bezpośredni dostęp do innych stref i LAN | Blokada | PASS dla badanych ścieżek |
| Niezależne sterowanie publikacją | ON/OFF | PASS — deklaracja administratora |
| Kontenery | Uruchomione i zdrowe | 5 running / 4 healthy |

Testy negatywne obejmowały ICMP i wybrane połączenia TCP. Liczniki firewalla były zgodne z blokowaniem ruchu. Nie jest to dowód izolacji wszystkich ścieżek ani pełny skan podatności.

### Minimalny retest

Podstaw rzeczywistą domenę w miejsce przykładowej.

```bash
docker compose -f compose.remote-demo.yaml ps
curl -fsS https://hr.example.invalid/health
curl -sS -o /dev/null -w "%{http_code}\n" \
  https://hr.example.invalid/identity/admin/
```

Po aktualizacji sprawdź również discovery obu realmów, logowanie i wylogowanie oraz izolację sieci. Nie publikuj plików .env, sekretów ani pełnych eksportów konfiguracji.

## Odbiór uzupełniający i CI

Raport v1.3.1 potwierdza testy LAN/VPN → HR (22, 9443, ICMP) z 11 grudnia oraz doraźne odzyskanie po konflikcie IPAM. Nie potwierdza trwałego autostartu po migracji. Operator odczytał 11–12 grudnia tag a8e4c85; nie należy mylić tego stanu VM z nowszym kodem main. PR #54 dodał 11 scenariuszy portal-e2e (symulowany IAM) i osobny ręczny Remote QA. CI #182 zaliczył bramki PR #54; CI #187 nie opublikował obrazów. Po zatwierdzeniu poprawki należy ponownie wykonać Remote Smoke/Full, sprawdzić TLS, RBAC i restart VM. [Remote QA](../testing/remote-qa.md).

## Kopie i odtwarzanie

Operator potwierdził backupy i eksporty infrastruktury (v1.3.1). Kopia CHR powinna obejmować zaszyfrowany backup, eksport tekstowy oraz pełny backup VM z dodatkowym dyskiem SATA. Eksport RouterOS nie zawiera danych kontenerów, certyfikatów ani plików konfiguracji. Kopia HR obejmuje obie bazy, globalne role PostgreSQL, uploads, Caddy CA i konfigurację, sekrety i wersje obrazów. Wykonać w oknie bez zapisów, szyfrować i przechowywać poza hostem. Odtworzenie w izolowanym środowisku wymaga testów schematu, powiązań IAM, uprawnień plików, zaufania CA i blokad tras; nie uruchamiać sklonowanego tunelu ani identycznego IP równolegle. Test restore nie został udokumentowany.

## Utrzymanie i ograniczenia

Zmiany wykonujemy w kontrolowanym oknie, z kopią konfiguracji i możliwością wycofania. Przed zmianami sprawdzamy tunel, certyfikat origin, kontenery oraz logi.

| Ryzyko lub ograniczenie | Kierunek rozwoju |
| --- | --- |
| Nieszyfrowany odcinek lokalny | HTTPS z walidacją CA |
| Wspólna infrastruktura publikacji | Dedykowane proxy lub oddzielna domena zaufania |
| Brak pełnego audytu aplikacyjnego | Testy RBAC, sesji, zależności i skan podatności |
| Dodatkowe usługi hosta | Host firewall i ograniczenie portów administracyjnych |
| Brak dowodu odtworzenia kopii | Test DR w izolowanym środowisku |
| Cache i WAF niezweryfikowane kompleksowo | Bypass dla danych wrażliwych i kontrolowany rate limiting |

## Powiązane materiały

- [Instrukcja Remote Demo](remote-demo.md)
- [Model zagrożeń](../security/keycloak-threat-model.md)
- [Cloudflare — parametry origin](https://developers.cloudflare.com/tunnel/reference/origin-parameters/)
- [Cloudflare — firewall tunelu](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/tunnel-with-firewall/)
- [Docker — filtrowanie pakietów](https://docs.docker.com/engine/network/packet-filtering-firewalls/)
