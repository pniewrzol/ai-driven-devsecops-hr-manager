# Sprawozdanie z projektu AI-Driven DevSecOps

**Projekt:** HR Leave Manager — portal do obsługi wniosków o nieobecność  
**Scenariusz:** 1 — Portal Kadrowy  
**Stan na:** 28 listopada 2026 r.  
**Środowisko:** lokalny Docker Compose; wdrożenie w chmurze odłożone

## 1. Cel projektu

Celem projektu było przygotowanie działającej aplikacji z pomocą AI, znalezienie w niej problemów z bezpieczeństwem i poprawienie ich. Na końcu mieliśmy przygotować aplikację do uruchomienia w kontenerach oraz zautomatyzować testy i skanowanie kodu.

Wybraliśmy portal HR. Pracownik może złożyć wniosek urlopowy lub zgłosić nieobecność, a przełożony może zaakceptować albo odrzucić wniosek. Do zwolnienia lekarskiego można dodać dokument PDF. Wszystkie dane demonstracyjne są fikcyjne.

## 2. Faza DEV — pierwsza wersja aplikacji

Najpierw powstało proste API w Pythonie, oparte na FastAPI, SQLAlchemy i SQLite. Zawierało pracowników, wnioski, zmianę statusu oraz dodawanie PDF. Pierwszą wersję przygotowaliśmy jako MVP z celowo uproszczonymi zabezpieczeniami.

W dokumentacji Fazy 1 zapisano wynik **13 zaliczonych testów**, które sprawdzały działanie aplikacji i wybrane niebezpieczne zachowania. Zachowany punkt odniesienia to tag `phase-1-vulnerable`. Nie uruchamiamy tej wersji z prawdziwymi danymi.

Dowód: [raport Fazy 1](../Phases/Phase1/PHASE_1_REPORT.md).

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

Dokumenty: [raport Fazy 2](security/PHASE2_FINAL_REPORT.md), [macierz podatności](security/VULNERABILITIES_BEFORE_AFTER.md), [model STRIDE](../Phases/phase2-audit-deliverable/docs/security/02_THREAT_MODEL.md).

## 4. Faza OPS — kontenery i automatyzacja

Obecna aplikacja działa w lokalnym Docker Compose. Środowisko obejmuje FastAPI, Keycloak, dwie oddzielne bazy PostgreSQL oraz Caddy jako reverse proxy HTTPS. Pliki PDF przechowujemy w oddzielnym wolumenie.

Dockerfile ma dwa główne etapy budowania, wykorzystuje mały obraz Wolfi i uruchamia aplikację na koncie bez uprawnień roota (UID 10001). Kontener aplikacji ma także ograniczenia systemu plików i uprawnień w Compose.

W GitHub Actions automatycznie wykonujemy:
1. Testy Python i JavaScript.
2. Skanowanie Semgrep i pip-audit.
3. Budowanie obrazów.
4. Skanowanie Trivy i test kontenerowy.
5. Publikację obrazu do GHCR po odpowiednim pushu do `main`.

Na potrzeby aktualnej oceny sprawdziliśmy przebiegi CI powiązane z integracją PR #18: oba miały status **success**. To dowód działania testów i budowania w CI, ale nie dowód uruchomienia portalu w chmurze.

Schemat: [architektura systemu](ops/architecture.svg). Szczegóły: [obsługa lokalna](ops/PHASE3_OPS.md).

## 5. Co działa w końcowej wersji

- Trzy role: pracownik, manager i administrator.
- Logowanie przez Keycloak i sprawdzanie powiązania użytkownika z kontem HR.
- Wnioski urlopowe i zgłoszenia innych nieobecności.
- Załączniki PDF do oczekujących zwolnień lekarskich.
- Kalendarz polskich świąt, dodatkowe dni wolne, uproszczone limity urlopu.
- Filtrowanie, sortowanie i stronicowanie wniosków.
- Panel administratora, przypisywanie managerów i zmiana jasnego/ciemnego motywu.

## 6. Co zostało do zrobienia

**Wdrożenie w chmurze:** instrukcja uczelniana wymaga, aby aplikacja działała w chmurze. Na dzień sporządzenia tego sprawozdania nie mamy takiego wdrożenia ani dowodów jego działania. Na razie świadomie odkładamy ten etap. Obrazy w GHCR i lokalny Docker Compose nie zastępują chmurowej instancji.

Pozostałe ograniczenia:
- Sprawdzanie PDF jest podstawowe; nie ma pełnego skanowania AV/CDR.
- Kalendarz opiera się na uproszczonym grafiku, więc nie nadaje się do realnych rozliczeń kadrowych.
- Nie ma pełnego dziennika audytowego wszystkich zmian.
- Przed użyciem prawdziwych danych potrzebne byłyby dalsze zabezpieczenia, polityka retencji i testy.

## 7. Podsumowanie

Udało nam się przejść od podatnego prototypu do działającej lokalnej aplikacji z kontrolą dostępu, osobnym systemem logowania i automatycznymi testami bezpieczeństwa. Najwięcej nauczyliśmy się o weryfikowaniu odpowiedzi AI, zasadzie najmniejszych uprawnień oraz oddzielaniu testów od dowodów faktycznego wdrożenia.

Projekt jest gotowy do pokazania lokalnie. **Nie uznajemy Fazy OPS za całkowicie zakończoną**, ponieważ wdrożenie chmurowe nadal jest niezrealizowane.
