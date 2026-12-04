# Infrastruktura i bezpieczeństwo Remote Demo

**Wersja 1.1 — 4 grudnia 2026 r. | Dokumentacja publiczna**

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
