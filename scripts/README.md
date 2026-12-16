# Skrypty projektu

Skrypty z tego katalogu obsługują lokalne środowisko i warianty GHCR HR Leave Manager. Wykonujemy je z katalogu głównego repozytorium i tylko w odpowiednim środowisku testowym.

| Narzędzie | Zastosowanie |
| --- | --- |
| `local-compose-up.sh` | Uruchomienie lokalnego Compose |
| `deploy-demo.sh` | Pierwsza instalacja lokalnego demo GHCR i kontrolowane ponowienie |
| `deploy-remote-demo.sh` | Pierwsza instalacja Remote Demo GHCR; nie jest ogólnym aktualizatorem |
| `verify_release.py` | Kontrola obrazów pobranych z rejestru względem lokalnie zweryfikowanego kompletu w CI. [Manifest wydania](../docs/security/ci-supply-chain.md) |
| `ci-remote-demo.sh` | Izolowany test wdrożenia zdalnego w CI |
| `create-local-secrets.sh` | Utworzenie brakujących lokalnych sekretów |
| `configure-keycloak-client.sh` | Konfiguracja klienta API i MFA w Keycloak. Aktualizację istniejącego realmu opisuje [instrukcja administracji](../docs/operations/keycloak-hr-administration.md#aktualizacja-istniejącego-realmu-do-mfa). |
| `provision_demo.py` | Fikcyjne konta i dane **wyłącznie w nowym, odizolowanym środowisku** |
| `seed_hr_postgres_demo.py`, `demo_people.py`, `demo_sick_pdf.py` | Pomocnicze składniki generatora |
| `ci-smoke.sh`, `ci-smoke.compose.yaml` | Izolowany test kontenerowy GitHub Actions |
| `migrate_sqlite_to_postgres.py` | Jednorazowy importer historycznych danych SQLite; niepotrzebny do nowej instalacji |
| `upgrade_demo_sick_attachments.py` | Jednorazowa wymiana rozpoznanych fikcyjnych PDF-ów z wcześniejszego generatora |

**Nie uruchamiaj** skryptów importu ani podmiany na działającej bazie bez sprawdzenia warunków, wykonania kopii zapasowej i zapoznania się z ich trybem testowym. W szczególności nie używaj `docker compose down -v`.

Aktualizacja istniejącej instalacji GHCR: [Remote Demo](../docs/deployment/remote-demo.md#aktualizacja-i-wycofanie) lub [Local Demo GHCR](../docs/deployment/ghcr-demo.md).

Instrukcje bieżącego środowiska są w [dokumentacji operatora](../docs/operations/local-operations.md), a wymagania dotyczące danych demonstracyjnych w [instrukcji generatora](../docs/operations/keycloak-postgres-demo.md). Archiwalny generator SQLite jest w [materiałach Fazy 1](../phases/legacy-tools/seed-demo-sqlite.py.txt).
