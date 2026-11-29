# PR #31 — przebudowa wyglądu portalu HR

## Cel

Zastąpienie generycznego wyglądu demonstracyjnego panelu spójnym, użytkowym interfejsem firmowym:
bez ozdobnych gradientów, zbędnych cieni, wielkich bannerów i dekoracyjnych znaków menu.
Technologia pozostaje bez zmian: HTML, CSS, JavaScript i Keycloak. Bez migracji baz.

## Zmiany

- Wspólny arkusz `app/web/redesign.css` z tokenami wyglądu dla motywu jasnego i ciemnego.
- Sidebar z lokalnymi ikonami SVG, logiczną nawigacją i wyraźnym oznaczeniem środowiska demonstracyjnego.
- Nagłówek ze wskazaniem bieżącej aplikacji oraz dotychczasowymi kontrolami sesji, użytkownika i motywu.
- Wyrównane rozmiary elementów, ujednolicone odstępy, typografia, prostsze przyciski i mniejsza wizualna dominacja kart.
- Pulpit, ewidencja, zatwierdzenia, praca zdalna, kalendarz, administracja, dialogi i ekran logowania w tym samym stylu.
- Wąskie ekrany: wysuwany sidebar z przyciskiem, zasłoną, zamknięciem Escape; tabele przewijane lokalnie.
- Dostępność: `aria-current`, `aria-expanded`, nazwy przycisków, wyraźny `focus-visible`, respektowanie ograniczenia animacji.

## Zachowane funkcje

- Keycloak i automatyczne odtwarzanie SSO po F5; wylogowanie i ochrona danych.
- RBAC: role i ukrywanie nieuprawnionych sekcji.
- Tworzenie/ocena wniosków, wnioski o pracę zdalną, statusy, filtrowanie, paginacja.
- Kolorystyka typów wniosków, dni wolnych i mieszanych zdarzeń w kalendarzu.
- Podgląd i pobieranie PDF-ów oraz załączników; dostępność zespołu.
- Wszystkie istniejące identyfikatory kontrolek i ścieżki API.

## Weryfikacja

1. Zielone Python/Node/CI, izolowany Keycloak/Chromium i obraz Docker/Trivy.
2. Manualnie: widok pracownika, managera i admina; desktop 1440/1280, tablet 768, telefon 375 px.
3. Dwa motywy; porównanie dostępności, kontrastu, przewijania tabel oraz kalendarza.
4. Mobilna nawigacja: otwarcie, zamknięcie, Escape, zmiana ekranu, brak przechwytywania klawiatury przez ukryty panel.
5. Scenariusze F5, wylogowanie i zalogowanie bez ponownego renderowania chronionej zawartości.

## Bezpieczeństwo wdrożenia

PR #31 jest oparty na PR #30 (który z kolei opiera się na PR #29). Dopóki poprzednie PR-y są otwarte, nie zmieniamy podstawy na `main`.

Na istniejącym środowisku testowym zachowaj dotychczasowy `COMPOSE_PROJECT_NAME` oraz wolumeny. Zbuduj ponownie tylko `app`:

```bash
git fetch origin
git switch feature/pr-31-frontend-redesign
git pull --ff-only
docker compose build app
docker compose up -d --no-deps app
```

Nie uruchamiać `down -v`, resetu danych ani importera demo. Sprawdź najpierw zielone CI i zrób Ctrl+Shift+R w przeglądarce.

Nie zakładamy, że testy statyczne gwarantują poprawny wygląd w każdej rozdzielczości — wymagana akceptacja wizualna w przeglądarce.
