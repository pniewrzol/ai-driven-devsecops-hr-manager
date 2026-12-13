# Powiadomienia wewnętrzne

Prywatna skrzynka każdego konta, licznik nieprzeczytanych, paginacja i oznaczanie pojedynczych lub wszystkich widocznych do chwili pobrania zdarzeń. Odpytywanie licznika co 30 sekund podczas aktywnej sesji, bez poczty i WebSocketów.

Zdarzenia: złożenie i wycofanie wniosku, decyzja managera, prośba o cofnięcie i decyzja o cofnięciu, zmiana limitu, roli i przypisania managera oraz potwierdzona operacja UPDATE_PASSWORD. Powiadomienia nie zawierają nazwisk, typu choroby, uzasadnienia, dokumentów ani tokenów. Szczegóły pozostają w widokach chronionych aktualnym RBAC. Administrator nie ma dostępu do skrzynek innych kont.

Zapis zdarzeń biznesowych odbywa się w tej samej transakcji PostgreSQL. Operacja IAM nie jest atomowa z Keycloak; powiadomienie powstaje razem z audytem sukcesu po odpowiedzi dostawcy. Brak backfill historycznych zdarzeń.

Migracja 20261213_08 dodaje tabelę notifications. Istniejące wdrożenia wymagają chronionej kopii zapasowej i jawnej migracji właściciela bazy przed uruchomieniem nowego obrazu. Nie kasować wolumenów. Polityka retencji i testy pełnego interfejsu pozostają do odbioru końcowego.
