# Dane demonstracyjne Keycloak i PostgreSQL

Na potrzeby zaliczenia przygotowaliśmy generator fikcyjnych danych. **Nie uruchamiamy go na działającej bazie ani na prawdziwych danych.** Obecna architektura korzysta z Keycloak i dwóch baz PostgreSQL.

## Jakie dane tworzy generator

- 19 kont: administrator, 3 managerów i 15 pracowników.
- 18 pracowników powiązanych z kontami (bez konta administratora technicznego HR).
- 81 wniosków: 33 oczekujące, 33 zatwierdzone i 15 odrzuconych.
- 30 przykładowych PDF.

Generator tworzy użytkowników w realmie Keycloak `hr` i przypisuje ich UUID do kont HR. Nie zmienia konta technicznego `kc-admin` w realmie `master`.

## Kiedy można go uruchomić

Tylko w **nowym, odizolowanym środowisku testowym** z pustą bazą HR, pustym realm `hr` i pustym katalogiem PDF. Skrypt ma kontrolę wstępną i powinien odmówić działania na niepustych danych.

Najpierw uruchamiamy infrastrukturę i wykonujemy migracje dla pustej bazy zgodnie z [instrukcją operatora](local-operations.md). Polecenia uruchamiamy **z katalogu głównego repozytorium**, po sprawdzeniu, że jest to osobny projekt testowy. Skrypt wymaga nazwy `hr-calendar-test`. Potem:

```bash
export COMPOSE_PROJECT_NAME=hr-calendar-test
python scripts/provision_demo.py --check
```

Dopiero po potwierdzeniu, że kontrola się powiodła i dane są jednorazowe:

```bash
python scripts/provision_demo.py --apply
```

**Uwaga:** przy nieudanym lub przerwanym tworzeniu kont nie uruchamiamy `--apply` ponownie bez sprawdzenia stanu Keycloak i bazy HR. Nie wykonujemy tego na istniejącym `hr-calendar-test`, jeżeli zawiera już konta.

## Hasła demonstracyjne

Każde konto dostaje osobne losowe hasło. Hasła trafiają do **lokalnego** pliku `deploy/secrets/demo-credentials.csv`, z ograniczonym dostępem. Plik nie należy do Git i nie powinien być udostępniany ani wklejany do rozmów.

Przykładowe loginy: `admin`, `manager.it`, `anna.kowalska`. Hasła odczytujemy wyłącznie lokalnie. Portal: https://hr.localhost/portal.

## Sprawdzenie wyniku

Po utworzeniu kont sprawdzamy liczby rekordów, logowanie każdej roli oraz dostęp do kalendarza i PDF. Dla przygotowanego zestawu oczekujemy:

| Tabela | Liczba |
| --- | ---: |
| `accounts` | 19 |
| `employees` | 18 |
| `leave_requests` | 81 |
| `attachments` | 30 |

Generator nie jest mechanizmem migracji produkcyjnej ani naprawiania danych. Nie uruchamiamy starych skryptów resetu SQLite/Auth i nie stosujemy `docker compose down -v`.
