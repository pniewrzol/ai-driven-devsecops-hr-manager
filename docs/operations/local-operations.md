# Uruchomienie i obsługa lokalnej aplikacji

Ten dokument dotyczy obecnego HR Leave Manager: **FastAPI + Keycloak + dwie bazy PostgreSQL + Caddy**. Używamy go do lokalnych testów na fikcyjnych danych. Dla osobnego wdrożenia zdalnego korzystamy z [instrukcji Remote Demo](../deployment/remote-demo.md).

## 1. Usługi i dostęp

W Compose działają `app`, `keycloak`, `db` (baza HR), `identity-db` (baza Keycloak) i `caddy`. Pliki PDF są w wolumenie `uploads`. Na komputerze porty publikuje tylko Caddy. Sieci baz danych mają ustawienie `internal: true`.

Portal: https://hr.localhost/portal  
Keycloak: https://hr.localhost/identity/admin/

Administrator `kc-admin` zarządza Keycloak w realmie `master`. Użytkownicy portalu są w realmie `hr`; sama obecność konta w Keycloak nie daje jeszcze dostępu do danych HR.

## 2. Kontrola działającego środowiska

Wykonujemy te polecenia w katalogu repozytorium i z nazwą **rzeczywiście używanego** projektu Compose:

```bash
export COMPOSE_PROJECT_NAME=hr-calendar-test
docker compose config --quiet
docker compose ps
docker compose exec app python -m alembic current
docker compose logs --tail=80 app
```

Oczekiwana rewizja migracji dla obecnego kalendarza to `20261213_08`. Jeśli baza ma inną wersję, najpierw ustalamy przyczynę, zamiast uruchamiać migrację na ślepo. Endpoint `/health` sprawdza działanie aplikacji, ale nie dowodzi poprawnego logowania ani dostępności obu baz.

## 3. Pierwsze uruchomienie

Zaczynamy od [instrukcji głównej](../../README.md). Jeżeli to nowa instalacja, skrypt `scripts/local-compose-up.sh` przygotowuje sekrety i lokalne HTTPS. Wymaga narzędzia `setfacl` (pakiet `acl`); nadaje UID 10001 (app i migracje) oraz UID 1000 (Keycloak) prawo odczytu jedynie wymaganych plików sekretów.

OpenAPI, Swagger i ReDoc są domyślnie wyłączone. Wyłącznie dla lokalnej pracy deweloperskiej można ustawić `HR_ENABLE_OPENAPI=true` w `.env` i odtworzyć kontener app. Warianty Demo i Remote Demo wymuszają wyłączenie.

Dopiero dla **nowej pustej bazy HR** tworzymy tabele jako właściciel bazy:

```bash
docker compose run --rm --no-deps \
  -v "$PWD/deploy/secrets/hr-db-owner-password:/run/secrets/migration_password:ro" \
  -e HR_DATABASE_USER=hr_owner \
  -e HR_DATABASE_PASSWORD_FILE=/run/secrets/migration_password \
  app alembic upgrade head
```

Nie wykonujemy tego automatycznie na już działającym środowisku testowym.

## 4. Konta i hasła

Hasła użytkowników należą do Keycloak. W bazie HR zapisujemy rolę, dane pracownika i powiązanie z identyfikatorem Keycloak (UUID). Dla nowego użytkownika najpierw zakładamy konto w realmie `hr`, a następnie wiążemy je z odpowiednim kontem HR — instrukcja jest w [opisie administracji](keycloak-hr-administration.md).

Hasła i sekrety są przechowywane lokalnie w plikach pod `deploy/secrets/`. Nie kopiujemy ich do czatu ani repozytorium. Zmiana pliku z hasłem PostgreSQL **nie zmienia** hasła istniejącej roli w bazie — te czynności trzeba skoordynować.

## 5. Kopie zapasowe

Ważne dane są w trzech miejscach: PostgreSQL HR, PostgreSQL Keycloak oraz wolumenie PDF. Wszystkie trzy elementy powinny pochodzić z tego samego punktu w czasie.

Przed kopią zatrzymujemy zapisy, zapisujemy wersje obrazów i konfiguracji, robimy `pg_dump` obu baz oraz archiwum `uploads`. Kopie przechowujemy poza maszyną, w miejscu chronionym hasłem lub szyfrowaniem. Sam wolumen Dockera nie jest kopią zapasową.

Odtwarzanie testujemy w **oddzielnym projekcie Compose i na nowych wolumenach**. Sprawdzamy logowanie, powiązania kont, role, rekordy wniosków i możliwość odczytania PDF. Nie przywracamy backupu bezpośrednio na działającą bazę.

Test izolowanego odtwarzania znajduje się w `scripts/ci-smoke.sh`. Nie zastępuje on pełnego planu backupu w prawdziwym środowisku. Osobną listę scenariuszy manualnych i dowodów zapisaliśmy w [planie testów](../testing/acceptance-test-plan.md).

## 6. Aktualizacja i diagnostyka

Przed aktualizacją sprawdzamy `git status`, migracje i posiadamy kopię ważnych danych. Sama zmiana kodu interfejsu nie wymaga resetowania bazy.

```bash
docker compose build app
docker compose up -d --no-deps app
docker compose ps
docker compose logs --tail=100 app
```

Gdy logowanie działa, ale portal odmawia dostępu, sprawdzamy aktywność konta HR i powiązanie z UUID w Keycloak. Gdy nie działają dane kadrowe, sprawdzamy bazę HR i uprawnienia `hr_app`. Nie usuwamy wolumenów w celu naprawienia błędu.

**Nie używamy `docker compose down -v` ani starych skryptów resetu SQLite/Auth na obecnej instalacji.**

## 7. Ograniczenia

Wykorzystujemy fikcyjne dane. Nie mamy potwierdzonego odtworzenia kopii rzeczywistej VM z backupu poza maszyną. Publiczny wariant Remote Demo ma osobną konfigurację sieci, TLS i blokady administracji IAM. Jego wyniki i ograniczenia są w [raporcie infrastruktury](../deployment/remote-infrastructure-security.md).
