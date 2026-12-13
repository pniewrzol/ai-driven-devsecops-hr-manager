# Administracja kontami HR

Etap B. Administrator edytuje imię i nazwisko pracownika, rolę, aktywność HR oraz telefon i e-mail kontaktowy konta. Adres logowania, powiązanie tożsamości i przypisanie konta do pracownika nie są edytowalne tym API. Zmiana loginu i reset hasła wymagają osobnego etapu IAM.

Endpointy PATCH /management/accounts/{id}, PATCH /management/employees/{id} oraz GET /management/audit są ograniczone do ADMIN. Dezaktywacja blokuje kolejne żądania HR, nie wyłącza sesji Keycloak. Reaktywacja sprawdza istniejącą tożsamość. Nie można zablokować lub zdegradować własnego administratora ani zdegradować lub zablokować managera posiadającego podwładnych. Przypisania i edycja kont są serializowane blokadami rekordów PostgreSQL. Zakaz przypisania własnego managera do siebie.

Audyt edycji i przypisania managera zapisuje identyfikator wykonawcy i celu, czas UTC oraz nazwy zmienionych pól w tej samej transakcji. Nie przechowuje wartości danych kontaktowych, haseł ani tokenów. Widok pokazuje ostatnie 100 operacji. Nie jest to jeszcze odporny na manipulację zewnętrzny rejestr ani pełny audyt wszystkich operacji IAM.

Migracja 20261213_06 dodaje tabelę account_audit. Skrypty wdrożeniowe wymagają nowej wersji schematu i nadal blokują automatyczną migrację istniejących baz. Przed aktualizacją wykonać backup i kontrolowaną migrację.
