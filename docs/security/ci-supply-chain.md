# Kontrola łańcucha dostaw

## Zależności

requirements.txt zawiera wersje bezpośrednich i przechodnich zależności wykonawczych zweryfikowane w CI PR #47. requirements-dev.txt przypina dodatkowe pakiety testowe. Zakres: Python 3.12 na Linux; nie jest to lockfile z hashami artefaktów ani gwarancja identycznego obrazu bit po bicie. Aktualizacje grupujemy w PR, uruchamiamy testy oraz skany. Nie podnosimy FastAPI i OpenTelemetry niezależnie bez sprawdzenia kompatybilności.

CI rozwiązuje zależności, sprawdza je pip-audit, przekazuje listę do budowania i publikuje przetestowane obrazy bez ponownego budowania. Dependabot proponuje aktualizacje pip i GitHub Actions; nie scala ich automatycznie. Przed akceptacją sprawdzamy zgodność wszystkich przypiętych wersji.

## Publikacja

Phase 3 CI wywołuje wielokrotnego użytku workflow przeglądarkowy. Na main publikacja wymaga powodzenia zarówno testów obrazów, jak i Browser E2E. E2E buduje własne środowisko z tego samego checkoutu; nie testuje bezpośrednio identycznego artefaktu GHCR. Publikacja nadal następuje wyłącznie po pushu na main.

Trivy skanuje bieżący checkout pod kątem sekretów oraz obrazy pod kątem podatności. Raporty CycloneDX SBOM (aplikacja, PostgreSQL, Keycloak, Caddy) są przechowywane jako artefakty CI przez 30 dni. SBOM opisuje skład obrazu, nie jest dowodem braku podatności ani podpisem obrazu.

## Ograniczenia

Skan checkoutu nie jest skanem całej historii Git. Nie dodajemy wyjątków dla rzeczywistych sekretów. W przypadku wykrycia sekretu usuwamy go z bieżącego kodu, unieważniamy go i oceniamy historię. Raporty mogą zawierać dane dotyczące wykrytych sekretów, dlatego nie publikujemy ich jako plików repozytorium.

Ochronę main konfigurujemy osobno w ustawieniach GitHub (wymagane sprawdzenia CI i PR). Podpisywanie obrazów oraz pełne przypięcie artefaktów kryptograficznymi hashami pozostają poza tym zakresem. Zielony CI nie zastępuje testów zespołowych ani odbioru wdrożenia.
