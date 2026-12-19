# Jednopoleceniowe wdrożenie demonstracyjne GHCR (PR #40)

Ta procedura służy wyłącznie **lokalnemu, izolowanemu** pokazowi `hr.localhost`. Nie wystawia aplikacji w Internecie i nie nadaje się do przetwarzania prawdziwych danych kadrowych.

## Wymagania

- Debian 13 / Linux amd64, Docker Engine i Docker Compose v2
- `git`, `python3`, `openssl`, `acl` (`sudo apt install acl`)
- Porty 80 i 443 na 127.0.0.1 wolne albo używane przez **tę samą instalację** Caddy
- Obrazy w GHCR opublikowane po udanym CI na commit `main`
- Dostęp do GHCR: dla prywatnych pakietów wykonaj `docker login ghcr.io` z tokenem `read:packages`

## Nowa, pusta VM

```bash
git clone https://github.com/pniewrzol/ai-driven-devsecops-hr-manager.git
cd ai-driven-devsecops-hr-manager
git switch main
git pull --ff-only origin main
sudo apt install acl
bash scripts/deploy-demo.sh
```

Skrypt ustawia SHA bieżącego checkoutu jako **jednakowy tag czterech obrazów**:
`ghcr.io/pniewrzol/ai-driven-devsecops-hr-manager:<SHA>` oraz pakiety z końcówkami `-postgres`, `-keycloak`, `-caddy`. Nie buduje lokalnie obrazów. Zmiana SHA wymaga publikacji wszystkich czterech pakietów; brak któregoś przerywa start.

Skrypt:
1. Weryfikuje `.env`, Compose oraz lokalne mapowanie portów.
2. Tworzy wyłącznie brakujące pliki sekretów (nie umieszcza haseł w obrazie).
3. Nadaje przez ACL minimalny odczyt sekretów UID 10001 (app i migracje) oraz UID 1000 (Keycloak), bez `chmod 644`.
4. Pobiera obrazy, uruchamia Caddy i eksportuje certyfikat lokalnego CA.
5. Uruchamia obie bazy; gdy brak roli `hr_app`, tworzy ją. **Nie zmienia hasła już istniejącej roli.**
6. Uruchamia migrację Alembic tylko na pustym schemacie; przy nieznanej/nieaktualnej wersji zatrzymuje się.
7. Konfiguruje Keycloak, uruchamia aplikację, sprawdza połączenie z PostgreSQL.
8. Gdy baza HR i realm `hr` są puste, wywołuje `provision_demo.py --check` i `--apply`. Tworzy 19 kont, 18 pracowników, 96 wniosków, 30 PDF, limity i dni wolne.

Hasła: `deploy/secrets/demo-credentials.csv` (uprawnienia 0600). Portal: `https://hr.localhost/portal`. Zaufaj lokalnie certyfikatowi `deploy/local-ca/root.crt`; nie wyłączaj weryfikacji TLS.

## Istniejąca VM `devsecops-hr-manager`

W VM użyto nazwy projektu `ai-driven-devsecops-hr-manager` i istniejących wolumenów. **Nie zmieniaj nazwy projektu ani nie uruchamiaj `down -v`.** Nowy `compose.demo.yaml` używa tych samych nazw usług i wolumenów co standardowy Compose. Skrypt domyślnie przejmie nazwę projektu z nazwy katalogu repozytorium.

Najpierw wykonaj i zweryfikuj kopię baz oraz PDF, a następnie:

```bash
cd ~/projekty/ai-driven-devsecops-hr-manager
git pull --ff-only origin main
bash scripts/deploy-demo.sh
```

Jeżeli w istniejącej bazie jest schemat o niezgodnej wersji, skrypt odmówi migracji; jeśli istnieją konta niedemonstracyjne lub brak pliku haseł, odmówi importu. Gdy pełne dane demo (19 kont, 96 wniosków oraz lokalne hasła) są już obecne, **import jest pomijany**. Nie usuwaj istniejących wolumenów, aby rozwiązać błędy.

**Uwaga dotycząca hasła `hr_app`:** jeśli rola już istnieje i ma inne hasło niż plik sekretu, nie jest automatycznie rotowane. Wymaga ręcznej analizy przez operatora, zamiast niejawnej zmiany poświadczeń.

**Uwaga dotycząca częściowego importu:** po błędzie podczas tworzenia użytkowników Keycloak może istnieć częściowy stan. Skrypt nie powtarza importu automatycznie, nie kasuje kont i nie resetuje baz. Wymagana diagnostyka.

## Aktualizacja i restart

W repozytorium z działającym, już zainicjalizowanym demo:

Przy pierwszej aktualizacji do wersji z MFA przygotuj istniejące konta i zastosuj [procedurę migracji do MFA](../operations/keycloak-hr-administration.md#aktualizacja-istniejącego-realmu-do-mfa).

```bash
git pull --ff-only origin main
bash scripts/deploy-demo.sh
```

Wszystkie obrazy pobierane są na SHA checkoutu. Dotychczasowe wolumeny `db_data`, `keycloak_db_data`, `uploads`, `caddy_data` i `caddy_config` pozostają na miejscu. Dla zmian schematu wykraczających poza rewizję `20261127_04` wymagany jest osobny plan migracji i backup; skrypt nie zgaduje.

## Testy i ograniczenia

CI sprawdza poprawność skryptu Bash i rozwiązaną konfigurację Compose bez sekcji `build`. Dodatkowo istnieją testy aplikacji, bezpieczeństwa obrazów, pełnego wdrożenia kontenerowego i E2E logowania przez Keycloak. Po merge CI publikuje cztery zeskanowane obrazy, a nie przebudowuje je w jobie publikacji.

To nie jest funkcja automatycznego resetowania demo ani odzyskiwania backupu. Kopię obu baz i plików PDF należy wykonać i przetestować osobno. Publiczna domena i Cloudflare wymagają odrębnego, zabezpieczonego profilu wdrożenia.
