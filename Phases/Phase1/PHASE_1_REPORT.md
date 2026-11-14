# Raport realizacji — Faza 1: DEV (Generowanie kodu)

**Projekt:** AI-Driven DevSecOps  
**Scenariusz:** 1 — Portal Kadrowy / HR Leave Manager  
**Wersja:** 0.1.0, Draft/MVP  
**Data:** 14.11.2026  
**Etap:** DEV, bez remediacji SEC i bez wdrożenia OPS

## 1. Źródło i analiza wymagań

Podstawą jest trzystronicowa instrukcja „AI-Driven DevSecOps”. Faza 1 wymaga wygenerowania przy użyciu AI działającego kodu backendu, realizacji podstawowej logiki biznesowej i dostępu do bazy danych, pozostawienia przestrzeni na podatności oraz udowodnienia poprawności działania.

Scenariusz 1 dotyczy składania wniosków urlopowych i dodawania skanów zwolnień lekarskich. Wskazane do późniejszego audytu zagrożenia: upload plików złośliwych zamiast PDF, ochrona danych osobowych (PII), Path Traversal.

## 2. Cel i zakres MVP

Dostarczono **REST API FastAPI** z dokumentacją Swagger UI, utrwalaniem danych w **SQLite** przez SQLAlchemy, prostą logiką wnioskowania i zatwierdzania, operacjami na załącznikach oraz testami. W Fazie 1 celowo NIE zaimplementowano logowania, RBAC, pełnej ochrony ścieżek ani kompletnej walidacji plików.

### Role biznesowe

- **Pracownik:** złożenie wniosku, załączenie dokumentu (w MVP nie ma jeszcze technicznego rozróżniania użytkowników).
- **Przełożony / dział HR:** akceptacja lub odrzucenie wniosku (w MVP endpoint nie sprawdza roli).

### Główne reguły biznesowe

- Wniosek musi wskazywać istniejącego pracownika.
- `start_date` nie może być późniejsza niż `end_date`.
- Wniosek ma typ `VACATION`, `SICK` lub `OTHER`.
- Nowy wniosek otrzymuje stan `PENDING`; może zostać zatwierdzony (`APPROVED`) albo odrzucony (`REJECTED`).
- Status finalny nie jest już zmieniany przez API.
- Do istniejącego wniosku można dodać plik z nazwą kończącą się na `.pdf` (to tylko **pozorna** ochrona — celowo niewystarczająca).

## 3. Projekt techniczny

```text
Swagger UI / klient HTTP
          |
          v
FastAPI: /employees, /leaves, /attachments
          |                     |
          v                     v
SQLAlchemy / SQLite       katalog uploads/
```

Trzy encje:

| Encja | Pola istotne | Relacja |
|---|---|---|
| Employee | id, first_name, last_name, email | 1:N do LeaveRequest |
| LeaveRequest | id, employee_id, leave_type, start_date, end_date, reason, status, created_at | N:1 do Employee, 1:N do Attachment |
| Attachment | id, leave_id, original_filename, stored_filename, uploaded_at | N:1 do LeaveRequest |

Klucz obcy `LeaveRequest.employee_id` odnosi się do `Employee.id`, `Attachment.leave_id` do `LeaveRequest.id`. Zapytania wykonywane są z ORM, bez ręcznego budowania SQL przez konkatenację danych wejściowych.

## 4. Wykorzystanie AI

Narzędzie: **ChatGPT (GPT-6)**. W ramach roli **DEV** wykonano:

1. Analizę instrukcji projektowej i wybór architektury MVP.
2. Wygenerowanie modułów FastAPI, modelu SQLite i schematów żądań/odpowiedzi.
3. Wygenerowanie endpointów, testów integracyjnych i przykładowych operacji HTTP.
4. Uruchomienie testów, identyfikację błędu kolejności tras i korektę implementacji.
5. Udokumentowanie celowo pozostawionych problemów do Fazy 2.

**Opis promptu DEV (rekonstrukcja polecenia projektowego, nie dosłowny zapis czatu):** „Przygotuj działające, niewielkie MVP portalu HR w FastAPI z SQLite, wnioskami urlopowymi i przesyłaniem PDF. Wersję potraktuj jako szkic do późniejszego audytu SEC; udowodnij działanie testami, przygotuj instrukcję uruchomienia i dokumentację.”

## 5. Wyniki testów

Polecenie:

```bash
python -m pytest -q
```

Wynik:

```text
.............                                                            [100%]
13 passed
```

| Grupa testów | Dowód |
|---|---|
| Dostępność API | `/health` zwraca HTTP 200 |
| Zarządzanie pracownikami | utworzenie, lista, konflikt unikalnego e-maila (409) |
| Wnioski | utworzenie, odczyt, filtrowanie, błędne daty (422), nieznany pracownik (404) |
| Decyzje HR | zaakceptowanie (200), zakaz ponownej zmiany (409) |
| Załączniki | upload PDF (201), download (200), złe rozszerzenie (400), brak zasobu (404) |
| Kontrolowane słabości | fałszywy PDF zaakceptowany, dostęp bez autoryzacji, Path Traversal do syntetycznego pliku |

**Interpretacja:** Testy sprawdzają funkcjonalność MVP, a wybrane testy wykazują, że luka **istnieje**. Zielony wynik nie jest certyfikacją bezpieczeństwa.

## 6. Rejestr wstępnych problemów do Fazy 2

Poniższe to **wstępne hipotezy/problem points**, a nie pełny raport SAST ani formalne mapowanie na OWASP (te prace należą do Fazy 2).

| ID | Miejsce | Problem | Ryzyko | Zamierzona remediacja w SEC |
|---|---|---|---|---|
| SEC-01 | `attachments.py:upload_attachment` | Walidacja po nazwie `.pdf`, brak kontroli zawartości | Upload niepożądanego typu | Weryfikacja treści/formatu, limity rozmiaru i zapisu |
| SEC-02 | `attachments.py:legacy_raw_download` | Brak kontroli wyjścia poza katalog załączników | Path Traversal / odczyt plików | Usunięcie endpointu lub kanoniczna bezpieczna obsługa ID |
| SEC-03 | `attachments.py:download_attachment` | Brak kontroli praw do załącznika | IDOR / naruszenie poufności | Weryfikacja tożsamości i własności dokumentu |
| SEC-04 | `leaves.py:update_status` | Brak weryfikacji roli zatwierdzającego | Dowolna zmiana decyzji | RBAC dla HR/przełożonego |
| SEC-05 | `employees.py`, `leaves.py` | Brak kontroli odczytu danych pracowniczych | Ujawnienie PII | Uwierzytelnianie, minimalizacja odpowiedzi i filtrowanie |

Nie użyto prawdziwych danych osobowych ani dokumentacji medycznej. Wszystkie symulacje odbywały się w lokalnym środowisku testowym.

## 7. Kryteria akceptacji Fazy 1

- [x] Działający backend FastAPI
- [x] Logika biznesowa portalu HR
- [x] SQLite i trzy encje
- [x] Dodawanie i pobieranie załączników
- [x] Dokumentacja OpenAPI / Swagger UI
- [x] Automatyczne testy funkcjonalne
- [x] Zaplanowany zakres Fazy 2, pozostawione luki demonstracyjne
- [x] Instrukcja uruchomienia i prezentacji
- [ ] Faza 2 — audyt SAST / Threat Modeling / naprawa (poza zakresem)
- [ ] Faza 3 — Dockerfile / CI/CD / chmura (poza zakresem)

## 8. Instrukcja zaliczeniowej prezentacji

1. Lokalnie uruchom `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`.
2. Otwórz `http://127.0.0.1:8000/docs`.
3. Dodaj fikcyjnego pracownika (`POST /employees`).
4. Dodaj wniosek (`POST /leaves`) i pokaż jego status `PENDING`.
5. Wyślij nieszkodliwy PDF do wniosku; pobierz go przez `GET /attachments/{id}`.
6. Zmień status wniosku na `APPROVED` i wyświetl wynik.
7. Pokaż testy `python -m pytest -q` i wskaż trzy demonstracje luk w `tests/test_api.py`.
8. Wyjaśnij, że ich naprawa, skanery SAST i konteneryzacja należą do następnych faz.

## 9. Ograniczenia i kolejne kroki

Aplikacja jest wyłącznie lokalnym szkicem i nie jest zabezpieczona do publikacji w sieci. Nie przygotowano jeszcze formalnego raportu SEC, produkcyjnego obrazu kontenera ani pipeline CI/CD. To zgodne z kolejnością etapów podaną w instrukcji.

## Rozszerzenie: portal pracownika (po weryfikacji MVP)

Dodano lekki interfejs HTML/CSS/JavaScript pod `/portal`, korzystający z istniejącego REST API i tej samej bazy SQLite. Dostępne są: wybór fikcyjnego pracownika, przegląd wniosków i ich statusów, złożenie wniosku, upload testowego PDF. Nie dodano uwierzytelniania ani kontroli dostępu: demonstracyjne braki pozostają przedmiotem Fazy 2. Swagger UI pozostaje dostępny pod `/docs`.

Baza `instance/hr_leave.db` jest trwała między restartami procesu. Testy jednostkowe korzystają z oddzielnej bazy in-memory. Nie wprowadzono zmian w schemacie bazy danych.
