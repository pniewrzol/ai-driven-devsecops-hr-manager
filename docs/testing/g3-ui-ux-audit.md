# G3 — audyt UI/UX (14.12.2026)

## Baseline
Commit `71fe5337c85878f14f79ae580fc8d10aba4ca377`, [CI](https://github.com/pniewrzol/ai-driven-devsecops-hr-manager/actions/runs/49270898970), artefakt `ui-ux-audit` ID 16741164378.
48 scenariuszy (4 role, 6 viewportów, 2 motywy), 96 widoków, 47 pass, 1 findings, 0 blocked, 0 błędów JS i 0 przepełnień dokumentu. Dane fikcyjne, mock IAM.

| ID | Obserwacja | Priorytet | Kryterium odbioru |
| --- | --- | --- | --- |
| UX-01 | HR, 768×1024, dark, #hrForm > .primary[type=submit]: kontrast 2:1, #071931 na #284e6a | Wysoki | Minimum 4.5:1 także hover; ponowny axe i test regresji |
| UX-02 | Mobilny nagłówek zajmuje dużą część ekranu | Średni | Nawigacja i akcje konta dostępne bez nadmiernego zawijania |
| UX-03 | Puste dashboardy mają dużo niewykorzystanej przestrzeni | Średni | Czytelny stan pusty i sensowna akcja |
| UX-04 | Słaba hierarchia informacji w 320 px | Średni | Czytelne KPI i akcje bez ścisku |
| UX-05 | Niespójność przycisków i linków | Średni | Wspólne tokeny i stany interakcji |
| UX-06 | Gęste tabele administracyjne i filtry | Średni | Czytelność, lokalne przewijanie, klawiatura |

UX-01 potwierdzony przez axe. UX-02–06 to heurystyki z sześciu reprezentatywnych zrzutów, wymagają potwierdzenia na danych niepustych. Nie jest to certyfikacja WCAG. Brak ręcznego odbioru klawiatury, czytnika ekranu, Safari/Firefox i realnego IAM w tym audycie.

## Pierwsza poprawka
Starszy selektor hover nadpisuje tło ciemnego przycisku głównego, ale nie jego ciemny tekst. Dodano jawny stan hover z istniejącym jasnoniebieskim kolorem akcentu i ciemnym tekstem. Test UX-01 wymusza hover na przycisku HR w ciemnym motywie przy 768×1024 i wymaga pozytywnego wyniku reguły kontrastu axe.

## Weryfikacja UX-01 i UX-02
W widoku pracownika 320×640 nagłówek zajmował 178 px, a etykieta „Widok” była w innym wierszu niż lista. Do 560 px kontrolki są rozłożone w dwóch wierszach. Zmiana motywu zachowuje etykietę dostępną dla czytników ekranu. Test sprawdza wysokość, otwieranie konta klawiszem Enter i położenie przycisku wylogowania.

Lokalnie w Chromium 156 z axe-core 4.10.3 wszystkie 48 scenariuszy (96 widoków) miało status pass. Przy 320 i 390 px nagłówek miał 110 px dla każdej roli i obu motywów. Wynik dotyczy danych testowych i mock IAM. UX-03–06 oraz ręczny odbiór dostępności pozostają otwarte.

## Kolejność
G3.1 baseline i potwierdzony kontrast; G3.2 tokeny i komponenty; G3.3 dashboard i nawigacja; G3.4 formularze, tabele, kalendarz i dialogi; G3.5 responsywność i dostępność; G3.6 regresja i odbiór. Bez zmian API, RBAC, IAM, schematu bazy i wdrożenia. Nie publikować raportów zawierających realne dane.

## G3.2–G3.5 — obserwacje po dodaniu danych

Gałąź PR #73 zawiera zmiany G2 z main (`95ee83e`). Dane i konta używane w próbach są fikcyjne. Testy stanów używają osobnej bazy SQLite, aby zapis wniosku nie zmieniał scenariuszy bazowych.

| Obszar | Odtworzenie i przyczyna | Zmiana i kryterium regresji |
| --- | --- | --- |
| UX-03, UX-04 | Przy 320 px akcja zajmowała cały dodatkowy wiersz. Pusta lista oferowała przejście do listy, a opis sugerował własne dane także przy wybraniu innej osoby. Przy 26 z 26 dostępnych dni pierścień pokazywał 0%, ponieważ zapis do właściwości obiektu JS nie ustawiał zmiennej CSS. | Pulpit pokazuje imię i nazwisko wybranej osoby, akcję w nagłówku i skrót do kalendarza przy braku wniosków. Po dodaniu danych pokazuje historię. Test sprawdza obliczoną wartość CSS dla pełnego salda. |
| UX-05 | Po złożeniu wniosku status „Oczekujący” w jasnym motywie miał kontrast 4,17:1. Bazowe puste tabele nie zawierały tego elementu. | Wspólne kolory statusu i licznika. Axe sprawdza oba motywy w widoku pracownika i managera. Ujednolicono stany interakcji głównych przycisków i odnośników. |
| UX-06 | Przy 900 px dokument administratora miał szerokość 941 px. Przy 320 px w obszarze 254 px mieściła się tylko część tabel o szerokości 687 i 811 px. | Nagłówek dopasowuje się do dostępnego miejsca. Do 560 px komórki mają etykiety, na szerszym ekranie przewijanie pozostaje lokalne. Test obejmuje 7 szerokości, otwarcie edycji z klawiatury, Escape i powrót fokusu. Dodatkowo sprawdza filtrowanie wniosków bez wyników i reset. |
| Nawigacja | Shift+Tab z pierwszego odnośnika wychodził z szuflady. Zmiana szerokości mogła ukryć element z fokusem. | Tło jest nieaktywne podczas otwarcia. Test obejmuje Tab, Shift+Tab, Escape, przejście do formularza i zmianę 320 → 900 → 320 px z ograniczeniem ruchu. Dialogi korzystają z nazw swoich nagłówków. |
| Kalendarz | Axe zgłaszał aria-required-children dla roli grid z bezpośrednimi przyciskami. Przy 320 px tekst nazwy święta zajmował do 57 px w polu 33 px. | Nazwana grupa przycisków, aria-pressed, strzałki oraz Home i End. W wąskim kalendarzu skrócone oznaczenie dnia wolnego. Pełna nazwa jest dostępna na przycisku i po wybraniu dnia. Test wybiera 25 grudnia 2026 i sprawdza treść, stan, wybrane reguły axe oraz szerokość pól. |

## G3.6 — końcowa regresja i odbiór

Punktem odniesienia jest PR #73 na `710a877`. Zastosowano [lokalne wskazówki HIG](../../.agents/skills/apple-hig-frontend/SKILL.md) i kryteria WCAG 2.2 AA dla kluczowych ścieżek. Zachowano typografię systemową, paletę, karty, siatkę, statusy tekstowe i świadomy wybór motywu. Skonsolidowano reguły znaku HR. Rozdzielono osobisty pulpit od filtrów zespołu. Przełącznik pracownika „Pulpit” jest dostępny wyłącznie dla ADMIN. Nie daje możliwości działania w imieniu tej osoby. MANAGER nadal ma kolejkę, historię, kalendarz i dostępność zespołu. HR zachowuje filtry raportu. Uprawnienia API pozostały bez zmian.

| Próba | Zakres i wynik lokalny |
| --- | --- |
| Macierz Chromium 156 | Cztery role, jasny i ciemny motyw, 1920×1080, 1366×768, 1024×768, 768×1024, 390×844, 320×640. 48 scenariuszy, po dwa widoki. Zero błędów JS, przepełnień dokumentu i naruszeń axe w 96 widokach. Pulpit oraz odpowiednio formularz pracownika, decyzje managera, raport HR i administracja |
| Kontrola kontrastu | Dla 274 wystąpień oznaczonych przez axe jako niejednoznaczne zmierzono kolory w DOM. Uwzględniono tło pseudoelementu salda, placeholder, ikonę motywu i tabelę. Minimum 6,42:1. Pozostałe wcześniej przypadki znaku HR z gradientem usunięto przez jednolite tło #0052c2 i biel. Surowe wyniki axe pozostają w JSON |
| Stany i treść | Cztery testy stanów i cztery testy odbioru przeszły. Obejmują puste i wypełnione tabele, powolny zapis, ponowienie podczas zapisu, błąd 503, utratę sieci, zachowanie danych, powiadomienia, profil, niedostępne sesje IAM i wygaśnięcie konta w portalu. Przy 844×390 i wężej sprawdzono 50 wierszy z długimi nazwiskami, powiększenie tekstu i dialog edycji |
| Nawigacja | Przy 320 i 390 px nagłówek pracownika, managera i HR ma 64 px zamiast 110 px, admina 110 px. Sprawdzono klawiaturę, Tab i Shift+Tab w menu, Escape, przywracanie fokusu, stan wybranego dnia, ograniczenie ruchu oraz lokalne przewijanie. Wspólny status zapisu i aria-busy uzupełniają blokadę wysłania |
| Przepływy | 11 scenariuszy portalu w Chromium obejmuje logowanie bez sesji, własny wniosek, konflikt, decyzję, odmowę, dodanie pracownika, menu, ustawienie motywu i PDF. Realne MFA, profil, wylogowanie i odświeżanie tokenu należą do oddzielnego Browser E2E |
| Inne silniki | [Wstępny przebieg na 3efa9f5](https://github.com/pniewrzol/ai-driven-devsecops-hr-manager/actions/runs/49383411740) zakończył się sukcesem. Firefox i WebKit wykonują po osiem testów stanów i odbioru oraz E01, E04, E06, E08. Pełna macierz axe i porównanie obrazów pozostają w Chromium |

### Powtórzenie

Po instalacji requirements-dev.txt i `npm ci` uruchomić z katalogu repozytorium w Bash.

```bash
npx playwright install --with-deps chromium firefox webkit
node --test tests/e2e/portal.test.cjs
node --test tests/e2e/ui-audit.test.cjs tests/e2e/ui-states.test.cjs tests/e2e/acceptance.test.cjs
node --test tests/e2e/visual.test.cjs
python tests/e2e/compare_visual.py
for browser in firefox webkit; do
  E2E_BROWSER="$browser" node --test tests/e2e/ui-states.test.cjs tests/e2e/acceptance.test.cjs
  E2E_BROWSER="$browser" node --test --test-name-pattern='^E0[1468]:' tests/e2e/portal.test.cjs
done
```

Artefakt `ui-ux-audit` obejmuje index.html, results.json, zrzuty, podkatalogi silników i visual. Przepełnienie, naruszenie axe, błąd JS, nieudany scenariusz lub pomiar poniżej 4,5:1 blokują macierz. Nowe nierozstrzygnięte pozycje należy przejrzeć w JSON. Regresja wizualna używa dwóch ręcznie przejrzanych obrazów `tests/e2e/reference` przy 320×640, stałej dacie i fikcyjnych danych, motywie jasnym managera i ciemnym admina, DejaVu Sans, bez animacji i masek. Porównujemy całe strony. Różnica kanału ponad 16 lub zmiana wymiarów generuje ostrzeżenie. Sprawdzić PNG różnic i comparison.json. Rasteryzacja może zależeć od runnera. Powtórzenie lokalne dało 0 zmienionych pikseli. Zmiana wzorca wymaga osobnego przeglądu w PR.

### Ograniczenia

Wyniki odnoszą się do testowych danych i wskazanych ścieżek. WebKit z Playwright nie potwierdza działania Safari. Próba powiększenia czcionki nie zastępuje rzeczywistego zoomu i czytnika ekranu. Do [odbioru G4](../deployment/g4-deployment-plan.md) pozostają dotyk, Safari, czytnik, powiększenie przeglądarki, ocena fokusów i rozmiarów celów w docelowym środowisku oraz użyteczność z użytkownikami. Nie wystawiono deklaracji pełnej zgodności WCAG.
