# G4.2/G4.3 — procedura operacyjna (draft)

Nie wykonywać na działającej VM przed akceptacją próby na odizolowanym klonie. Narzędzia z PR pobrać do osobnego checkoutu; nie zmieniać checkoutu działającego środowiska przed backupem. Zakres: dane fikcyjne. Wydanie aplikacji zatwierdzać na podstawie Publish i Summary na main, nie SHA PR.

## Przygotowanie

1. Uzgodnić okno, RPO/RTO, dostęp do konsoli Proxmox i wyłączyć zewnętrzne zapisy oraz publikację (tunel/proxy). Zweryfikować brak alternatywnej drogi zapisu.
2. Zabezpieczyć pełny backup VM ze wszystkimi dyskami na niezależnym repozytorium kopii; zweryfikować szyfrowanie i dostęp do klucza. Przygotować odizolowany klon bez tunelu, bez konfliktu IP, bez dostępu do produkcyjnej sieci.
3. Uruchomić status i preflight. Manifest musi pochodzić z udanego CI na main. Pobrać obrazy przez preflight --pull --override NOWY_PLIK; nie nadpisywać istniejącego override. Zapisać manifest i override. Po przełączeniu checkoutu umieścić zweryfikowany override pod nazwą .g4-images.json (lokalny plik poza Git); wszystkie narzędzia G4 korzystają z tej samej konfiguracji. Nie wykonywać zwykłego compose up bez override.
4. Sprawdzić dostępne miejsce (obrazy, oba dumpy, pliki, archiwa oraz eksport); przygotować zaszyfrowany system plików poza checkoutem. Nie zapisywać kopii na niezaszyfrowanym nośniku.

## Backup i eksport

- hrctl backup DEPLOYMENT NEW_BACKUP --confirm-offline zatrzymuje app, Keycloak i Caddy. Nie przywraca publikacji automatycznie.
- hrctl verify-backup BACKUP kontroluje kompletność i sumy. Nie potwierdza odtworzenia ani autentyczności.
- hrctl encrypt BACKUP AGE_RECIPIENT NEW_FILE tworzy plik age z kluczem publicznym odbiorcy. Zachować prywatny klucz oddzielnie. Skopiować plik poza host i sprawdzić decryption na izolowanej VM. Nie usuwać źródła automatycznie.
- Kopia logiczna nie zastępuje pełnego backupu VM. Nie wgrywać SQL globals bez przeglądu ról istniejących w docelowym klastrze.

## Restore / rollback — metoda pełnej VM

W pierwszym wdrożeniu stosujemy pełne odtworzenie VM jako ścieżkę powrotu, nie automatyczne odtwarzanie nad działającymi wolumenami. Z kopii wykonanej przy zatrzymanych zapisach odtworzyć wszystkie dyski na osobną VM. Przed startem odłączyć interfejs sieciowy albo podłączyć wyłącznie izolowany bridge; bez aktywnego tunelu i dostępu do sieci produkcyjnej. Po starcie zweryfikować obrazy, schemat, oba DB, role, pliki PDF, CA, IAM i logowanie. Dopiero wtedy przećwiczyć migrację na klonie. Zanotować czas i wynik. Przy rollbacku wyłączyć błędną instancję, zachować jej stan, rozliczyć ewentualne nowe zapisy, uruchomić sprawdzoną kopię po decyzji operatora. Nigdy nie uruchamiać obu instancji z tym samym IP w tej samej sieci. Nie stosować down -v ani downgrade samej aplikacji.

## Aktualizacja — kontrolowana, najpierw klon

Wersja źródłowa 20261127_04; cel 20261213_08. Przed zmianami potwierdzić kompatybilność wersji silników, zachować istniejące CA, role i sekrety. Po kopii i próbie odtworzenia przełączyć checkout do zatwierdzonego SHA w trybie detached, bez kasowania plików lokalnych. Ustawić HR_IMAGE_TAG na ten sam SHA w .env; używać zawsze jawnego projektu hr-manager-remote-demo, compose.remote-demo.yaml i wygenerowanego override .g4-images.json. Nie używać bootstrapu demo. Dodać brakujący sekret IAM przez istniejący create-local-secrets.sh (po potwierdzeniu standardowych ścieżek i istniejących sekretów); nadać ACL UID 10001 i UID 1000 przez `sudo docker compose --env-file .env -p hr-manager-remote-demo -f compose.remote-demo.yaml -f .g4-images.json config --format json | sudo python3 scripts/local-secret-acl.py`. Nie rotować sekretów. Sprawdzić konfigurację Compose i wolumeny przed startem. Od wydania P2 Keycloak musi mieć dostęp do czterech zamontowanych sekretów jako UID 1000 i startuje bez roota; PostgreSQL zachowuje minimalne capabilities do inicjalizacji i zmiany UID, Caddy tylko NET_BIND_SERVICE. Wszystkie usługi mają no-new-privileges.

Uruchomić bazy po sprawdzeniu kompatybilności. Wykonać migrację przez jednorazowy kontener app z montowanym sekretem hr_owner, zgodnie z mechanizmem alembic upgrade head w deploy-remote-demo.sh, bez seedowania. Sprawdzić rewizję i uprawnienia hr_app. Uruchomić Keycloak, Caddy i wykonać istniejące configure-keycloak-client.sh w tym samym projekcie i z tym samym override (COMPOSE_FILE, COMPOSE_PROJECT_NAME, jawny env-file dla poleceń compose). Nie aktywować MFA dla nieprzygotowanych użytkowników. Uruchomić app. Wykonać hrctl verify DEPLOYMENT MANIFEST SHA OVERRIDE; następnie lokalny TLS, blokady administracji, testy logowania i PDF. Zatrzymać przy dowolnej rozbieżności, pozostawić publikację odłączoną, wykonać rollback z przetestowanej kopii VM.

## Ograniczenia

hrctl update/restore/rollback celowo nie wykonują operacji automatycznie; wymagają powyższej procedury i decyzji operatora. Nie ma jeszcze dowodu próby odtworzenia konkretnej VM, integracyjnego testu nowego skryptu backupu ani udanej migracji konkretnego starego zestawu danych. Nie oznaczać G4 jako zamkniętego. Szyfrowanie age wymaga zainstalowanego narzędzia i osobnego klucza. Sumy SHA-256 nie są podpisem.
