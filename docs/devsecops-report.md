# Sprawozdanie z projektu AI-Driven DevSecOps

**Projekt:** HR Leave Manager — portal do obsługi wniosków o nieobecność  
**Scenariusz:** 1 — Portal Kadrowy  
**Stan na:** 29 listopada 2026 r. (aktualizacja po PR #29–#31; akceptacja zespołowa w toku)  
**Środowisko:** lokalny Docker Compose; wdrożenie w chmurze odłożone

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

PR #19–25 obejmowały m.in. porządkowanie dokumentacji i nazw, diagram README, optymalizację salda, poprawkę równoczesnych decyzji oraz automatyczne E2E. Wyniki dotyczą wskazanych commitów i **nie zastępują testów manualnych ani wdrożenia w chmurze**. Bieżące zestawienie dowodów: [plan testów](testing/acceptance-test-plan.md).

Schemat: [architektura systemu](architecture/architecture.svg). Szczegóły: [obsługa lokalna](operations/local-operations.md). Aktualny [model zagrożeń STRIDE](security/keycloak-threat-model.md) dotyczy Keycloak i dwóch PostgreSQL; historyczny model Fazy 2 pozostaje osobnym dowodem.

## 4a. Aktualizacja po scaleniach PR #29–#31 (29.11.2026)

- **PR #29:** generowanie osobnych PDF dla VACATION, SICK i REMOTE_WORK, poprawiony przepływ wylogowania OIDC Keycloak.
- **PR #30:** ujednolicone dokumenty systemowe i fikcyjne załączniki chorobowe, ikony akcji z opisami, skrypt ostrożnej podmiany wyłącznie rozpoznanych załączników demo. Nie oznacza automatycznej zmiany wszystkich wcześniej zapisanych plików.
- **PR #31:** przebudowany frontend portalu HTML/CSS/JavaScript, wspólny system kolorów, jasny/ciemny motyw, uproszczone widoki, responsywna nawigacja.
- Automatyczne workflow dla commitów trzech PR zostały sprawdzone przed scaleniem i zakończyły się sukcesem. Nie zastępuje to powtórnego testowania wersji końcowej na `main`.
- **Testy zespołowe** zostały przekazane do oddzielnej realizacji. Wyniki, liczby zaliczonych testów i błędy są do uzupełnienia w [checkliście](testing/team-qa-checklist.md) przez wykonujących, nie dopisujemy z góry pozytywnych rezultatów.
- **GHCR + Cloudflare:** publiczna demonstracja nie została jeszcze uruchomiona. Wymaga odrębnego Compose opartego na obrazach, przeglądu Keycloak/OIDC dla domeny, zabezpieczeń, kopii zapasowych i decyzji GO/NO-GO. [Plan wydania](deployment/ghcr-cloudflare-demo-release-plan.md).

## 5. Co działa w końcowej wersji

- Trzy role: pracownik, manager i administrator.
- Logowanie przez Keycloak i sprawdzanie powiązania użytkownika z kontem HR.
- Wnioski urlopowe i zgłoszenia innych nieobecności.
- Załączniki PDF do oczekujących zwolnień lekarskich.
- Kalendarz polskich świąt, dodatkowe dni wolne, uproszczone limity urlopu.
- Filtrowanie, sortowanie i stronicowanie wniosków.
- Panel administratora, przypisywanie managerów i zmiana jasnego/ciemnego motywu.

## 6. Co zostało do zrobienia

Testy automatyczne, w tym odrębny Keycloak/Chromium, zostały wykonane na wskazanych powyżej commitach. **Do wykonania pozostały testy manualne** dla ról EMPLOYEE, MANAGER i ADMIN według [planu testów](testing/acceptance-test-plan.md). Nie przypisujemy im wyników PASS bez sprawdzenia na lokalnej instalacji.

**Wdrożenie w chmurze:** instrukcja uczelniana wymaga, aby aplikacja działała w chmurze. Na dzień sporządzenia tego sprawozdania nie mamy takiego wdrożenia ani dowodów jego działania. Na razie świadomie odkładamy ten etap. Obrazy w GHCR i lokalny Docker Compose nie zastępują chmurowej instancji. Rozważamy [VM na Proxmox i Cloudflare Tunnel](deployment/proxmox-cloudflare-deployment-option.md), ale to wyłącznie wariant planowany; nie został uruchomiony i wymaga potwierdzenia u prowadzącego, czy spełnia wymóg chmury.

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

Projekt jest gotowy do pokazania lokalnie. **Nie uznajemy Fazy OPS za całkowicie zakończoną**, ponieważ wdrożenie chmurowe nadal jest niezrealizowane.
