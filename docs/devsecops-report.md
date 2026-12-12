# Sprawozdanie z projektu AI-Driven DevSecOps

**Projekt:** HR Leave Manager — portal do obsługi wniosków o nieobecność  
**Scenariusz:** 1 — Portal Kadrowy  
**Stan na:** 29 listopada 2026 r. (testy zespołowe są jeszcze planowane)  
**Środowisko:** lokalny Docker Compose oraz Remote Demo na VM Debian/Proxmox z Cloudflare Tunnel (aktualizacja 4 grudnia 2026 r.)

## 1. Cel projektu

Celem projektu było przygotowanie działającej aplikacji z pomocą AI, znalezienie w niej problemów z bezpieczeństwem i poprawienie ich. Na końcu mieliśmy przygotować aplikację do uruchomienia w kontenerach oraz zautomatyzować testy i skanowanie kodu.

Wybraliśmy portal HR. Pracownik może złożyć wniosek urlopowy lub zgłosić nieobecność, a przełożony może zaakceptować albo odrzucić wniosek. Do zwolnienia lekarskiego można dodać dokument PDF. Wszystkie dane demonstracyjne są fikcyjne.

## 2. Faza DEV — pierwsza wersja aplikacji

Najpierw powstało proste API w Pythonie, oparte na FastAPI, SQLAlchemy i SQLite. Zawierało pracowników, wnioski, zmianę statusu oraz dodawanie PDF. Pierwszą wersję przygotowaliśmy jako MVP z celowo uproszczonymi zabezpieczeniami.

W dokumentacji Fazy 1 zapisano wynik **13 zaliczonych testów**, które sprawdzały działanie aplikacji i wybrane niebezpieczne zachowania. Zachowany punkt odniesienia to tag `phase-1-vulnerable`. Nie uruchamiamy tej wersji z prawdziwymi danymi.

Dowód: [raport Fazy 1](../phases/phase-1/phase-1-report.md).

## 3. Faza SEC — sprawdzanie i poprawa bezpieczeństwa

Przy analizie korzystaliśmy z AI w roli pomocnika audytora. Wykonaliśmy przegląd kodu, model zagrożeń STRIDE oraz testy. Do skanowania używaliśmy m.in. Semgrep, Bandit i pip-audit. Wynik skanera nie był traktowany jako jedyny dowód występowania lub braku problemu.

Najważniejsze problemy i poprawki:

| Problem w pierwszej wersji | Zmiana |
| --- | --- |
| Możliwość podania ścieżki do pliku (Path Traversal) | Usunięcie niebezpiecznej ścieżki pobierania; pliki są wyszukiwane po ID |
| Dostęp do cudzych wniosków i PDF (IDOR) | Kontrola tożsamości i uprawnień do konkretnego zasobu |
| Zmiana statusu bez sprawdzania roli | Tylko uprawniony manager lub administrator podejmuje decyzję |
| Sprawdzanie PDF tylko po rozszerzeniu | Dodatkowa walidacja zawartości i kontrola wybranych aktywnych elementów |
| Brak limitu przesyłanego pliku | Limit 5 MiB |
| Ujawnianie danych osobowych | Logowanie i ograniczanie wyników do uprawnionych osób |

Historyczny raport Fazy 2 potwierdza **15 zaliczonych testów** po naprawach. W późniejszych iteracjach zmieniliśmy sposób logowania: obecnie korzystamy z Keycloak i tokenów dostępu, a role HR są przechowywane w bazie aplikacji. Historyczne sesje aplikacyjne i testy CSRF w dokumentacji Fazy 2 opisują starszą implementację, a nie dzisiejszy mechanizm logowania.

Dokumenty: [raport Fazy 2](archive/security/phase-2-final-report.md), [macierz podatności](archive/security/vulnerabilities-before-after.md), [model STRIDE](../phases/phase-2-audit-deliverable/docs/security/threat-model.md).

## 4. Faza OPS — kontenery i automatyzacja

Obecna aplikacja działa w lokalnym Docker Compose. Środowisko obejmuje FastAPI, Keycloak, dwie oddzielne bazy PostgreSQL oraz Caddy jako reverse proxy HTTPS. Pliki PDF przechowujemy w oddzielnym wolumenie.

Dockerfile ma dwa główne etapy budowania, wykorzystuje mały obraz Wolfi i uruchamia aplikację na koncie bez uprawnień roota (UID 10001). Kontener aplikacji ma także ograniczenia systemu plików i uprawnień w Compose.

W GitHub Actions automatycznie wykonujemy:
1. Testy Python i JavaScript.
2. Skanowanie Semgrep i pip-audit.
3. Budowanie obrazów.
4. Skanowanie Trivy i test kontenerowy.
5. Publikację obrazu do GHCR po odpowiednim pushu do `main`.

W GitHub Actions potwierdziliśmy zielony przebieg dla `main` na commicie `11bb65c78f3c76ff0419d481fbd95a903e1125d4`: [workflow 46159334130](https://github.com/pniewrzol/ai-driven-devsecops-hr-manager/actions/runs/46159334130). Pytest: **124 zaliczone, 1 pominięty** (opcjonalny test żywego Keycloak); Node: **22 zaliczone, 0 błędów**. Zaliczone zostały Semgrep, pip-audit, budowanie obrazów, skan Trivy, kontenerowy smoke-test oraz publikacja obrazu do GHCR. Osobny test Keycloak/Chromium także zakończył się sukcesem ([workflow 46158531616](https://github.com/pniewrzol/ai-driven-devsecops-hr-manager/actions/runs/46158531616)).

Nowszy przebieg `main` dla `f9e95816f7fb5569eebebdbba1890a8021066208` ([CI #170](https://github.com/pniewrzol/ai-driven-devsecops-hr-manager/actions/runs/47405138612)) zakończył się wynikiem 151 testów Python zaliczonych, 1 pominiętym oraz 32 testami Node zaliczonymi. Skanowanie, testy obrazów i publikacja czterech obrazów GHCR zakończyły się sukcesem. Osobny [E2E #76](https://github.com/pniewrzol/ai-driven-devsecops-hr-manager/actions/runs/47402719226) przeszedł dla PR #46 przed scaleniem. PR #46 przypiął zgodne wersje FastAPI i OpenTelemetry po błędzie wywołania funkcji telemetrycznej. Nie jest to pełny lockfile.

Wyniki CI dotyczą konkretnych commitów. Nie zastępują ręcznego sprawdzenia aplikacji. Scenariusze do wykonania zapisaliśmy w [checkliście](testing/team-qa-checklist.md).

Schemat: [architektura systemu](architecture/architecture.svg). Szczegóły: [obsługa lokalna](operations/local-operations.md). Aktualny [model zagrożeń STRIDE](security/keycloak-threat-model.md) dotyczy Keycloak i dwóch PostgreSQL; historyczny model Fazy 2 pozostaje osobnym dowodem.

## 5. Co działa w obecnej wersji

- Pracownik składa wnioski o urlop, nieobecność chorobową i pracę zdalną.
- Manager zatwierdza lub odrzuca wnioski swojego zespołu i sprawdza jego planowaną dostępność.
- Administrator zarządza pracownikami, rolami, kalendarzem i limitami urlopu.
- Keycloak obsługuje logowanie, a aplikacja osobno sprawdza uprawnienia do danych.
- Kalendarz rozróżnia rodzaje wniosków i dni wolne. Można filtrować, sortować i stronicować listę.
- Wnioski można pobrać w postaci PDF. Zgłoszenie chorobowe może mieć dodatkowy załącznik pracownika.
- Portal działa w przeglądarce na komputerze i telefonie, ma tryb jasny i ciemny.
- GitHub Actions automatycznie wykonuje testy, skany kodu, budowanie obrazu i kontrolę kontenerów.

Załączniki tworzone dla demonstracji są fikcyjne i nie są prawdziwymi zwolnieniami e-ZLA. Aktualny wygląd aplikacji i szablonów jest opisany w [README](../README.md); dawne ustalenia z PR #29–#31 są w [archiwum](archive/README.md).

## 6. Co zostało do zrobienia

Testy automatyczne, w tym odrębny Keycloak/Chromium, zostały wykonane na wskazanych powyżej commitach. **Do wykonania pozostały testy manualne** dla ról EMPLOYEE, MANAGER i ADMIN według [checklisty zespołu](testing/team-qa-checklist.md). Nie przypisujemy im wyników PASS bez sprawdzenia na lokalnej instalacji.

**Wdrożenie zdalne:** uruchomiliśmy Remote Demo na VM Debian w Proxmox. MikroTik CHR oddziela sieć projektu, łącznik tunelu i centralny Caddy. Cloudflare Tunnel zapewnia publiczny dostęp bez przekierowania portów z Internetu do VM. Centralny Caddy sprawdza certyfikat prywatnego CA originu; panel administracyjny Keycloak pozostaje lokalny. Raport odbioru z 4 grudnia potwierdza HTTP 200 dla health i discovery realmu HR, HTTP 403 dla publicznej administracji oraz izolację na badanych ścieżkach. Szczegóły: [infrastruktura i bezpieczeństwo](deployment/remote-infrastructure-security.md). Jest to prywatna infrastruktura z publiczną usługą, nie wdrożenie w publicznym IaaS; spełnienie uczelnianego wymagania chmury wymaga potwierdzenia prowadzącego.

Pozostałe ograniczenia:
- Sprawdzanie PDF jest podstawowe; nie ma pełnego skanowania AV/CDR.
- Kalendarz opiera się na uproszczonym grafiku, więc nie nadaje się do realnych rozliczeń kadrowych.
- Nie ma pełnego dziennika audytowego wszystkich zmian.
- Przed użyciem prawdziwych danych potrzebne byłyby dalsze zabezpieczenia, polityka retencji i testy.

## Słownik najważniejszych pojęć

| Pojęcie | Co oznacza w tym projekcie |
| --- | --- |
| **API** | Zestaw adresów i funkcji, przez które portal wymienia dane z serwerem |
| **RBAC** | Sprawdzanie, co wolno zrobić pracownikowi, managerowi i administratorowi |
| **IDOR** | Błąd pozwalający zobaczyć cudzy wniosek lub PDF przez zmianę identyfikatora |
| **OIDC / PKCE** | Mechanizmy bezpiecznego logowania portalu przez Keycloak |
| **Realm** | Oddzielna przestrzeń użytkowników w Keycloak, np. `hr` |
| **Issuer** | Adres wystawcy tokenu; aplikacja sprawdza jego zgodność |
| **Reverse proxy** | Caddy przyjmuje HTTPS i przekazuje żądania do odpowiedniej usługi |
| **CI/CD** | Automatyczne uruchamianie testów, kontroli bezpieczeństwa i budowania |
| **SAST** | Skanowanie kodu źródłowego pod kątem potencjalnych błędów bezpieczeństwa |
| **Smoke-test** | Krótki test, czy najważniejsze funkcje uruchomionego systemu działają |

## 7. Podsumowanie

Udało nam się przejść od podatnego prototypu do działającej lokalnej aplikacji z kontrolą dostępu, osobnym systemem logowania i automatycznymi testami bezpieczeństwa. Najwięcej nauczyliśmy się o weryfikowaniu odpowiedzi AI, zasadzie najmniejszych uprawnień oraz oddzielaniu testów od dowodów faktycznego wdrożenia.

Aplikację możemy pokazać lokalnie i przez Remote Demo. Etap infrastrukturalny ma udokumentowany odbiór; pozostaje udokumentowanie pełnych testów zespołu oraz potwierdzenie wymogu chmury przez prowadzącego.

### Uzupełnienie 12 grudnia 2026 r.

PR #54: 11 scenariuszy Playwright z symulowanym IAM, regresja E08 i ręczne Remote QA. CI #182 PR przeszedł, ale nie jest dowodem odbioru VM. Dokumentacja infrastruktury v1.3.1 wskazuje konflikt IPAM podczas restartu 11 grudnia i doraźne odzyskanie. CI #187 na main odrzucił pulę poza podsiecią Remote Demo; GHCR pominięto. Poprawka IPAM, walidacja Compose i regresja startu w odwrotnej kolejności wymagają nowego zielonego CI oraz retestu VM. Backupy operatora potwierdzone w raporcie, restore nieudokumentowany. [Procedura migracji](deployment/remote-demo.md#migracja-ipam).
