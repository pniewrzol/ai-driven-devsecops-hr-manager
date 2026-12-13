# HR Leave Manager — plan przeprojektowania interfejsu

**Cel dla pracownika** — po zalogowaniu od razu widzi dostępny urlop, status ostatniego wniosku i przycisk „Złóż wniosek”. Manager może szybko rozpoznać, czy przegląda własne dane, czy sprawy zespołu. Administrator przed zapisem widzi, czyje dane zmienia.

![Projekt pulpitu pracownika na komputerze i formularza na telefonie](frontend-redesign.svg)

[Otwórz makietę w pełnym rozmiarze](frontend-redesign.svg). To dwa przykłady z fikcyjnymi danymi. Oba widoki mają działać w obu motywach. Błękitne tło poza oknami służy wyłącznie prezentacji.

## Kierunek projektu

Wzorujemy się na układzie aplikacji macOS z boczną nawigacją i na grupowaniu pól w ustawieniach iOS. W portalu zostają znak HR, polski język, kontrolki przeglądarki i obecny model uprawnień. Stosujemy zasady [Apple HIG](https://developer.apple.com/design/human-interface-guidelines/foundations) z `$apple-hig-frontend`. Wymiary i kolory poniżej są propozycją dla tego produktu.

### Co zmieniamy najpierw

| Obecny układ w kodzie | Proponowana zmiana | Jak ocenić rezultat |
|---|---|---|
| Nagłówek „Panel HR”, opis wersji demo, ostrzeżenie, etykieta „Pulpit”, tytuł i podtytuł poprzedzają dane. | Jeden duży tytuł, główna akcja i krótka informacja o fikcyjnych danych. Ostrzeżenie pozostaje widoczne również przy przesyłaniu PDF. | Przy 1280 × 800 widać saldo, przycisk i co najmniej trzy ostatnie wnioski bez przewijania. |
| Trzy osobne kafelki pokazują liczbę wniosków. Saldo znajduje się w kalendarzu. | Jeden panel z liczbą dostępnych dni, rokiem i limitem. Obok mniejsze zestawienie liczby wniosków. | Dni urlopu i liczby zgłoszeń mają własne etykiety, jednostki i zakresy czasu. |
| Tabele wyników mają minimalną szerokość 720 px, a część etykiet ma 10–12 px. | Na telefonie wiersz ma dwa poziomy tekstu i czytelne przejście do szczegółów. Tabele porównawcze zachowują nagłówki. | Przy 390 px widać rodzaj, termin i status bez przewijania w bok. Przy 320 px wiersz może rosnąć. |
| Przyciski w wierszach mają podobną wagę wizualną i używają samych ikon. | Szczegóły otwieramy z jednoznacznie opisanego przycisku. Decyzje „Zatwierdź” i „Odrzuć” mają tekst i kontekst osoby. | Każde działanie można rozpoznać bez najechania kursorem. |

Punktem wyjścia jest przegląd kodu wersji `8c8a326`. Powyższe kryteria wymagają sprawdzenia w przeglądarce podczas wdrożenia.

## System wizualny

Rozwijamy istniejące zmienne `--ui-*` w [redesign.css](../../app/web/redesign.css). Przy każdym komponencie sprawdzamy też wcześniejsze reguły [style.css](../../app/web/style.css). Usuwamy pokrywające się deklaracje po porównaniu obu motywów.

| Rola | Jasny | Ciemny |
|---|---|---|
| Tło / powierzchnia danych | `#F6F7FB` / `#FFFFFF` | `#101013` / `#202024` |
| Tekst główny / pomocniczy | `#18191E` / `#565F70` | `#FFFFFF` / `#B4B6C0` |
| Główny przycisk / napis | `#0062D5` / `#FFFFFF` | `#78B8FF` / `#071931` |
| Statusy na powierzchni danych | zegar `#975300`, akceptacja `#15734B`, odmowa `#B62634` | zegar `#FFD995`, akceptacja `#A6E2BA`, odmowa `#FFB4B8` |

- **Kolor i warstwy.** Niebieski prowadzi do działania lub zaznaczenia. Status ma ikonę i nazwę. Delikatnie zabarwione tło nawigacji oddziela ją od danych. Opcjonalne rozmycie tylko na pasku nad przewijaną treścią, z pełnym tłem przy braku obsługi lub ograniczonej przezroczystości. Formularze, tabele i kalendarz pozostają nieprzezroczyste. Zachować wybór motywu użytkownika i domyślną preferencję systemu.
- **Typografia.** Stos systemowy `system-ui`, bez zewnętrznych fontów. Odpowiedniki w `rem` dla tytułu 32 px, sekcji 20 px, treści 15–17 px i opisów 13–14 px. Wyrównane cyfry w saldzie i kolumnach. Zawijanie nazwisk i komunikatów. Największa liczba na pulpicie oznacza dostępne dni.
- **Odstępy i kształty.** Odstępy 4, 8, 12, 16, 24 i 32 px. Margines treści 32–40 px na komputerze i 16–20 px na telefonie. Promień grup 18–20 px, pól 10–12 px. Główna akcja ma zaokrąglone końce. Pozycje list rozdzielamy cienką linią z wcięciem.
- **Ikony.** Ujednolicić lokalne SVG z [index.html](../../app/web/index.html) i [app.js](../../app/web/app.js) na siatce 24 × 24, z kreską 1,8 i `currentColor`. Zastąpić tekstowe strzałki i symbole motywu. Ikony 18–22 px, przyciski dotykowe docelowo 44 × 44 px lub większe. Ikona dekoracyjna ukryta dla czytnika, przycisk ma polską nazwę.
- **Ruch.** Reakcja na naciśnięcie przez zmianę tła w 100–120 ms. Zachować 180 ms dla wysunięcia menu. Panel szczegółów może pojawić się w 180–220 ms. Bez animacji przeliczania salda, skakania wierszy i ciągłego pulsowania. Przy `prefers-reduced-motion` przejścia przestrzenne znikają. Fokus i obsługa klawiatury działają również po przerwaniu animacji.

## Przebieg pracy i ekrany

### 1. Wejście i nawigacja

Na ekranie logowania umieścić znak HR, nazwę aplikacji, przycisk „Zaloguj się” i zmianę motywu. Wyraźnie rozdzielić sprawdzanie sesji, oczekiwanie na logowanie i błąd z możliwością ponowienia. Logowanie i MFA pozostają po stronie Keycloak.

Na szerokim ekranie użyć bocznego panelu 220–244 px. Na dole umieścić motyw oraz przycisk konta z rolą. Po otwarciu konta pokazać pełny e-mail i „Wyloguj”. Dla managera i administratora zostawić widoczny wybór osoby przy tytule odpowiednich ekranów. Wyraźnie odróżnić osobę zalogowaną od wybranego pracownika. Nie przenosić automatycznie wyboru z pulpitu do osobnych filtrów ewidencji lub kalendarza.

Przy szerokości do 800 px zachować wysuwane menu. Po otwarciu przenieść fokus do bieżącej pozycji, zablokować obsługę tła i udostępnić zamknięcie przyciskiem oraz Escape. Po zamknięciu wrócić do przycisku menu, a po wyborze sekcji do jej nagłówka. Sprawdzić zmianę szerokości przy otwartym menu.

### 2. Pulpit i nowy wniosek

**Saldo.** Pobrać bieżący rok i wybraną osobę przez istniejące [GET /calendar/balance](../../app/routes/calendar.py) z parametrami `year` i `employee_id`. Oprzeć widok na polach zwracanych przez [serwer](../../app/leave_balances.py). Pierścień pokazuje udział dostępnych dni w limicie. Obok widnieje tekst, np. „14 z 26 dni”, „10 dni zatwierdzonych”, „2 dni oczekujące”. Przy zerowym limicie pominąć pierścień. Brak danych, błąd z „Ponów” i zero dni to trzy różne stany. Pokazywać liczniki i listę nawet przy błędzie salda. Przy zmianie osoby wyczyścić poprzednie saldo i ignorować spóźnione odpowiedzi.

**Lista.** Zachować trzy liczniki wszystkich rodzajów wniosków dla wybranej osoby i pięć ostatnich zgłoszeń. „Zobacz wszystkie” prowadzi do ewidencji z widocznym zakresem. W pustym stanie wskazać pierwszy krok, jeśli rola pozwala złożyć wniosek. Po otwarciu szczegółów zapewnić dostęp do dotychczasowych operacji PDF zgodnie z uprawnieniami.

**Formularz.** Na komputerze ograniczyć szerokość do około 680 px. Na telefonie układać pola w jednej kolumnie do 560 px. Kolejność jak na makiecie, z opcjonalnymi PDF po datach tylko dla zwolnienia lekarskiego. Przy błędnym zakresie zachować daty, powiązać komunikat z polem końcowym i usunąć błąd po korekcie. Jeśli nie wolno wysłać wniosku dla wskazanej osoby, wyjaśnić przyczynę przy przycisku.

Podczas zapisu zabezpieczyć przed ponownym wysłaniem. Rozdzielić błąd zapisu od częściowego sukcesu, np. „Zapisano wniosek #128. Nie dodano jednego pliku.” Pozwolić ponowić dodanie dokumentu do istniejącego numeru. Zachować limit 5 MiB na plik i ostrzeżenie o fikcyjnych danych. Klawiatura ekranowa nie może zasłaniać aktywnego pola.

### 3. Ewidencja, kalendarz i zespół

| Widok | Projekt i warunek odbioru |
|---|---|
| Wnioski | Na wierzchu status i „Filtry” z liczbą aktywnych kryteriów. Reszta w rozwijanej grupie. Zachować osobę, typ, obie daty, sortowanie, kierunek, rozmiar strony i reset. Rozróżnić pustą listę od braku wyników po filtracji. |
| Kalendarz | Na górze miesiąc, poprzedni i następny miesiąc oraz wybór zakresu. Na dużym ekranie szczegóły obok siatki, na małym pod nią. Zachować [pierwszeństwo dnia wolnego, pełne kolory pól, oznaczenie mieszane i ostrzeżenie o 100 wynikach](../features/leave-calendar-and-limits.md). Dodać symbol i pełną nazwę dostępną z datą, statusem i liczbą zgłoszeń. Oddzielnie pokazać dziś, wybór i fokus. |
| Do zatwierdzenia | Kolejka z imieniem, rodzajem i terminem przed decyzją. Odrzucenie wymaga czytelnego wskazania osoby i wniosku. Po udanej decyzji ogłosić wynik i przenieść fokus na następną pozycję lub stan pusty. Historia ma własną paginację. |
| Dostępność zespołu | Wybrany dzień i sześć liczników w zwartej grupie. Poniżej lista osób z opisem planowanej dostępności. Zachować informację, że aplikacja nie śledzi obecności. |
| Administracja | Grupować pracowników, powiązania kont i przypisania managerów. Dni wolne oraz limity pozostają w kalendarzu administratora. Przy zapisie pokazać osobę, rok i zakres zmiany. Osobno opisać działanie dotyczące całej organizacji. |

## Kolejność wdrożenia

| Etap | Zakres | Warunek przejścia dalej |
|---|---|---|
| 1. Punkt odniesienia | Zrzuty obu motywów dla trzech ról, spis widocznych akcji, selektorów i zachowań. | Każda dotychczasowa akcja ma wskazane miejsce w nowym układzie. |
| 2. Wspólne elementy | Zmienne, kontrolki, nawigacja i konto w `redesign.css`, `index.html`, `app.js`. | Logowanie, zmiana motywu, przejścia i wylogowanie działają na telefonie i komputerze. |
| 3. Pierwszy pełny przepływ | Pulpit → formularz → zapis → szczegóły. Porównać efekt z makietą przed rozwijaniem pozostałych ekranów. | Saldo i liczniki zgadzają się z API. Ponowienie dodania PDF nie tworzy drugiego wniosku. |
| 4. Pozostałe widoki | Ewidencja i kalendarz w `leave-ui.js`, decyzje w `app.js`, zespół i administracja w `team-ui.js` i `admin-ui.js`. | Filtry, paginacja, dostępne operacje i ograniczenia ról przechodzą testy regresji. |
| 5. Odbiór | Porównanie z punktem odniesienia, korekty i usunięcie zbędnych reguł CSS. | Poniższe wyniki są zapisane dla konkretnej wersji wraz z lukami w testach. |

### Lista kontrolna odbioru

- **Automatyzacja.** Zachować identyfikatory i `data-section` sprawdzane przez [testy struktury](../../tests/test_frontend_structure.py) oraz liczniki z [FE03](../../tests/e2e/remote-ui/smoke.spec.ts). Jeśli wylogowanie przejdzie do menu konta, zaktualizować test tak, aby najpierw otwierał to menu. Uruchomić testy portalu, formularzy, kalendarza, zespołu i administracji oraz testy przeglądarkowe na fikcyjnych danych.
- **Układ.** Sprawdzić 320, 390, 560, 800, 1024 i 1440 px, również tuż po obu stronach progów 560 i 800. Zweryfikować długie polskie nazwy, powiększenie tekstu do 200%, pustą i pełną listę oraz brak przewijania całej strony w poziomie.
- **Dostępność.** Sprawdzić klawiaturę, VoiceOver z Safari i dotyk. Zgodnie z [WCAG 2.2](https://www.w3.org/TR/WCAG22/) mierzyć kontrast tekstu zwykłego 4,5:1, dużego 3:1 oraz istotnych elementów sterowania 3:1 tam, gdzie kryteria mają zastosowanie. Sprawdzić fokus, komunikaty po zapisie, tryb ograniczonego ruchu i nieprzezroczyste tło.
- **Role i awarie.** Przetestować zmianę osoby podczas ładowania, brak przypisania, odmowę dostępu, wygaśnięcie sesji, awarię pobierania salda, częściowy błąd PDF i ponowną próbę. Sprawdzić, czy po zmianie konta nie widać danych poprzedniej osoby.
