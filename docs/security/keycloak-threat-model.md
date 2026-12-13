# Model zagrożeń STRIDE — Local Demo i Remote Demo

**Zakres:** wersja z `main` (FastAPI, Keycloak, Caddy, dwie bazy PostgreSQL i wolumen PDF). Jest to przegląd architektury i kodu, nie wynik testu penetracyjnego ani deklaracja pełnego bezpieczeństwa. Historyczny model podatnego prototypu znajduje się w [Fazie 2](../../phases/phase-2-audit-deliverable/docs/security/threat-model.md).

## Przepływ danych

```mermaid
flowchart TD
    Browser[Przeglądarka / użytkownik] -->|HTTPS| Caddy[Caddy]
    Caddy -->|/portal i API| API[FastAPI]
    Caddy -->|/identity| KC[Keycloak]
    Browser -->|Bearer token w żądaniach API przez HTTPS| Caddy
    API -->|JWT: podpis i żądanie introspekcji przez Caddy| Caddy
    API -->|uprawnienia, wnioski, metadane| HR[(PostgreSQL HR)]
    API -->|PDF po kontroli dostępu| PDF[(Wolumen uploads)]
    KC -->|tożsamości i ustawienia| KDB[(PostgreSQL Keycloak)]
```

Występują granice zaufania: użytkownik/przeglądarka → reverse proxy; proxy → usługi; API → baza HR i pliki; Keycloak → osobna baza; aplikacja HR → Keycloak przez zweryfikowane HTTPS. Sama tożsamość w Keycloak nie przyznaje roli HR.

## Analiza STRIDE

| Zagrożenie | Przykład | Obecna kontrola | Co sprawdzamy |
| --- | --- | --- | --- |
| **S — Podszywanie się** | Fałszywy, odwołany lub słabo uwierzytelniony JWT | Podpis RS256, issuer/audience, introspekcja, wymagany poziom MFA i klient portalu, powiązanie UUID z aktywnym kontem HR | Token brakujący, błędny, wygasły, odwołany albo bez potwierdzenia MFA |
| **S — Przejęcie rejestracji MFA** | Osoba znająca stare hasło próbuje zarejestrować własne urządzenie lub zlecić reset | Niezależna weryfikacja właściciela, tymczasowe hasło, unieważnienie sesji i audyt operatora | Rejestracja i odzyskiwanie według [procedury Keycloak](../operations/keycloak-hr-administration.md#utrata-urządzenia) |
| **T — Modyfikacja** | Pracownik zmienia decyzję lub cudzy limit | Sprawdzanie ról i przełożonych w API, walidacja żądań, transakcje | Mutacje przez EMPLOYEE i obcego MANAGER |
| **R — Zaprzeczanie** | Trudność w ustaleniu autora decyzji | Istnieją konta i statusy, ale brak pełnego niezmiennego dziennika zdarzeń | Ograniczenie do odnotowania w raporcie |
| **I — Ujawnienie** | IDOR na wnioskach/PDF, nieuprawniony odczyt danych | Kontrole dostępu, pliki po wewnętrznych identyfikatorach, ograniczenie cache, oddzielne sieci baz | Wnioski i PDF innych użytkowników; brak portów DB na hoście |
| **D — Odmowa usługi** | Duże PDF, nadmiar zapytań lub awaria Keycloak | Limit 5 MiB PDF, ograniczenia kontenera, timeouty żądań do IdP | PDF powyżej limitu, niedostępność IdP, limity/rate limiting przed publikacją |
| **E — Podniesienie uprawnień** | Pracownik próbuje stworzyć ADMIN albo zatwierdzić własny wniosek | Rola HR na serwerze i `require_manager_of` | Próby modyfikacji kont, managera i statusu |

## Dodatkowe granice zaufania Remote Demo

Publiczny ruch przechodzi przez Cloudflare, szyfrowany tunel, centralny Caddy i origin Caddy na VM. Łącznik i proxy znajdują się w wydzielonych strefach; CHR ogranicza ruch między nimi oraz do projektu. Centralny Caddy weryfikuje prywatne CA i nazwę originu. Odcinek łącznik–proxy korzysta z HTTP, podobnie jak wewnętrzny ruch Caddy do aplikacji i IAM. Nie jest to TLS end-to-end.

| STRIDE | Dodatkowe zagrożenie | Kontrola / ryzyko pozostałe |
| --- | --- | --- |
| S | Podszycie się pod origin | Weryfikacja CA i nazwy; ochrona kluczy |
| T / I | Przechwycenie ruchu lokalnego lub zmiana routingu | Segmentacja CHR; brak TLS na odcinku łącznik–proxy |
| R | Brak powiązania zdarzeń w warstwach proxy i HR | Logi proxy nie zastępują dziennika decyzji HR |
| D | Awaria tunelu, proxy lub nadmiar żądań | Możliwość wyłączenia publikacji; limity i monitoring do dalszej weryfikacji |
| E | Publiczny dostęp do administracji IAM | Blokada w centralnym proxy i allowlista originu; prywatny listener tylko na loopback hosta |

Wyniki odbioru i ograniczenia testów: [infrastruktura Remote Demo](../deployment/remote-infrastructure-security.md). Nie potwierdzają one wszystkich możliwych ścieżek ataku.

## Ryzyka pozostałe

- Walidacja plików PDF jest podstawowa i nie stanowi skanowania AV/CDR.
- Brakuje pełnego dziennika audytowego decyzji i zmian uprawnień.
- Publiczne demo ma udokumentowane podstawowe testy HTTPS, discovery i izolacji. Kompleksowe testy nagłówków proxy, cache, ograniczania żądań i odporności na DoS pozostają otwarte.
- `/health` weryfikuje proces HTTP, **nie** dostępność baz i Keycloak; aktualnie nie ma `/ready`.
- Historyczne opisy sesji cookie/CSRF z Fazy 2 nie dotyczą obecnego API opartego o Bearer token.

## Dowody i ograniczenia

- Kod: `app/auth.py`, `app/access.py`, `app/routes/attachments.py`, `app/routes/leaves.py`, `deploy/Caddyfile`, `compose.yaml`.
- Testy automatyczne: `tests/test_token_verification.py`, `tests/test_security_phase2.py`, `tests/test_postgres_migration.py`.
- Test prawdziwego przepływu Keycloak/Chromium: `tests/keycloak-browser-smoke.sh` (osobne, tymczasowe środowisko; wynik należy odnotować dopiero po uruchomieniu).
- Listę testów akceptacyjnych i miejsca na wyniki zawiera [plan weryfikacji](../testing/acceptance-test-plan.md).
