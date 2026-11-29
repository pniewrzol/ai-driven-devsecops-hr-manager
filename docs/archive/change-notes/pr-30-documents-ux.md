# PR #30 — dokumenty HR i załączniki demonstracyjne

## Zakres
- Uspójnione, stonowane PDF-y wniosków: nr dokumentu, czytelna typografia, pola na podpisy, ostrzeżenie o środowisku testowym.
- Tabela wniosków: przyciski SVG bez zależności CDN, podpowiedzi `title`, dostępne nazwy `aria-label`, obsługa klawiatury.
- Nowe dane demonstracyjne: każdy przyszły załącznik SICK jest indywidualnym fikcyjnym formularzem pracownika, nie e-ZLA.
- Dla wcześniej zaimportowanych danych: osobny skrypt wymienia **tylko bajtowo identyczne stare załączniki** z generatora `fake_pdf`. Oryginalne załączniki użytkowników pozostają bez zmian.

## Aktualizacja obrazu bez migracji i resetu danych
PR #30 jest oparty na gałęzi PR #29, dopóki #29 nie zostanie scalony. Nie przełączaj na PR #30 w środowisku, które nie ma już zmian PR #29. Po integracji zachowaj bieżącą nazwę `COMPOSE_PROJECT_NAME`, plik `.env` oraz wolumeny. Zbuduj i uruchom ponownie wyłącznie `app`.

```bash
git fetch origin
git switch feature/pr-30-documents-ui-demo-attachments
git pull --ff-only
docker compose build app
docker compose up -d --no-deps app
docker compose ps
```

## Podmiana starych fikcyjnych załączników (czynność osobna, opcjonalna)
**Nie uruchamia się automatycznie.** Wykonaj wcześniej backup PostgreSQL HR oraz wolumenu `uploads`. Skrypt jest domyślnie dry-run; nie przebudowuje bazy, nie zmienia rekordów, nigdy nie modyfikuje innych PDF-ów. Kryteria identyfikacji: rodzaj `SICK`, dokładnie oryginalna nazwa seeda, konto `@example.test`, nazwa magazynowa UUID, zwykły plik o dokładnie takich samych bajtach jak stary seed.

1. W katalogu repozytorium i przy ustawionym **istniejącym** `COMPOSE_PROJECT_NAME`:

```bash
docker compose exec app python -m scripts.upgrade_demo_sick_attachments
```

2. Sprawdź listę numerów załączników, wniosków i fikcyjnych kont. **Bez zaakceptowania listy nie wykonuj podmiany.**
3. Stwórz pusty katalog kopii zapasowej na hoście (poza `uploads`), np.:

```bash
mkdir -m 700 ./pr30-attachment-backup
```

4. **Dopiero po potwierdzeniu** uruchom jednorazowe narzędzie z montowaniem katalogu kopii:

```bash
docker compose run --rm --no-deps \
  -v "$PWD/pr30-attachment-backup:/backup" \
  app python -m scripts.upgrade_demo_sick_attachments --apply --backup-dir /backup
```

Uwaga: uruchomienie może wymagać korekty uprawnień katalogu kopii dla UID 10001 w kontenerze, bez nadawania praw 777. Nie używaj `docker compose down -v`, nie uruchamiaj ponownie generatora kont. Skrypt nie podmieni plików o innej zawartości i przy kolejnym uruchomieniu nie znajdzie już zmigrowanych dokumentów.

## Akceptacja
- Wnioski VACATION, SICK i REMOTE_WORK generują poprawne PDF z polskimi znakami i bez prywatnych notatek.
- Każde fikcyjne zgłoszenie SICK ma czytelny załącznik zgodny wizualnie z dokumentami HR, ale wyraźnie oznaczony jako **fikcyjny, nie e-ZLA**.
- Dostęp do załączników nadal podlega dotychczasowemu RBAC.
- Ikony mają tooltipy i dostępne nazwy, działają kliknięcie i klawiatura.
- Testy Python, Node i izolowany Keycloak/Chromium, obraz Docker/Trivy zielone przed scaleniem.
- Po testach należy osobno zweryfikować scenariusze logowania i wylogowania z PR #29.

**Nie wykonano podmiany w bazie ani wolumenie użytkownika podczas tworzenia PR.**


## Wspólny szablon PDF — aktualizacja wizualna

Pliki `app/routes/documents.py` i `scripts/demo_sick_pdf.py` korzystają teraz
z jednego komponentu `app/pdf_layout.py`. Dzięki temu numeracja, tytuły,
typografia, tabela, stopka i podpisy pozostają zgodne dla formularzy HR oraz
załączników demonstracyjnych.

**Ważne:** PDF-y wniosków są generowane przy każdym otwarciu, dlatego po
aktualizacji obrazu zmieniają wygląd automatycznie. Natomiast załączniki
w wolumenie `uploads` są zapisanymi plikami. Dokumenty już podmienione
wcześniejszą wersją PR #30 **nie zostaną przepisane przez sam update obrazu**.
Skrypt `upgrade_demo_sick_attachments.py` celowo rozpoznaje wyłącznie
pierwotny minimalistyczny seed, a nie dowolne załączniki PDF.
Nie używaj ponownie `--apply` w celu wymuszenia ponownego wygenerowania.
Bezpieczna aktualizacja tych załączników wymaga osobnego, zweryfikowanego
procesu zastępowania plików lub ponownego dodania fikcyjnych plików.
