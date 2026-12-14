# Kontrola łańcucha dostaw

## Zależności

requirements.txt zawiera wersje bezpośrednich i przechodnich zależności wykonawczych zweryfikowane w CI PR #47. requirements-dev.txt przypina dodatkowe pakiety testowe. Zakres: Python 3.12 na Linux; nie jest to lockfile z hashami artefaktów ani gwarancja identycznego obrazu bit po bicie. Aktualizacje grupujemy w PR, uruchamiamy testy oraz skany. Nie podnosimy FastAPI i OpenTelemetry niezależnie bez sprawdzenia kompatybilności.

CI rozwiązuje zależności, sprawdza je pip-audit, przekazuje listę do budowania i publikuje przetestowane obrazy bez ponownego budowania. Dependabot proponuje aktualizacje pip i GitHub Actions; nie scala ich automatycznie. Przed akceptacją sprawdzamy zgodność wszystkich przypiętych wersji.

## Publikacja

CI/CD - Build, Test & Publish wywołuje wielokrotnego użytku workflow przeglądarkowy. Na main publikacja wymaga powodzenia zarówno testów obrazów, jak i Browser E2E. E2E buduje własne środowisko z tego samego checkoutu; nie testuje bezpośrednio identycznego artefaktu GHCR. Publikacja nadal następuje wyłącznie po pushu na main.

Trivy skanuje bieżący checkout pod kątem sekretów oraz obrazy pod kątem podatności. Raporty CycloneDX SBOM (aplikacja, PostgreSQL, Keycloak, Caddy) są przechowywane jako artefakty CI przez 30 dni. SBOM opisuje skład obrazu, nie jest dowodem braku podatności ani podpisem obrazu.

## Ograniczenia

Skan checkoutu nie jest skanem całej historii Git. Nie dodajemy wyjątków dla rzeczywistych sekretów. W przypadku wykrycia sekretu usuwamy go z bieżącego kodu, unieważniamy go i oceniamy historię. Raporty mogą zawierać dane dotyczące wykrytych sekretów, dlatego nie publikujemy ich jako plików repozytorium.

Ochronę main konfigurujemy osobno w ustawieniach GitHub (wymagane sprawdzenia CI i PR). Podpisywanie obrazów oraz pełne przypięcie artefaktów kryptograficznymi hashami pozostają poza tym zakresem. Zielony CI nie zastępuje testów zespołowych ani odbioru wdrożenia.

## G2: organizacja workflow

Trzy workflow zachowują dotychczasowe nazwy plików i identyfikatory zadań. Główny CI zawiera zbiorcze zadanie Report - CI/CD Summary, które raportuje rzeczywiste wyniki i wymaga sukcesu bramek (w tym publikacji dla push na main). PostgreSQL i identity-db są nadal kontrolowane konfiguracyjnie, a identyczne ID obrazu jest skanowane tylko raz. Node.js 24 jest jawnie wybrany dla testów JS i portalu; npm ci korzysta z istniejącego lockfile. Checkout i setup-node przypięto do pełnych SHA. Przed włączeniem ochrony main wybierz aktualne nazwy wymaganych checks po pierwszym udanym przebiegu.

CI pobiera lokalny obraz `registry:2` po digescie. `npm ci` sprawdza wersję i sumę kontrolną axe-core z `package-lock.json`. Reguły Semgrep nadal pobieramy dynamicznie. Publikacja czterech obrazów nie jest atomowa. Przed wdrożeniem sprawdź obecność całego zestawu SHA. Do odbioru G2 pozostała weryfikacja przebiegu okresowego i zakresu SAST.

## G2.2: automated audit suite

`security-audit.yml` runs weekly (Monday 03:23 UTC) or manually, using the same source audit job and image scanning script as CI. It rebuilds and scans images without publication or deployment. Main CI calls the source-only variant and scans its own validated images once. The periodic audit is a rebuild of current source, not verification of the currently deployed image digest.

`ui-ux-audit.yml` is called by main CI and can run manually. It uses a disposable loopback SQLite server with mock IAM, four fictional roles, six viewports and two themes. Dashboard and a role-specific view yield up to 96 screenshots. Automated WCAG-tagged axe results, document overflow and page errors are recorded in `ui-ux-audit` (HTML, JSON, PNG). Findings are evidence for G3, not certification or automatic proof of visual quality; a blocked scenario fails CI. Real Keycloak and remote QA remain independent. Manual CI runs all isolated jobs without publishing. Remote QA still requires separately configured environment secrets.


## Dowody audytu G2

Semgrep 1.185.0 z zestawami p/security-audit i p/owasp-top-ten obejmuje aplikację, skrypty Python z głównego katalogu scripts, migracje, konfigurację MFA i create_account.py. Raport JSON przechowuje ścieżki zeskanowane przez silnik. Artefakt source-security-reports zawiera listę ID reguł i jej SHA256. Suma identyfikuje zestaw nazw. Treść reguły może zmienić się pod tym samym ID. Nie należy traktować tej sumy jako przypięcia treści reguł.

Po ostatnim pushu obrazu zadanie publikacji ponownie pobiera każdy z czterech tagów SHA i porównuje lokalne ID z obrazami z przekazanego archiwum. Podsumowanie podaje digesty z właściwych repozytoriów dopiero po weryfikacji całego zestawu. Przed wdrożeniem sprawdzić wynik Publish i Summary dla tego samego SHA oraz zgodność czterech digestów. Przy rozbieżności zatrzymać wdrożenie i pozostawić poprzedni komplet.

Pełny audyt security-audit.yml można powtórzyć przez workflow_dispatch. Używa tej samej ścieżki skanowania obrazów co harmonogram. Udany przebieg ręczny potwierdza wykonanie zadań, lecz nie potwierdza automatycznego wyzwolenia przez cron.
