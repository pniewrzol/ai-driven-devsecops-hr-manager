# Kontrola łańcucha dostaw

## Zależności

requirements.txt zawiera wersje bezpośrednich i przechodnich zależności wykonawczych zweryfikowane w CI PR #47. requirements-dev.txt przypina dodatkowe pakiety testowe. Zakres: Python 3.12 na Linux; nie jest to lockfile z hashami artefaktów ani gwarancja identycznego obrazu bit po bicie. Aktualizacje grupujemy w PR, uruchamiamy testy oraz skany. Nie podnosimy FastAPI i OpenTelemetry niezależnie bez sprawdzenia kompatybilności.

CI rozwiązuje zależności, sprawdza je pip-audit, przekazuje listę do budowania i publikuje przetestowane obrazy bez ponownego budowania. Dependabot proponuje aktualizacje pip, npm i GitHub Actions; nie scala ich automatycznie. Przed akceptacją sprawdzamy zgodność wszystkich przypiętych wersji.

Audyt źródeł wykonuje `npm audit` dla głównego lockfile (w tym zależności testowych) i osobno dla dokładnej wersji vendored Keycloak JS odczytanej z jej metadanych. W drugim przypadku lockfile powstaje wyłącznie w tymczasowym katalogu audytu i jest zachowany w raporcie; instalacja nie wykonuje skryptów npm ani nie trafia do obrazu. Porównujemy bajty wszystkich vendored modułów JS z pakietem npm. Podatności HIGH/CRITICAL oraz błędy audytu lub niezgodność plików blokują CI. Aktualizację biblioteki vendored wykonujemy świadomie wraz z testami portalu, nie przez automatyczną podmianę plików.

## Publikacja

CI/CD - Build, Test & Publish wywołuje wielokrotnego użytku workflow przeglądarkowy. Na main publikacja wymaga powodzenia zarówno testów obrazów, jak i Browser E2E. E2E buduje własne środowisko z tego samego checkoutu; nie testuje bezpośrednio identycznego artefaktu GHCR. Publikacja nadal następuje wyłącznie po pushu na main.

Trivy skanuje bieżący checkout pod kątem sekretów oraz obrazy pod kątem podatności. Raporty CycloneDX SBOM (aplikacja, PostgreSQL, Keycloak, Caddy) są przechowywane jako artefakty CI przez 30 dni. SBOM opisuje skład obrazu, nie jest dowodem braku podatności ani podpisem obrazu.

## Ograniczenia

Skan checkoutu nie jest skanem całej historii Git. Nie dodajemy wyjątków dla rzeczywistych sekretów. W przypadku wykrycia sekretu usuwamy go z bieżącego kodu, unieważniamy go i oceniamy historię. Raporty mogą zawierać dane dotyczące wykrytych sekretów, dlatego nie publikujemy ich jako plików repozytorium.

Ochronę main konfigurujemy osobno w ustawieniach GitHub (wymagane sprawdzenia CI i PR). Podpisywanie obrazów oraz pełne przypięcie artefaktów kryptograficznymi hashami pozostają poza tym zakresem. Zielony CI nie zastępuje testów zespołowych ani odbioru wdrożenia.

## G2: organizacja workflow

Trzy workflow zachowują dotychczasowe nazwy plików i identyfikatory zadań. Główny CI zawiera zbiorcze zadanie Report - CI/CD Summary, które raportuje rzeczywiste wyniki i wymaga sukcesu bramek (w tym publikacji dla push na main). PostgreSQL i identity-db są nadal kontrolowane konfiguracyjnie, a identyczne ID obrazu jest skanowane tylko raz. Node.js 24 jest jawnie wybrany dla testów JS i portalu; npm ci korzysta z istniejącego lockfile. Checkout i setup-node przypięto do pełnych SHA. Przed włączeniem ochrony main wybierz aktualne nazwy wymaganych checks po pierwszym udanym przebiegu.

CI pobiera obraz rejestru testowego po digescie. Test w `tests/test_repository_hygiene.py` sprawdza przypięcie zewnętrznych akcji, baz Dockerfile, wersji Pythona i integralność wpisów npm. `pip check` potwierdza spójność zależności przed przekazaniem listy do audytu. Nadal zmieniają się pakiety systemowe instalowane przez apk, dane CVE i środowisko runnera.

## Zakres i odtwarzanie SAST

Semgrep 1.185.0 uruchamia dwie niezależne kontrole z flagami `--error --strict`. Pierwsza pobiera z semgrep/semgrep-rules sześć reguł JWT, TLS i JavaScript z rewizji `bcee624f7732fd29d7fea9a3256a4aa9d3a9bbe3`. Przed wykonaniem sprawdza [SHA-256 każdego pliku](../../.github/semgrep-rules.sha256). Druga nadal skanuje pełne, aktualizowane w rejestrze pakiety `p/security-audit` i `p/owasp-top-ten`. Nie da się utożsamiać tych pakietów z konkretnym drzewem publicznego repozytorium. Skrót listy ID pakietów identyfikuje nazwy, a treść reguł może się zmieniać.

Obie kontrole obejmują app, scripts/*.py, migracje, konfigurację MFA i create_account.py. Raporty JSON zawierają listy ścieżek i reguł. Przy aktualizacji przejrzeć zmianę treści i licencji u źródła, sprawdzić obie kontrole, zaktualizować w tym samym PR rewizję, sumy oraz dokumentację. Nie regenerować sum podczas budowania. Brak pliku, rozbieżność lub błąd skanera zatrzymują wydanie.

`security-audit.yml` działa ręcznie i według harmonogramu w poniedziałek o 03:23 UTC. Pełny przebieg buduje i skanuje bez publikacji. [Próba ręczna](https://github.com/pniewrzol/ai-driven-devsecops-hr-manager/actions/runs/49304651260) potwierdza wcześniejszą ścieżkę, sam harmonogram wymaga obserwacji. Główne CI wywołuje część źródłową i skanuje obrazy we własnym zadaniu. Trivy 0.76.2 sprawdza sekrety i podatności HIGH/CRITICAL z kodem błędu 1. Pozostają cztery SBOM CycloneDX.

## Komplet wydania

Zdarzenia PR mają `contents: read`, bez publikacji, podawania sekretów Remote QA i wyzwalacza pull_request_target. Tylko zadanie Publish dla push do main dostaje `packages: write`. Wymaga sukcesu obrazu, testów portalu, realnego IAM i [audytu interfejsu](../testing/g3-ui-ux-audit.md). Obraz zależy od testów aplikacji i kontroli źródeł. CI przenosi archiwum czterech lokalnych obrazów i ładuje je bez przebudowy.

Po wypchnięciu wszystkich tagów [weryfikator](../../scripts/verify_release.py) ponownie pobiera każdy tag z jednym pełnym SHA. Porównuje ID obrazu ze zweryfikowaną kopią i wymaga jednoznacznego digestu z właściwego repozytorium. Dopiero wtedy powstaje artefakt `release-<SHA>/release.json` na 90 dni z polami `schema`, `revision`, `ready` oraz `images`. Każdy z czterech wpisów app, postgres, keycloak, caddy zawiera `tag`, `image_id` oraz `digest_ref`. Przed wdrożeniem wymagane są też udane Publish i Summary oraz zgodność digestów w momencie pobierania. Manifest nie zastępuje podpisu. Przechowywać zatwierdzone zestawy poza czasową retencją artefaktów.

Publikacja OCI nie jest atomowa. W razie awarii mogą pozostać pojedyncze tagi. Nie używać ich ani nie nadpisywać poprzedniego stabilnego kompletu. Test PR uruchamia ten sam weryfikator na izolowanym rejestrze przed bootstrapem. `tests/test_release_manifest.py` pokrywa powodzenie oraz brak obrazu, błędne ID, niejednoznaczny i niepoprawny digest. Przy wycofaniu sprawdzić zgodność danych i poprzedniego zestawu według [planu G4](../deployment/g4-deployment-plan.md).

Remote QA wymaga ręcznego uruchomienia z main i środowiska `remote-qa`. Tryby zapisujące wymagają potwierdzenia. Przed G4 sprawdzić ochronę środowiska i gałęzi w ustawieniach GitHub. Nie umieszczać sekretów ani pełnych raportów zawierających dane w repozytorium.
