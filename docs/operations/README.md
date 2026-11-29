# Uruchamianie i eksploatacja

- [Lokalne uruchomienie, aktualizacja, logi i kopie](local-operations.md)
- [Administracja kontami HR / Keycloak](keycloak-hr-administration.md)
- [Przygotowanie fikcyjnego zestawu demo](keycloak-postgres-demo.md)

**Nie używaj** `docker compose down -v` na istniejącej instalacji. Zachowuj rzeczywistą nazwę `COMPOSE_PROJECT_NAME` i wykonuj backup trzech magazynów: bazy HR, bazy Keycloak i załączników.
