#!/usr/bin/env bash
set -uo pipefail
cd "$(dirname "$0")"
mkdir -p docs/security/evidence/after
if [[ -x .venv-security/bin/semgrep ]]; then
  SG=.venv-security/bin/semgrep; BAND=.venv-security/bin/bandit; AUD=.venv-security/bin/pip-audit
else
  SG=semgrep; BAND=bandit; AUD=pip-audit
fi
for prog in "$SG" "$BAND" "$AUD"; do
 if ! command -v "$prog" >/dev/null 2>&1; then echo "Brak narzędzia: $prog (zainstaluj semgrep bandit pip-audit w .venv-security)" >&2; exit 2; fi
done
"$SG" scan --config p/security-audit --config p/owasp-top-ten --metrics=off --json --output docs/security/evidence/after/semgrep.json app/
semgrep_code=$?
"$BAND" -r app -f json -o docs/security/evidence/after/bandit.json
bandit_code=$?
"$AUD" -r requirements.txt -f json -o docs/security/evidence/after/pip-audit.json
pip_code=$?
printf 'Semgrep exit: %s, Bandit exit: %s, pip-audit exit: %s\n' "$semgrep_code" "$bandit_code" "$pip_code"
python - <<'PY'
import json
from pathlib import Path
for name,key in [('semgrep.json','results'),('bandit.json','results'),('pip-audit.json','dependencies')]:
 p=Path('docs/security/evidence/after')/name
 if not p.exists(): print(name, 'BRAK RAPORTU');continue
 data=json.loads(p.read_text())
 count=sum(len(d.get('vulns',[])) for d in data.get(key,[])) if key=='dependencies' else len(data.get(key,[]))
 print(name,count,'zgłoszeń',len(data.get('errors',[])),'błędów')
PY
