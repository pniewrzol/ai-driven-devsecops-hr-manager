# Plan wdrożenia MFA w portalu HR

Plan opisuje zakres wdrożenia oraz kryteria odbioru. Procedurę aktualizacji i odzyskiwania dostępu zawiera [instrukcja administracji Keycloak](../operations/keycloak-hr-administration.md).

## Proponowany zakres

Wszyscy użytkownicy portalu (`EMPLOYEE`, `MANAGER`, `ADMIN`) przy rozpoczęciu nowej sesji podają w Keycloak hasło i kod czasowy z aplikacji uwierzytelniającej (TOTP). Odświeżenie strony lub tokenu w trakcie ważnej sesji MFA nie wymaga kolejnego kodu. Po wylogowaniu lub wygaśnięciu sesji wymagamy obu składników ponownie.

Keycloak przechowuje i weryfikuje drugi składnik. Portal zachowuje OIDC Authorization Code z PKCE S256 i tokeny w pamięci. FastAPI nadal sprawdza podpis, wystawcę, odbiorcę, ważność i aktywność tokenu, a następnie powiązanie konta i lokalną rolę HR. Nie planujemy migracji bazy HR ani nowych formularzy logowania w portalu. `POST /auth/login` pozostaje wyłączony (410).

Zmiana dotyczy logowania ludzi w realmie `hr`. Zachowujemy komunikację techniczną klienta `hr-api` z Keycloak. Zabezpieczenie operatorów realmu `master` wymaga osobnego zadania, ponieważ skrypty instalacyjne używają tam konta administracyjnego. Przed zmianą w `master` trzeba rozdzielić dostęp ludzi i automatyzacji.

## 1. Potwierdzić działanie na Keycloak 26.8.2

Wersjonowany przepływ przeglądarkowy wymaga hasła na poziomie 1 i kodu OTP na poziomie 2. Klient `hr-portal` i pozostali klienci interaktywni, w tym konsola konta, mają minimalny ACR 2. FastAPI sprawdza dowód poziomu 2 w podpisanym tokenie dostępu portalu. Token portalu nie otrzymuje zakresu ról konsoli konta ani dostępu offline. Szczegóły ustawień opisuje [podręcznik Keycloak 26.8.2](https://www.keycloak.org/docs/26.8.2/server_admin/index.html).

- Włączyć `Configure OTP`. Zaproponowane parametry to 6 cyfr, okres 30 sekund, tolerancja jednego okresu i wyłączone ponowne użycie kodu. Zachować ochronę przed wielokrotnymi próbami. Sprawdzić synchronizację czasu.
- Potwierdzić, że użytkownik bez urządzenia musi zeskanować kod QR i potwierdzić konfigurację. Rozróżnić rejestrację od uwierzytelnienia. Jeżeli rejestracja nie potwierdza poziomu 2, wymusić logowanie ze świeżym kodem przed wydaniem dostępu do HR.
- Zweryfikować **token dostępu** dla `hr-api` po logowaniu, przy `check-sso` i po odświeżeniu. Proponowany kontrakt to podpisane `acr="2"` i `azp="hr-portal"`. Sprawdzić też sesję sprzed zmiany, niższy poziom żądany przez klienta i logowanie przez innych klientów OIDC. Zweryfikować ochronę operacji dodania i usunięcia urządzenia także w konsoli konta.

**Warunek przejścia** — testy potwierdzają, że wyłącznie sesja po MFA spełnia kontrakt. Jeśli sygnał znika po odświeżeniu lub pojawia się po samym haśle, poprawić przepływ i mapowanie przed wdrożeniem. Nie przypisywać stałego `acr` wszystkim tokenom klienta.

## 2. Zautomatyzować konfigurację nowych i istniejących środowisk

1. W `deploy/keycloak/hr-realm.template.json` zapisać ustawienia początkowe polityki OTP. Zachować wyłączone bezpośrednie logowanie hasłem przez klientów aplikacji.
2. Wspólny krok konfiguracji MFA tworzy lub weryfikuje przepływ, akcję rejestracji i ustawienia klientów. Keycloak sprawdza minimalny ACR klienta względem aktywnego przepływu realmu, więc skrypt najpierw aktywuje sprawdzony przepływ. W istniejącym środowisku cały krok wykonujemy przy wstrzymanym ruchu.
3. Uwzględnić `scripts/configure-keycloak-client.sh` oraz bezpośrednie wywołanie konfiguracji w `scripts/ci-smoke.sh`. Zapewnić osobną ścieżkę aktualizacji działającego środowiska bez ponownego tworzenia użytkowników. [Keycloak pomija istniejący realm podczas importu startowego](https://www.keycloak.org/server/importExport).
4. Uruchomić konfigurację dwukrotnie na nowej instalacji i na kopii dotychczasowego środowiska. Porównać aktywne ustawienia oraz potwierdzić zachowanie UUID, powiązań HR i wcześniej zarejestrowanych urządzeń.

## 3. Egzekwować poziom uwierzytelnienia w API i obsłużyć błędy

W `app/auth.py` dodać wspólną kontrolę potwierdzonego kontraktu w `get_identity_claims` po weryfikacji tokenu, przed przekazaniem danych do `require_user`. Porównać klienta z `KEYCLOAK_BROWSER_CLIENT_ID`. Odrzucać brakujące, błędnie sformatowane i niewystarczające wartości. Nie stosować tej kontroli do wewnętrznych wywołań administracyjnych z `app/keycloak_admin.py`.

| Sytuacja | Oczekiwane zachowanie |
| --- | --- |
| Token bez wymaganego potwierdzenia MFA lub od innego klienta | 401, brak danych HR, możliwość ponownego logowania |
| Prawidłowe MFA, konto nieaktywne, niepowiązane lub bez uprawnień | 403, bez zmiany lokalnych zasad dostępu |
| Brak możliwości weryfikacji w Keycloak | 503, brak dostępu |
| Publiczne `/auth/config` i `/health` | Dotychczasowe działanie |

W `app/web/app.js` odróżnić potrzebę ponownego uwierzytelnienia od awarii dostawcy. Po odrzuceniu słabej sesji wyczyścić stan lokalny i zaoferować jawne ponowne logowanie z wymuszeniem uwierzytelnienia. Wykluczyć pętlę automatycznych przekierowań. Sprawdzić rejestrację i logowanie przez `deploy/Caddyfile.remote` bez publicznego otwierania konsoli administracyjnej.

## 4. Przygotować rejestrację i odzyskiwanie dostępu

- **Pierwsza rejestracja.** Przed aktywacją potwierdzić tożsamość właściciela niezależnym kanałem. Uzgodnić nadzorowaną rejestrację istniejących kont i bezpieczne przekazanie jednorazowego hasła początkowego nowym użytkownikom. Konta bez drugiego składnika pozostawić zablokowane do czasu weryfikacji właściciela, aby znajomość starego hasła nie wystarczyła do zarejestrowania własnego urządzenia. Przydzielać indywidualne konta demonstracyjne.
- **Utrata urządzenia.** Po niezależnym potwierdzeniu tożsamości operator Keycloak unieważnia sesje, usuwa utracony składnik i wymaga ponownej rejestracji pod nadzorem. Sprawdzić odrzucenie starego tokenu, odświeżenia i starego kodu. Powiadomić właściciela ustalonym kanałem. Sama rola HR `ADMIN` nie uprawnia do resetowania MFA.
- **Audyt.** Rejestrować zdarzenie, czas, użytkownika, operatora i wynik. Wykluczyć hasła, kody, sekrety TOTP, QR i tokeny z logów, zgłoszeń i artefaktów CI. Opisać procedurę w [instrukcji administracji](../operations/keycloak-hr-administration.md) i uzupełnić [model zagrożeń](keycloak-threat-model.md) o przejęcie rejestracji oraz resetu. Zob. [zalecenia OWASP dotyczące MFA](https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html).

## 5. Testy odbiorowe i uruchomienie

| Miejsce | Kryterium odbioru |
| --- | --- |
| `tests/test_identity_auth.py` | Bez podmiany `get_identity_claims` sprawdzić prawidłowe i błędne `acr` oraz `azp`, token techniczny i odmowy na `/auth/me` oraz `/employees`. Zachować testy ról, odwołania tokenu i niedostępności dostawcy. |
| `tests/test_keycloak_live.py` | Zachować test introspekcji w jednorazowym realmie. Wykazać, że poprawny token uzyskany tam samym hasłem nie wystarcza do dostępu do HR. |
| `tests/keycloak-browser-smoke.sh`, `tests/test_keycloak_browser.cjs` | Na fikcyjnym koncie sprawdzić rejestrację, anulowanie, błędny, przeterminowany i ponownie użyty kod, poprawne logowanie, SSO, odświeżenie, wylogowanie i ponowne wyzwanie. Generować kody w pamięci testu. Zachować testy PKCE, PDF i braku wycieków. |
| `tests/e2e/remote-ui/fixtures.ts` | Sprawdzić trzy role na dedykowanych kontach QA. Sekrety TOTP pobierać z odrębnego magazynu sekretów testowych. Nie dodawać ich do plików z hasłami generowanych przez `scripts/provision_demo.py` i `scripts/provision_qa.py`. Wyłączyć utrwalanie ekranów i śladów logowania. |

**Kolejność wydania.** Najpierw przećwiczyć aktualizację, utratę urządzenia i wycofanie zmiany w izolowanym demo z przedstawicielem każdej roli. Przed przełączeniem zapisać konfigurację i wykonać zabezpieczoną kopię bazy Keycloak. Potwierdzić niezależny dostęp operatora. W oknie serwisowym ograniczyć ruch i wyłączyć konta bez OTP. Skrypt sprawdza przygotowanie kont, unieważnia wcześniejsze sesje online i offline oraz aktywuje politykę. Wdrożyć kontrolę API i portal. Przed przywróceniem ruchu sprawdzić odmowę dla starych sesji i udane logowanie wszystkich ról. Monitorować błędy logowania, blokady oraz odpowiedzi 401 i 503.

**Wycofanie.** Jeżeli hasło wystarcza do dostępu, odświeżenie traci potwierdzenie MFA lub użytkownicy nie mogą odzyskać dostępu, pozostawić ruch publiczny zamknięty. Przywrócić poprzednie powiązania przepływu i zgodną wersję aplikacji, zachowując urządzenia i konta. Ponownie unieważnić sesje. Wznowienie dostępu bez MFA wymaga jawnej decyzji właściciela systemu.
