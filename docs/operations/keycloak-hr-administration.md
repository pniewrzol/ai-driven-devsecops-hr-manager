# Konta, role i panel administracyjny HR

W obecnej wersji **Keycloak służy do logowania**, a aplikacja HR sprawdza uprawnienia do danych. Obie usługi korzystają z oddzielnych baz PostgreSQL. Nie przywracamy starszego logowania hasłem bezpośrednio w aplikacji.

## Gdzie wykonujemy poszczególne czynności

| Czynność | Miejsce |
| --- | --- |
| Utworzenie użytkownika i ustawienie hasła | Keycloak, realm `hr` |
| Admin techniczny i konfiguracja Keycloak | Keycloak, realm `master` |
| Dodanie pracownika lub przypisanie managera | Portal HR → Administracja |
| Przypisanie roli `ADMIN`, `MANAGER` lub `EMPLOYEE` | Baza HR, przez uprawnione funkcje aplikacji |
| Powiązanie konta HR z użytkownikiem Keycloak | Portal HR → Administracja |
| Złożenie wniosku i przegląd kalendarza | Portal HR |

Konto w Keycloak nie daje samo w sobie dostępu do danych kadrowych. Potrzebne jest jeszcze aktywne konto HR powiązane z właściwym identyfikatorem użytkownika.

## Jak dodać użytkownika

1. W Keycloak wybieramy realm `hr`, tworzymy użytkownika i ustawiamy losowe hasło tymczasowe. Przekazujemy je właścicielowi przez zweryfikowany kanał.
2. Kopiujemy **User ID (UUID)** z Keycloak. Nie podstawiamy w to miejsce loginu ani adresu e-mail.
3. Jeżeli to pracownik lub manager, dodajemy pracownika w administracji portalu HR.
4. W portalu wybieramy funkcję powiązania konta Keycloak. Podajemy UUID, zgodny e-mail, rolę HR oraz pracownika (jeśli rola tego wymaga).
5. Przy pierwszym logowaniu użytkownik zmienia hasło, skanuje kod QR w aplikacji uwierzytelniającej i wpisuje kod TOTP. Po zalogowaniu sprawdzamy, czy portal wyświetla właściwe konto i rolę.

Nie przenosimy ani nie wpisujemy haseł Keycloak do aplikacji HR. Już powiązanych kont demo nie tworzymy ponownie.

## Aktualizacja istniejącego realmu do MFA

1. W oknie serwisowym wstrzymaj publiczny dostęp do portalu i realmu HR. Zachowaj dostęp operatorski. Zapisz bieżące powiązania przepływów, ustawienia klientów i politykę OTP oraz wykonaj zabezpieczoną kopię bazy Keycloak.
2. Sprawdź listę istniejących użytkowników i ich zarejestrowane urządzenia. Pozostaw aktywne tylko konta z zarejestrowanym OTP, którego właściciela potwierdzono. Konta bez OTP wyłącz na czas przełączenia. Sama akcja zmiany hasła nie potwierdza przygotowania konta.
3. W katalogu wydania uruchom polecenie poniżej z tym samym `COMPOSE_FILE` i plikiem środowiska, których używa wdrożenie. Polecenie odmawia przełączenia, jeśli aktywny użytkownik nie ma OTP. Przed zmianą przepływu usuwa sesje offline wszystkich klientów realmu `hr` i kończy sesje online. Nowe środowisko stosuje politykę podczas zwykłej konfiguracji.

   ```sh
   sh scripts/configure-keycloak-client.sh --activate-existing
   ```

4. Wdróż zgodny obraz aplikacji. Dla kont wyłączonych na czas przełączenia potwierdź tożsamość właściciela niezależnym kanałem, ustaw i przekaż mu nowe losowe hasło tymczasowe, a następnie włącz konto na czas nadzorowanej rejestracji. Sprawdź logowanie trzech ról, odrzucenie starych sesji online i offline oraz dostęp po odświeżeniu tokenu. Dopiero wtedy przywróć ruch publiczny.
5. Przy wycofaniu pozostaw ruch zamknięty. Przywróć poprzednie ustawienia minimalnego ACR i powiązanie przepływu, wdróż zgodną wersję aplikacji i ponownie unieważnij sesje. Zachowaj istniejące konta, powiązania i urządzenia.

## Utrata urządzenia

1. Potwierdź tożsamość zgłaszającego niezależnym kanałem. Zapisz identyfikator zgłoszenia, czas, użytkownika, operatora i wynik. Osoba z rolą HR `ADMIN` potrzebuje osobnego uprawnienia operatorskiego Keycloak do wykonania resetu.
2. Tymczasowo wyłącz użytkownika w realmie `hr` i zakończ wszystkie jego sesje (w tym dostęp offline, jeśli został przyznany). Usuń utracone urządzenie w zakładce Credentials. Jeśli użytkownik nie ma innego urządzenia, ustaw hasło tymczasowe, dodaj akcję `Configure OTP` i przekaż hasło zweryfikowanym kanałem.
3. Włącz konto na czas nadzorowanej rejestracji. Sprawdź, że stare tokeny i kody są odrzucane, a nowe urządzenie działa. Powiadom właściciela o zmianie.

Zdarzenia użytkowników i operatorów sprawdzaj w zakładce Events realmu `hr`. Zdarzenia użytkowników są przechowywane przez 30 dni. Szczegółowe kopie żądań w zdarzeniach administracyjnych są wyłączone. W zgłoszeniach i nagraniach pomijaj hasła, kody TOTP, kody QR, sekrety i tokeny.

## Co powinno działać

- ADMIN widzi konta i pracowników, może przypisywać managerów.
- MANAGER widzi wnioski swojego zespołu i historię decyzji.
- EMPLOYEE widzi tylko dostępne dla siebie dane.
- Jasny i ciemny motyw można zmienić w portalu; ustawienie jest zapamiętywane lokalnie.
- Wnioski `SICK` mogą mieć kilka PDF (maksymalnie 5 MiB na plik). Zmiany załączników są blokowane po zakończeniu wniosku.
- Formularze wyświetlają polskie komunikaty błędów.

Własna strona logowania Keycloak nie korzysta z motywu portalu. Panel HR nie służy do ustawiania haseł Keycloak.

## Testy i ograniczenia

Testujemy trzy role na **fikcyjnych kontach**, poprawne i niepoprawne powiązanie UUID, odmowę dostępu do cudzych danych, zmianę motywu oraz przesyłanie PDF. Przykładowy zestaw zawiera 19 kont i 18 pracowników — szczegóły w [opisie danych](keycloak-postgres-demo.md).

Działające środowisko aktualizujemy według [README](../../README.md). Nie resetujemy baz i nie uruchamiamy ponownie generatora kont, jeśli dane już istnieją.
