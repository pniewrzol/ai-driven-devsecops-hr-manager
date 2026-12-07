# Raport z testów Playwright — HR Leave Manager

**Data:** 7 grudnia 2026 r.  
**Wynik:** 10 PASS, 1 FAIL, 0 SKIP; 11 scenariuszy, czas przebiegu ok. 6,1 s.  
**Zakres:** portal w przeglądarce, API FastAPI i izolowana baza SQLite z fikcyjnymi danymi.  
**Środowisko:** Windows, Microsoft Edge 158.0.4370.61 (silnik Chromium, headless), Playwright 1.62.1, Node.js 24.22.3, Python 3.12.14. FastAPI 0.165.2, SQLAlchemy 2.1.10 i ReportLab 5.1.3 różniły się od wersji przypiętych w projekcie. Test wykonano lokalnie, bez Compose i bez obrazu kontenera.

**Identyfikacja wersji:** dostarczony katalog nie zawierał metadanych Git, więc nie dało się ustalić SHA commita. Dla identyfikacji istotnych plików: SHA-256 `app/web/app.js`: `5acb431c7223dc6722c0cd947ee0570f19bc294aa4efb784bf51f257c9a424c8`; `tests/e2e/portal.test.cjs`: `b87cb84534e07862aa0ee3d236fd6b383dcb2b8d438d4632f755e0814b92946c`; `tests/e2e/server.py`: `ce8a247cfa4f52fb16e00b71626554626d52d6cdec9e36ca620090f00cc43bef`.

## Metoda i ograniczenia

Testy korzystały z prawdziwego interfejsu oraz kodu API i zapisywały dane do nowej, tymczasowej bazy SQLite. Keycloak zastąpiono testowym adapterem i fikcyjną tożsamością na serwerze. Weryfikowano uprawnienia aplikacji HR, ale **nie** prawdziwy proces logowania, PKCE, podpis i odświeżanie tokenów, wylogowanie SSO, Keycloak, TLS, PostgreSQL ani infrastrukturę Docker. Fikcyjny załącznik PDF wygenerowano na potrzeby testu. Scenariusze E04–E06 współdzielą dane w kolejności wykonania.

Testowane role: EMPLOYEE, MANAGER i ADMIN. Widok mobilny sprawdzono w rozdzielczości 390 × 844; pozostałe testy w 1280 × 900. Kontrola dostępu w E01 i E07 to żądania API wykonane przez klienta Playwright, pozostałe czynności wykonywano w interfejsie przeglądarki.

## Wyniki scenariuszy

| ID | Rola | Scenariusz | Wynik |
|---|---|---|---|
| E01 | Brak | Ekran portalu bez pola hasła; API `/auth/me` bez tokenu zwraca 401 | PASS |
| E02 | EMPLOYEE | Nawigacja zależna od roli i załadowanie kalendarza | PASS |
| E03 | EMPLOYEE | Błędna kolejność dat powoduje komunikat i nieważność pola | PASS |
| E04 | EMPLOYEE | Utworzenie wniosku urlopowego i widoczność na liście | PASS |
| E05 | EMPLOYEE | Pokrywający się wniosek odrzucony z HTTP 409 i komunikatem | PASS |
| E06 | MANAGER | Zatwierdzenie wniosku podwładnego i widoczność w historii | PASS |
| E07 | EMPLOYEE | Próba zmiany statusu wniosku przez API odrzucona z HTTP 403 | PASS |
| E08 | ADMIN | Dodanie pracownika i automatyczna aktualizacja listy | **FAIL** |
| E09 | EMPLOYEE | Otwarcie mobilnego menu i zamknięcie klawiszem Escape | PASS |
| E10 | EMPLOYEE | Zmiana motywu zachowana po odświeżeniu | PASS |
| E11 | EMPLOYEE | Utworzenie zwolnienia, zapis PDF i odczyt tych samych bajtów w oknie przeglądarki | PASS |

## Zgłoszenie E08 — nieaktualna lista pracowników

**Waga:** średnia, propozycja testera. **Rola:** ADMIN.  
**Kroki:** otworzyć Administrację, wybrać „+ Pracownik”, podać fikcyjne dane i zapisać.  
**Oczekiwano:** nowa osoba jest od razu widoczna w tabeli „Pracownicy i przypisania”.  
**Wynik:** serwer zwrócił HTTP 201 i portal wyświetlił komunikat o dodaniu, lecz tabeli nie zaktualizowano. Po przejściu na Pulpit i ponownym wejściu do Administracji pracownik pojawił się w tabeli. Dane zostały zapisane; niezgodność dotyczy odświeżenia widoku.  
**Dowód:** asercja E08 w surowym raporcie TAP. Potencjalny punkt naprawy: obsługa `employeeForm` w `app/web/app.js` odświeża dane portalu, ale nie odświeża tabeli administracyjnej przez `adminUI.refresh()`.

## Niewykonane i dalsza weryfikacja

- **BLOCKED:** rzeczywisty test Keycloak i stosu Compose — Docker nie był dostępny w tym środowisku. Istniejący test projektu `tests/test_keycloak_browser.cjs` należy uruchomić w odizolowanym środowisku według instrukcji projektu.
- **Niewykonane:** Firefox, pozostałe szerokości ekranu, pełny zakres RBAC/IDOR, wszystkie warianty PDF, produkcyjna konfiguracja TLS, PostgreSQL, CI oraz skanowanie bezpieczeństwa. Ten raport nie stanowi pełnej akceptacji produktu ani decyzji o publikacji.
- Tester dostarczył kod testów i instrukcję; oryginalny przebieg poprzedza poprawki PR #54. Surowy wynik jest dołączony jako `wynik-e2e.tap`. Program testowy celowo używa nieprodukcyjnego serwera i nie wolno wystawiać go do sieci.

Przerwany przebieg pozostawił lokalne katalogi tymczasowe zawierające fikcyjne dane. Ostatni pełny przebieg poprawnie posprzątał swoje dane.

**Archiwum:** wynik 10/11 dotyczy dostarczonego katalogu o nieustalonym SHA, nie późniejszego PR. Raport nie jest dowodem ponownego zaliczenia testów.
