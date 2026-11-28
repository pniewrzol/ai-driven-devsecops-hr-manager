# Faza 2 — model zagrożeń (STRIDE)

**Archiwalny model STRIDE podatnego prototypu Fazy 1/2.** Nagłówek „stan obecny” w pierwotnym materiale odnosił się do ówczesnego prototypu, nie do aktualnego systemu Keycloak. Bieżący model: [STRIDE dla Keycloak i PostgreSQL](../../../../docs/security/THREAT_MODEL_KEYCLOAK.md).

## Diagram przepływu danych — stan w chwili audytu

```mermaid
flowchart TD
    U[Przeglądarka / klient HTTP — niezaufany] -->|GET /portal, /portal/static| P[Portal HTML i JS]
    U -->|HTTP JSON i multipart bez logowania| A[FastAPI]
    P -->|fetch HTTP bez sesji| A
    A -->|ORM| D[(SQLite — pracownicy, wnioski, metadane)]
    A -->|odczyt/zapis| F[(uploads — dokumenty)]
    A -.->|GET /attachments/raw z parametrem filename| FS[Pozostałe pliki dostępne dla procesu]
```

## Zasoby i granice zaufania

- Zasoby: imię, nazwisko, adres e-mail, rodzaj/termin/uzasadnienie absencji; załączone zwolnienia; decyzje pracodawcy.
- Granica A: przeglądarka/API → backend (dane i tożsamość klienta są nieufne).
- Granica B: backend → baza i pliki (wymagane ograniczenie do uprawnionych zasobów).
- Granica C: proces aplikacji → host (trasa `raw` nie powinna pozwalać na odczyt plików poza magazynem).
- Ograniczenie: infrastruktura chmurowa/WAF, TLS i kontenery należą do Fazy 3; nie są jeszcze zaimplementowane.

## STRIDE — scenariusze priorytetowe

| STRIDE | Zagrożenie | Dotknięty przepływ | Ograniczenie docelowe |
|---|---|---|---|
| S — Spoofing | Podszycie się pod pracownika poprzez wybór `employee_id` | Portal/API → wnioski | Login, związanie użytkownika z employee_id |
| T — Tampering | Zmiana statusu dowolnego wniosku | PATCH `/leaves/{id}/status` | RBAC: tylko kierownik przypisany do pracownika lub admin |
| R — Repudiation | Brak powiązania decyzji z uwierzytelnionym użytkownikiem | PATCH wniosku | Audit log: kto, kiedy, z jakim wynikiem |
| I — Information Disclosure | PII, pobranie cudzych PDF, traversal | GET `/employees`, `/leaves`, `/attachments/*` | Autoryzacja obiektowa, usunięcie `raw` |
| D — Denial of Service | Nieograniczone odczytywanie pliku do pamięci | POST upload | Streaming, limity rozmiaru i quotas |
| E — Elevation of Privilege | Pracownik wykonuje akcje kierownika bez sprawdzenia roli | PATCH status | Polityka ról i testy negatywne |

## Główne przypadki testowe po zabezpieczeniu

- Nieautoryzowany GET/PATCH/POST na danych kadrowych → 401.
- Pracownik A pobiera wniosek lub PDF pracownika B → 403/404 bez wycieku treści.
- Pracownik A próbuje zatwierdzić własny lub cudzy urlop → 403.
- Kierownik może zatwierdzić tylko wniosek bezpośrednio przypisanego pracownika.
- Plik z rozszerzeniem `.pdf`, lecz niepoprawną strukturą → 400/422.
- Upload powyżej limitu → 413 bez pozostawienia plików tymczasowych.
- Endpoint `/attachments/raw` nie istnieje → 404.
- POST/PATCH sesji bez CSRF tokenu lub ze złym tokenem → 403.
- Po restarcie aplikacji dotychczasowe dane testowe są nadal dostępne.
