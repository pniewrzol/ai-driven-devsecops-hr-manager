# Starszy podział baz danych — archiwum Fazy 3

**Uwaga:** ten dokument opisuje etap projektu sprzed wprowadzenia Keycloak. Zostawiamy go, ponieważ pokazuje, jak zmieniała się architektura. Nie jest to instrukcja uruchomienia aktualnej aplikacji.

## Dlaczego wtedy rozdzieliliśmy dane

Po uwagach prowadzącego chcieliśmy oddzielić logowanie od danych kadrowych. W tej wersji:
- w SQLite trzymaliśmy pracowników, wnioski i informacje o załącznikach;
- w PostgreSQL Auth przechowywaliśmy konta użytkowników, hashe haseł i sesje;
- pliki PDF znajdowały się w osobnym wolumenie;
- aplikacja FastAPI korzystała z dwóch połączeń bazodanowych.

Przy tej architekturze trzeba było pamiętać, że klucze z różnych baz nie mają między sobą zwykłych relacji FK. Bardzo ważne były też spójne kopie obu baz i plików PDF.

## Jakie były trudności

Migracja starej SQLite wymagała zachowania identyfikatorów pracowników i kont. Błąd w mapowaniu mógł prowadzić do przypisania wniosku do niewłaściwego użytkownika. Backup musiał obejmować wszystkie magazyny z tego samego momentu.

W tym etapie mieliśmy jeszcze własny mechanizm haseł i sesji aplikacji. To rozwiązanie zostało później zastąpione przez Keycloak.

## Co obowiązuje teraz

W aktualnej wersji:
- Keycloak zajmuje się hasłami i logowaniem użytkowników;
- **PostgreSQL HR** przechowuje dane kadrowe i role;
- **PostgreSQL Keycloak** przechowuje konta i konfigurację logowania;
- FastAPI weryfikuje tokeny i dostęp do danych;
- pliki PDF nadal są w osobnym wolumenie.

Aktualne instrukcje znajdziesz w [README](../../../README.md) i [obsłudze systemu](../../operations/local-operations.md).

**Nie uruchamiamy już historycznych skryptów migracji lub resetu SQLite/Auth na obecnym środowisku testowym.** Starsze szczegółowe polecenia można odtworzyć z historii Git, ale nie powinny być używane do bieżącego uruchamiania portalu.
