# Bezpieczeństwo kont Keycloak

Portal pozwala użytkownikowi przeglądać i kończyć własne sesje. Administrator może dodatkowo zarządzać sesjami powiązanych kont HR i dodać akcję UPDATE_PASSWORD bez dostępu do hasła. Nie usuwa istniejących required actions ani MFA. Akcja zmiany hasła nie jest wysłaniem e-maila i sama nie kończy sesji; administrator może osobno unieważnić sesje.

Oddzielny klient hr-iam-admin używa sekretu plikowego i client_credentials. Klient hr-api pozostaje bez zmian. Wbudowane role view-users i manage-users są szersze od operacji portalu; nie jest to izolacja uprawnień na poziomie pojedynczego endpointu Keycloak. Dalsza redukcja wymaga sprawdzenia fine-grained admin permissions. Admin API nadal nie jest publikowane przez publiczny origin.

Audyt zapisuje intencję przed operacją i wynik po niej. Brak wyniku lub uncertain oznacza konieczność weryfikacji w IAM, ponieważ HTTP i PostgreSQL nie tworzą wspólnej transakcji.

Aktualizacja istniejącego środowiska wymaga utworzenia nowego sekretu, uprawnień odczytu UID 10001, odtworzenia kontenerów z nowym montowaniem sekretu oraz uruchomienia scripts/configure-keycloak-client.sh. Nie usuwać wolumenów. Przed aktualizacją wykonać kopię baz oraz sekretów. Testy rzeczywistego Keycloak i kontrola grantów są obowiązkowe przed wdrożeniem.
