# Sprawdzanie bezpieczeństwa obrazów Docker

Opisujemy tu zmiany wykonane podczas Fazy OPS. Są to wyniki z określonych dni, a nie gwarancja, że obrazy zawsze pozostaną wolne od podatności.

## Co wykryliśmy

W jednej z wcześniejszych prób CI obraz aplikacji przeszedł skanowanie, ale pozostałe obrazy miały zgłoszenia o wysokim lub krytycznym poziomie. Wynik pochodził z commita `504b10b` i przebiegu GitHub Actions `45484289787`.

| Obraz | Wykrycia HIGH/CRITICAL przed zmianą | Po zmianie (amd64/arm64) |
| --- | ---: | --- |
| Aplikacja | 0 | 0 / 0 |
| PostgreSQL | 27 | 0 / 0 |
| Keycloak | 36 | 0 / 0 |
| Caddy | 2 | 0 / 0 |

Są to **historyczne wyniki skanowania**, zapisane w tym projekcie. Nie powtarzamy ich jako świeżego audytu.

## Co poprawiliśmy

- Użyliśmy obrazów bazowych przypiętych przez digest i zainstalowaliśmy dostępne poprawki.
- Obraz aplikacji korzysta z Wolfi, dwóch etapów Dockerfile i konta bez uprawnień roota.
- Dostosowaliśmy obrazy PostgreSQL, Keycloak i Caddy tak, aby przechodziły stosowane testy bezpieczeństwa.
- W GitHub Actions skanujemy wszystkie obrazy wdrożeniowe, a wykrycia HIGH/CRITICAL blokują odpowiedni etap.

Obecny projekt korzysta z **dwóch baz PostgreSQL**: osobnej do danych HR i osobnej do Keycloak. Obie są uruchamiane z przygotowanego obrazu PostgreSQL. Starsze opisy SQLite HR i własnego mechanizmu logowania są nieaktualne.

## Jak powtarzamy sprawdzenie

Po zmianie kodu lub obrazu uruchamiamy pipeline z `.github/workflows/ci.yml`. Zawiera testy, Semgrep, pip-audit, budowanie obrazów, Trivy i testy uruchomieniowe. Raporty z konkretnego uruchomienia można pobrać z GitHub Actions.

Dodatkowo test logowania w Chromium i Keycloak (`tests/keycloak-browser-smoke.sh`) działa w **osobnym workflow** `.github/workflows/browser-e2e.yml` uruchamianym dla PR. Ostatni potwierdzony wynik dokumentujemy w [planie testów](../testing/acceptance-test-plan.md).

**Ograniczenie:** brak zgłoszeń Trivy nie oznacza, że aplikacja jest odporna na błędy uprawnień, niewłaściwe działanie API lub złośliwe pliki PDF. Dlatego sprawdzamy także kod, role i konkretne scenariusze ataków.

Wdrożenie w chmurze jest osobnym, **niewykonanym** etapem projektu.
