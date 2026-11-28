# Propozycja przyszłego wdrożenia — Proxmox VM i Cloudflare

**Status: pomysł, nie wdrożenie.** Jest to wariant do rozważenia po zakończeniu testów lokalnych. Nie należy go nazywać wdrożeniem GCE ani potwierdzonym wdrożeniem chmurowym wymaganym przez prowadzącego.

## Planowana topologia

```mermaid
flowchart LR
    U[Użytkownik] -->|HTTPS| CF[Cloudflare]
    CF -->|Tunnel| Tunnel[cloudflared w VM]
    Tunnel -->|HTTPS z weryfikacją origin| Caddy[Caddy]
    Caddy --> App[FastAPI]
    Caddy --> KC[Keycloak]
    App --> HR[(PostgreSQL HR)]
    App --> PDF[(PDF uploads)]
    KC --> KDB[(PostgreSQL Keycloak)]
```

- VM na Proxmox jako odizolowany host kontenerów; nie wystawiać panelu Proxmox ani SSH do internetu.
- `cloudflared` utrzymuje połączenie wychodzące do Cloudflare. Nie wymaga otwierania portów przychodzących do domowej sieci dla tego tunelu.
- Jeden spójny publiczny hostname dla portalu i ścieżki `/identity/` w Keycloak; wymaga przeglądu `HR_DOMAIN`, issuer OIDC, konfiguracji Caddy, dozwolonych przekierowań i pełnych testów PKCE.
- **Zmiana hosta/issuer OIDC ma konsekwencje dla istniejących danych.** Konta HR przechowują `identity_issuer` i UUID; zmiana `https://hr.localhost/identity/realms/hr` na adres publiczny może przerwać logowanie do wcześniej powiązanych kont. Zaplanować kontrolowaną migrację powiązań i pełny backup, nie przepisywać rekordów w działającej bazie na ślepo.
- Nie wyłączać walidacji TLS między `cloudflared` i Caddy. Trzeba dostarczyć zaufany certyfikat dla połączenia origin lub jawnie zaprojektować właściwy mechanizm zaufania.
- Panel administratora Keycloak powinien mieć osobną kontrolę dostępu (VPN/Cloudflare Access/odrębny hostname). Obecna reguła `remote_ip private_ranges` w Caddy może wymagać zmian za tunelem — nie wolno zakładać, że prawidłowo rozróżni internetowego użytkownika od administratora.
- W przypadku zastosowania Cloudflare Access razem z Keycloak sprawdzić, czy polityki i przekierowania OIDC nie blokują przepływu logowania ani publicznych endpointów protokołu.
- Hasła i dane fikcyjne na etapie testów; potem backup obu PostgreSQL i PDF poza VM, aktualizacje, kontrola dostępu, logi, alerty, odtwarzanie i testy bezpieczeństwa.
- Wdrożenie publiczne poprzedzić osobną analizą ryzyka, testami konfiguracji DNS/TLS, origin headers, host-header, rate limiting, ochroną panelu administratora i izolacją VM.

## Decyzje do podjęcia

1. Czy prowadzący zaakceptuje usługę na prywatnym Proxmox udostępnioną przez Cloudflare Tunnel jako realizację warunku „chmura”? **Nie zakładać akceptacji** — VM w domu nie jest automatycznie chmurą publiczną.
2. Jaka domena testowa, czy Cloudflare Access ma chronić cały portal, czy tylko operatorów?
3. Jak odizolować VM od pozostałych sieci i gdzie przechowywać kopie zapasowe?
4. Czy wymagana jest osobna VM dla tunelu, monitoring i dodatkowa warstwa WAF?
5. Jak testować odtworzenie i wyłączenie tunelu bez utraty danych?

## Źródła do dalszej weryfikacji

- Cloudflare Tunnel: https://developers.cloudflare.com/tunnel/get-started/
- Routing: https://developers.cloudflare.com/tunnel/concepts/routing/
- Cloudflare Access dla aplikacji self-hosted: https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/self-hosted-public-app/

Na tym etapie nie modyfikujemy Compose ani ustawień DNS, Proxmox i Cloudflare.
