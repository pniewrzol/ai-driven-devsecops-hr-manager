# Remote QA

Ręczne testy rzeczywistego Remote Demo. Nie uruchamiamy ich automatycznie z PR. Nie zmieniamy konfiguracji TLS, nie symulujemy IAM. Przed testami potwierdź wdrożony SHA, backup i brak rzeczywistych danych. QA nie jest osobną granicą bezpieczeństwa: ADMIN ma dostęp do całego demo.

## Konta

Sześć kont: qa.admin, qa.manager.a, qa.manager.b, qa.emp.1, qa.emp.2, qa.emp.3. Pracownicy 1 i 2 należą do managera A, pracownik 3 do managera B. Adresy w domenie example.test. Konta nie są dodawane do podstawowego seedera 19 kont. Domyślne limity urlopu są używane bez modyfikacji istniejących danych.

Na VM Debian w istniejącym katalogu hr-manager-remote-demo, po aktualizacji z zatwierdzonym SHA:

```bash
python3 scripts/provision_qa.py --check
python3 scripts/provision_qa.py --apply --confirm-demo
python3 scripts/provision_qa.py --check
python3 scripts/provision_qa.py --enable --confirm-demo
```

Skrypt weryfikuje lokalne CA, korzysta z prywatnego listenera Keycloak i zapisuje manifest deploy/secrets/qa-credentials.json (0600). Nowe tożsamości są tworzone jako wyłączone. Ponowienie nie resetuje haseł, nie zmienia danych innych kont; istniejące rekordy są sprawdzane według UUID i manifestu. Jeśli operacja zostanie przerwana między utworzeniem tożsamości a zapisaniem UUID, zatrzymaj się i sprawdź stan ręcznie; skrypt nie przejmuje obcych kont. Nie publikuj pliku z hasłami. Przenieś go bezpiecznie na komputer testera, poza repozytorium.

## Uruchomienie

Z zewnętrznego komputera (bez lokalnego wpisu hosts kierującego domenę do originu). Node.js 24 i Playwright 1.62.1:

```bash
npm install --no-save --no-package-lock playwright@1.62.1
npx playwright install chromium
export QA_CREDENTIALS_FILE=/bezpieczna/sciezka/qa-credentials.json
mkdir -p qa-results
set -o pipefail
node --test --test-reporter=tap tests/e2e/remote.test.cjs | tee qa-results/smoke.tap
QA_MODE=full QA_CONFIRM_WRITES=REMOTE_DEMO_ONLY node --test --test-reporter=tap tests/e2e/remote.test.cjs | tee qa-results/full.tap
```

Smoke sprawdza publiczną ścieżkę HTTPS, discovery, blokady administracji, logowanie sześciu kont, odświeżanie SSO, widoczność ról, rozdzielenie zespołów i wylogowanie. Nie zmienia danych HR, ale tworzy sesje IAM. Full dodatkowo zapisuje wnioski, sprawdza saldo, odmowy RBAC/IDOR, dokument i załącznik PDF, decyzje managera i regresję E08. Część czynności jest przez UI, część przez API z tokenem rzeczywistej sesji. Raport ma scenariusze złożone, nie 30 niezależnych testów. Test nie zastępuje testów bezpośrednio na firewallu; nie mierzy podpisów JWT samodzielnie ani nie sprawdza wszystkich rodzajów plików. Nie wykonuje testu złego hasła (brak ryzyka blokady konta).

Full wybiera wolne dni przyszłego roku i zapisuje identyfikator QA w powodach wniosków oraz nazwie nowego pracownika. Dane pozostają w bazie; raport podaje ID utworzonych zasobów. Po wyczerpaniu salda skrypt zatrzyma się, zamiast modyfikować limity lub usuwać dane. Brak automatycznego resetu: przy potrzebie czystej bazy użyj osobnej instancji lub zatwierdzonej procedury backup/restore. Nie usuwaj rekordów po samym prefiksie.

Po zakończeniu na VM:

```bash
python3 scripts/provision_qa.py --disable --confirm-demo
```

Wyłącza tylko tożsamości zgodne z manifestem i unieważnia ich sesje; nie kasuje kont ani danych. Hasła nie są wypisywane. Nie włączamy trace, wideo i zrzutów formularzy logowania. Przed udostępnieniem TAP przejrzyj go pod kątem danych wrażliwych. Wyniki z rzeczywistej VM dokumentuj dopiero po wykonaniu testów; nie są częścią publikacji GHCR.
