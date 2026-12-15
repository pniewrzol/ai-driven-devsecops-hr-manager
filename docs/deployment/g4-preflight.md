# G4.1–G4.2 — audyt i przygotowanie wdrożenia

Stan 15.12.2026. Baza audytu: main 710a877. PR #77 pozostaje otwarty; nie jest to zgoda na jego scalenie ani wdrożenie. Zakres: wyłącznie fikcyjne dane demonstracyjne.

## Ustalenia
| ID | Stan repozytorium | Działanie / dowód |
|---|---|---|
| G4-R01 | deploy-remote-demo.sh jest bootstrapem, sprawdza liczebność zestawu demo, modyfikuje .env i konfigurację IAM | Nie stosować do aktualizacji istniejących danych |
| G4-R02 | Instrukcja aktualizacji wyłącznie app, wspólny HR_IMAGE_TAG może zmienić później cały stos | Dedykowana procedura aktualizacji wszystkich usług |
| G4-R03 | Rollback ręczny, zależny od zgodności schematu i dostępności obrazów | Zachować faktyczne obrazy i konfigurację każdego serwisu |
| G4-R04 | Compose używa tagów SHA, pull_policy always | Po #77 sprawdzić format manifestu, przygotować override z digestami |
| G4-R05 | CI sprawdza izolowane odtworzenie obu baz i pliku | Osobny backup i restore rzeczywistej instalacji, pomiar RPO/RTO |
| G4-R06 | IPAM rozdziela adres Caddy i pulę dynamiczną | Odczytać działające sieci, sprawdzić restart |
| G4-R07 | Porty baz i IAM niepublikowane w Compose | Zweryfikować rzeczywiste porty, CHR i firewall hosta |
| G4-R08 | Healthchecki oraz wewnętrzna readiness | Monitoring dostępności, wieku kopii i zasobów |
| G4-R09 | Prywatne CA i dwa listenery Caddy | Retest TLS oraz publicznych blokad administracji |
| G4-R10 | restart unless-stopped | Test autostartu VM i usług |

## Inwentaryzacja bez zmian
W istniejącym checkout Remote Demo uruchomić scripts/g4-inventory.sh (można skopiować sam skrypt z gałęzi G4 do katalogu scripts; nie przełączać działającego checkoutu). Skrypt nie zatrzymuje usług, nie pobiera obrazów, nie zmienia konfiguracji ani nie wypisuje zawartości sekretów. Wymaga działającego Docker i dostępu operatora. Starsza aplikacja może nie mieć modułów readiness/attachment_audit; ich brak jest wynikiem otwartym, nie powodem do uruchamiania bootstrapu. Przed przekazaniem raportu usunąć informacje o prywatnej adresacji, jeśli odbiorca nie jest uprawniony.

Na Proxmox sprawdzić konfigurację VM, wszystkie dyski, politykę backupu, autostart, mosty i izolację sieci. Na CHR sprawdzić aktualne reguły INPUT/FORWARD/NAT, dopuszczone źródła administracyjne, ruch DMZ→PROXY→HR i blokady pozostałych stref. Nie publikować pełnych eksportów, tokenów tunelu ani kluczy.

## Bramka aktualizacji
1. PR #77 scalony, CI na SHA scalenia i kompletny manifest wydania.
2. Inwentaryzacja źródła, zgodność schematu i wersji PostgreSQL/Keycloak.
3. Zabezpieczony komplet poprzednich obrazów, konfiguracji i spójnych danych obu baz, uploads, CA i sekretów. Kopia poza hostem, sprawdzony restore w izolacji bez tunelu.
4. Okno serwisowe, wyłączona publikacja i zapisy, zatwierdzona procedura update/rollback. Nie wykonywać down -v ani ponownego seedowania.
5. Odbiór lokalny: readiness, IAM, schemat, ACL, integralność załączników, digesty.
6. Odbiór sieciowy: TLS, blokady administracji, Remote QA smoke, następnie zatwierdzone testy zapisu na demo.
7. Decyzja o publikacji, monitoring, restart i raport odbioru.

Nie wykonano żadnych działań na VM. Aktualizator i automatyczny rollback pozostają kolejnym pakietem po weryfikacji formatu manifestu #77 i rzeczywistej inwentaryzacji.
