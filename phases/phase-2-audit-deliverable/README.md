# Pakiet audytu bazowego — Faza 2 SEC

> **Archiwalny artefakt audytu sprzed remediacji.** Poniższe kroki były instrukcją z chwili rozpoczęcia Fazy 2. Faza 2 została później ukończona i scalona do `main` przez PR #1. Raport końcowy Fazy 2: [phase-2-final-report.md](../../docs/archive/security/phase-2-final-report.md). Aktualny model Keycloak: [keycloak-threat-model.md](../../docs/security/keycloak-threat-model.md).

Pakiet zawiera **dokumentację i dowód testów**, nie zmienia kodu aplikacji i nie zawiera bazy/załączników użytkownika.

- `docs/security/security-audit.md` — ustalenia audytu, ograniczenia i dowody.
- `docs/security/threat-model.md` — model STRIDE i granice zaufania.
- `docs/security/vulnerability-register.md` — rejestr podatności.
- `docs/security/remediation-plan.md` — kolejność wdrożenia sesji, CSRF, RBAC, ochrony plików i testów.
- `docs/security/evidence/pytest-baseline.txt` — realny wynik 15/15 testów na archiwalnej bazie źródeł.

## Bezpieczne przeniesienie do repozytorium użytkownika

1. Zrób kopię zapasową `instance/hr_leave.db` i `uploads/` poza Git.
2. Upewnij się, że bieżący kod i tag Fazy 1 są poprawne, a `git status` jest czysty.
3. Utwórz `git switch -c feature/phase-2-sec`.
4. Skopiuj **jedynie katalog `docs/security/`** z pakietu do swojego repozytorium.
5. `git add docs/security && git commit -m "docs(sec): baseline security audit and threat model" && git push -u origin feature/phase-2-sec`.
6. Uruchom osobno Semgrep/Bandit/pip-audit przed wprowadzaniem poprawek.

Dane z rzeczywistego środowiska użytkownika nie były odczytywane. Skanery SAST/CVE nie były uruchomione; ich wyniki należy dopiero zebrać. Po ukończeniu napraw należy zaktualizować raport o wyniki po remediacji.
