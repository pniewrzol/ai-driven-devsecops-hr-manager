# Przywrócony panel HR — Keycloak + PostgreSQL

Ten zestaw zmian jest zależny od PR #16 (kalendarz i dane demonstracyjne)
i **nie zastępuje** Keycloak ani PostgreSQL. Starsze konto/hasło aplikacji
nie jest przywracane.

## Co i gdzie zarządzać

| Funkcja | Miejsce |
| --- | --- |
| Tworzenie użytkownika i ustawianie hasła | Keycloak, realm `hr` |
| Konta techniczne, `kc-admin` | Keycloak, realm `master` |
| Powiązanie UUID użytkownika Keycloak z kontem HR | Portal → Administracja → Powiąż konto Keycloak |
| Rola HR `ADMIN`/`MANAGER`/`EMPLOYEE` | Konto HR w PostgreSQL |
| Tworzenie pracowników i przydzielanie managera | Portal → Administracja |
| Historia zaakceptowanych/odrzuconych wniosków | Portal → Do zatwierdzenia |
| Kalendarz, limity, polskie dni wolne | Portal → Kalendarz |
| Jasny/ciemny motyw | Przełącznik na stronie logowania i w panelu, zapisywany w localStorage |

## Powiązanie nowego użytkownika

1. W Keycloak wybierz **realm `hr`**, nie `master`. Utwórz aktywnego
   użytkownika, ustaw e-mail i hasło zgodne z polityką Keycloak.
2. Skopiuj jego **User ID (UUID)**; nie używaj nazwy użytkownika ani adresu
   e-mail zamiast UUID.
3. Jeżeli to pracownik lub manager, najpierw dodaj go w portalu HR
   w sekcji Administracja → Pracownik.
4. W portalu otwórz Administracja → Powiąż konto Keycloak.
   Wpisz **ten sam e-mail**, UUID użytkownika, rolę HR oraz powiązanego
   pracownika (dla roli ADMIN pracownik jest opcjonalny).
5. Zapisz. Backend sprawdzi, czy UUID istnieje, konto jest aktywne,
   e-mail zgadza się z kontem HR, a powiązanie nie jest zajęte.
6. Zaloguj się do portalu przez Keycloak.

Nie kopiuj ani nie wpisuj hasła użytkownika do portalu administracyjnego HR.
**Uwaga:** istniejące powiązane konta demonstracyjne nie wymagają ponownego
tworzenia. Należy testować zmiany na osobnym, fikcyjnym użytkowniku.

## Testy manualne

- Jako `admin`: widoczna Administracja, 19 kont demonstracyjnych,
  18 pracowników i możliwość zmiany managera.
- Jako `manager.it`: brak zakładki Administracja, lista własnego
  zespołu oraz historia decyzji w „Do zatwierdzenia”.
- Jako `anna.kowalska`: brak dostępu do endpointu
  `GET /management/accounts` (403), brak cudzych wniosków.
- Przełącz jasny/ciemny motyw, odśwież stronę, wyloguj się i sprawdź,
  że preferencja została zachowana.
- Przy wniosku SICK sprawdź przesyłanie kilku **fikcyjnych**
  PDF-ów (maksimum 5 MiB na plik), otwieranie i usuwanie załączników
  przed finalizacją. Zatwierdzony/odrzucony wniosek nie pozwala usuwać PDF.
- Spróbuj podać datę końca wcześniejszą niż początek; formularz powinien
  wyświetlić polski komunikat przed wysłaniem.

## Uruchomienie gałęzi w osobnym worktree

Nie zmieniaj przypadkowo działającej gałęzi testowej.
Najpierw pobierz repozytorium i utwórz **kolejny worktree**:

```bash
git fetch origin
git worktree add ../hr-manager-restored -b test/restored-ui origin/fix/restore-admin-theme-ux-keycloak
```

**Uwaga na Docker Compose:** obie kopie projektu mogą używać tej samej
`COMPOSE_PROJECT_NAME=hr-calendar-test` i wtedy przełączą obraz
uruchomionego kontenera. Docker obrazy z tagiem `hr-leave-manager:local`
również są współdzielone przez projekty na jednym daemonie.
Przed testem zachowaj kopię ważnych danych i upewnij się, że nie
pracujesz na wersji produkcyjnej.

W istniejącym `hr-manager-test` z danymi demonstracyjnymi można też
po świadomym zatwierdzeniu zmian przejść na gałąź PR #17 przez Git;
**nie uruchamiaj** ponownie generatora `--apply`, bo dane już istnieją.
Wystarczy przebudować obraz aplikacji i ponownie uruchomić usługę `app`,
bez `down -v` i bez migracji, jeśli Alembic jest na `20261127_04`.

## Stan i ograniczenia

- Admin HR może utworzyć konto HR powiązane z **istniejącym** użytkownikiem Keycloak,
  ale nie tworzy konta w samym Keycloak ani nie ustawia hasła.
- Lista kont HR jest dostępna tylko administratorowi. Jej szczegóły
  nie zawierają hasła ani sekretów Keycloak.
- Przełącznik motywu działa wewnątrz portalu; własnego wyglądu
  strony logowania **Keycloak** nie zmienia.
- Testy jednostkowe i CI nie zastępują ręcznego testu w przeglądarce
  na lokalnych fikcyjnych danych.
