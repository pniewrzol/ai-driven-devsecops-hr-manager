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

1. W Keycloak wybieramy realm `hr`, tworzymy aktywnego użytkownika i ustawiamy jego hasło.
2. Kopiujemy **User ID (UUID)** z Keycloak. Nie podstawiamy w to miejsce loginu ani adresu e-mail.
3. Jeżeli to pracownik lub manager, dodajemy pracownika w administracji portalu HR.
4. W portalu wybieramy funkcję powiązania konta Keycloak. Podajemy UUID, zgodny e-mail, rolę HR oraz pracownika (jeśli rola tego wymaga).
5. Zapisujemy i sprawdzamy logowanie. Backend weryfikuje powiązanie i zgodność danych.

Nie przenosimy ani nie wpisujemy haseł Keycloak do aplikacji HR. Już powiązanych kont demo nie tworzymy ponownie.

## Co powinno działać

- ADMIN widzi konta i pracowników, może przypisywać managerów.
- MANAGER widzi wnioski swojego zespołu i historię decyzji.
- EMPLOYEE widzi tylko dostępne dla siebie dane.
- Jasny i ciemny motyw można zmienić w portalu; ustawienie jest zapamiętywane lokalnie.
- Wnioski `SICK` mogą mieć kilka PDF (maksymalnie 5 MiB na plik). Zmiany załączników są blokowane po zakończeniu wniosku.
- Formularze wyświetlają polskie komunikaty błędów.

Własna strona logowania Keycloak nie korzysta z motywu portalu. Panel HR nie służy do ustawiania haseł Keycloak.

## Testy i ograniczenia

Testujemy trzy role na **fikcyjnych kontach**, poprawne i niepoprawne powiązanie UUID, odmowę dostępu do cudzych danych, zmianę motywu oraz przesyłanie PDF. Przykładowy zestaw zawiera 19 kont i 18 pracowników — szczegóły w [opisie danych](DEMO_KEYCLOAK_POSTGRES_PL.md).

Działające środowisko aktualizujemy według [README](../../README.md). Nie resetujemy baz i nie uruchamiamy ponownie generatora kont, jeśli dane już istnieją.
