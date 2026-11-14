# AI jako „Wirtualny Red Teamer” — metodyka i ślad dowodowy

**Projekt:** AI-Driven DevSecOps — HR Leave Manager, scenariusz 1 (portal kadrowy)  
**Zakres:** Faza 1 DEV → Faza 2 SEC (bez Fazy 3 OPS)  
**Stan porównania:** `phase-1-vulnerable` → `phase-2-secured`  
**Charakter:** laboratorium akademickie, fikcyjne dane, testy lokalne.

## 1. Cel i rola AI

Zgodnie z instrukcją projektu AI użyto jako asystenta w dwóch odmiennych rolach:

1. **DEV:** przygotowanie funkcjonalnego MVP FastAPI/SQLite, z celowo uproszczonymi kontrolami bezpieczeństwa.
2. **SEC — „Wirtualny Red Teamer”:** zbadanie wygenerowanego kodu pod kątem wektorów scenariusza (upload PDF, PII, Path Traversal), postawienie hipotez, zaproponowanie weryfikacji i remediacji. Wyniki AI traktowano jako **hipotezy**, nie automatyczny dowód exploita.

Rola „Red Teamera” była tu **symulowaną analizą aplikacji i testami lokalnymi**, nie autoryzowanym testem penetracyjnym rzeczywistej organizacji. Nie wykonywano ataków na publiczne systemy.

## 2. Metoda: hipoteza → dowód → naprawa → regresja

1. **Ustalenie punktu odniesienia:** tag `phase-1-vulnerable`; dowody działania MVP: `Phases/Phase1/`.
2. **Przegląd kodu:** `Phases/phase2-audit-deliverable/docs/security/01_SECURITY_AUDIT.md`, rejestr SEC-001…SEC-006.
3. **Threat Modeling (STRIDE):** `Phases/phase2-audit-deliverable/docs/security/02_THREAT_MODEL.md`; określenie danych HR, przepływów i granic zaufania.
4. **Testy potwierdzające:** w wersji podatnej historyczne testy `test_known_flaw_*` (archiwum `docs/security/legacy_phase1_tests/`); testy po naprawie: `tests/test_security_phase2.py`.
5. **SAST/SCA:** Semgrep, Bandit, pip-audit; pliki `docs/security/evidence/baseline/` i `docs/security/evidence/after/`.
6. **Remediacja:** sesje HttpOnly/CSRF, RBAC i scoping rekordów, ograniczenie załączników do `SICK`, kontrola PDF oraz limit 5 MiB.
7. **Regresja:** zapisany wynik `TEST_RESULTS_SEC_R2_R3.txt` — 15 passed; osobno weryfikacja interfejsu przez użytkownika.

**Uwaga o dowodach:** Git i dokumenty potwierdzają kolejne etapy, testy i zmiany. Nie istnieje w repozytorium kompletny, niezmodyfikowany eksport rozmów AI z timestampami każdego promptu. Nie przedstawiamy więc poniższych przykładów jako dosłownych historycznych transkryptów.

## 3. Przykładowe prompty odtwarzające zastosowaną metodę

Poniższe polecenia są **rekonstrukcją/szablonami demonstracyjnymi**, możliwymi do ponownego użycia przy prezentacji. Oddają zakres wykonanej analizy, lecz nie są poświadczonymi cytatami z historycznej rozmowy.

### Prompt A — identyfikacja ryzyka

> Przyjmij rolę audytora AppSec/Red Team w izolowanym projekcie akademickim FastAPI. Przeanalizuj endpointy pracowników, wniosków i uploadu załączników. Dla każdego potencjalnego problemu podaj: warunek wystąpienia, plik i funkcję, właściwą kategorię OWASP/CWE, możliwy wpływ, stopień pewności i minimalny test w środowisku lokalnym. Oddziel potwierdzone fakty od hipotez; nie zakładaj, że skaner znalazł podatność.

**Dokumentowany rezultat:** sześć ustaleń SEC-001…SEC-006 w audycie bazowym. Trzy scenariusze odtworzono w historycznych testach: fałszywy PDF, pobranie załącznika bez auth, Path Traversal do fikcyjnego markera. Pozostałe ustalenia wynikały głównie z przeglądu kodu.

### Prompt B — Threat Modeling

> Zidentyfikuj zasoby PII i dokumentów HR, granice zaufania oraz przepływy Browser → FastAPI → SQLite/uploads. Zastosuj STRIDE: Spoofing, Tampering, Repudiation, Information Disclosure, DoS i Elevation of Privilege. Dla każdego ryzyka określ, które zachowanie API należy przetestować. Nie utożsamiaj każdej kategorii z potwierdzonym exploitem.

**Dokumentowany rezultat:** model STRIDE w `02_THREAT_MODEL.md`.

### Prompt C — projekt zabezpieczeń

> Zaproponuj naprawy dla potwierdzonych problemów bez usuwania danych SQLite: uwierzytelnianie sesyjne HttpOnly, CSRF, RBAC Employee/Manager/Admin, kontrola dostępu do konkretnych wniosków i PDF, zablokowanie arbitralnych ścieżek, limit i walidację uploadu. Do każdej poprawki zaproponuj test negatywny i pozytywny.

**Dokumentowany rezultat:** kod `app/auth.py`, `app/access.py`, `app/routes/{leaves,attachments,employees,management}.py` i testy `tests/test_security_phase2.py`.

### Prompt D — krytyczny przegląd wyników automatycznych

> Porównaj raporty JSON Semgrep, Bandit i pip-audit z testami aplikacji. Wyjaśnij, dlaczego puste `results` nie wykluczają błędów logiki biznesowej, RBAC i IDOR. Nie przypisuj narzędziu wykryć, których nie ma w jego raporcie.

**Dokumentowany rezultat:** raport bazowy `docs/security/06_AUTOMATED_BASELINE_RESULTS.md` oraz końcowy `docs/security/PHASE2_FINAL_REPORT.md`. W obu seriach skanów 0 automatycznych zgłoszeń; wykryte luki pochodzą z analizy kodu i testów.

## 4. Rozdzielenie poziomów dowodów

| Rodzaj ustalenia | Co może potwierdzić | Przykład z projektu |
|---|---|---|
| Hipoteza AI | Podejrzane zachowanie, priorytet testów | Dostęp do cudzego PDF |
| Inspekcja kodu | Brak warunku autoryzacji albo limitu | SEC-003, SEC-005, SEC-006 w podatnym MVP |
| PoC/test lokalny | Faktyczne zachowanie endpointu | SEC-001, SEC-002 (download), SEC-004 |
| Test regresyjny | Zablokowanie konkretnego scenariusza | `test_path_traversal_tombstone`, `test_employee_sees_only_self` |
| SAST/SCA | Dopasowanie reguły/CVE dla badanego zestawu | Raporty JSON: brak zgłoszeń, **nie** „brak podatności” |

## 5. Ograniczenia i rzetelność

- Nie odnotowano formalnych ocen CVSS ani pełnych pomiarów ataków wydajnościowych.
- Wersja Fazy 2 nie jest deklarowana jako produkcyjna: brak zaawansowanego parsowania/AV dla PDF, globalnego rate limiting logowania i pełnego audytu decyzji.
- Pośredni `07_SEC_R1_IMPLEMENTATION.md` oraz bazowe raporty opisują historyczny stan, a nie politykę finalnego kodu.
- Same wartości `15 passed` i `0 findings` nie stanowią dowodu absolutnego bezpieczeństwa.

## 6. Materiały umożliwiające odtworzenie

- Baseline i historia: `phase-1-vulnerable`, `Phases/Phase1/`.
- Model i przegląd: `Phases/phase2-audit-deliverable/docs/security/`.
- Źródła oraz testy po naprawie: `app/`, `tests/test_security_phase2.py`.
- Dane skanów: `docs/security/evidence/{baseline,after}/`.
- Wyniki testów i opis ograniczeń: `TEST_RESULTS_SEC_R2_R3.txt`, `docs/security/PHASE2_FINAL_REPORT.md`.
- Macierz podatności i porównanie wersji: `docs/security/VULNERABILITIES_BEFORE_AFTER.md`.

**Wniosek:** wykorzystanie AI w charakterze „Wirtualnego Red Teamera” było elementem iteracyjnego przeglądu kodu i projektowania testów. Decyzję o istnieniu podatności opierano na kodzie i wynikach testów, nie na samym wskazaniu modelu.
