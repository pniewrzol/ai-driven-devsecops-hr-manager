# Mój profil

Każde aktywne konto HR może odczytać własny profil oraz edytować opcjonalny telefon i dodatkowy e-mail kontaktowy. Dane kontaktowe nie są identyfikatorami logowania. Imię, nazwisko, rola oraz adres logowania pozostają tylko do odczytu. Administrator bez rekordu pracownika również posiada profil.

API GET i PATCH /auth/profile wymaga aktywnej tożsamości. PATCH przyjmuje wyłącznie oba pola contact_phone i contact_email (null usuwa wartość). Żadne hasło nie trafia do API HR.

Przycisk zmiany hasła inicjuje akcję Keycloak UPDATE_PASSWORD z max_age=0, dokładnym redirect URI i PKCE. Publiczna konfiguracja proxy pozostaje bez zmian. Rzeczywista zmiana hasła, anulowanie akcji i ponowne logowanie wymagają odbioru na jednorazowym koncie testowym; nie zmieniać hasła współdzielonych kont QA bez aktualizacji sekretów.

Migracja 20261213_05 dodaje dwie opcjonalne kolumny do accounts bez usuwania danych. Przed aktualizacją wykonać kopię bazy. Nie stosować destrukcyjnego downgrade.
