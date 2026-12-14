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
