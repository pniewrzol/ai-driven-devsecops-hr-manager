#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"
PORT="${1:-8001}"
HOST="127.0.0.1"

if ! [[ "$PORT" =~ ^[0-9]+$ ]] || (( PORT < 1 || PORT > 65535 )); then
  echo "Błąd: port musi być liczbą od 1 do 65535." >&2
  exit 2
fi

if [[ ! -f app/main.py || ! -f requirements-dev.txt ]]; then
  echo "Błąd: skrypt musi być w katalogu głównym projektu hr-leave-manager." >&2
  exit 1
fi

if [[ ! -x .venv/bin/python ]]; then
  echo "Brak .venv — tworzę lokalne środowisko Pythona..."
  python -m venv .venv
  echo "Instaluję wymagane biblioteki..."
  .venv/bin/python -m pip install -r requirements-dev.txt
fi

if ! .venv/bin/python -c 'import fastapi, uvicorn, sqlalchemy' >/dev/null 2>&1; then
  echo "Brak zależności — instaluję z requirements-dev.txt..."
  .venv/bin/python -m pip install -r requirements-dev.txt
fi

# Nie ustawiamy HR_DATABASE_URL na siłę: respektujemy konfigurację projektu.
# Jeśli brak zmiennej, app/config.py używa katalogu instance/ wewnątrz projektu.
DATABASE_URL="${HR_DATABASE_URL:-sqlite:///$PROJECT_DIR/instance/hr_leave.db}"
echo "=== HR Leave Manager / DEV LAB ==="
echo "Projekt: $PROJECT_DIR"
echo "Baza (URL): $DATABASE_URL"

HR_DATABASE_URL="$DATABASE_URL" .venv/bin/python - <<'PY'
import os, sqlite3
from urllib.parse import urlsplit
url = os.environ["HR_DATABASE_URL"]
if not url.startswith("sqlite:///"):
    print("Baza nie jest SQLite; pomijam lokalny podgląd rekordów.")
else:
    path = url.removeprefix("sqlite:///")
    # Dla sqlite:////abs/path wynik zaczyna się od /.
    from pathlib import Path
    db = Path(path)
    print("Plik bazy:", db)
    if not db.exists():
        print("Baza jeszcze nie istnieje — aplikacja utworzy ją przy starcie.")
    else:
        print("Rozmiar bazy:", db.stat().st_size, "B")
        try:
            conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            try:
                for table in ("employees", "leave_requests"):
                    table_found = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
                    if table_found:
                        count = conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                        print(f"{table}: {count}")
            finally:
                conn.close()
        except sqlite3.Error as exc:
            print("Nie mogę odczytać podsumowania bazy:", exc)
PY

if command -v ss >/dev/null 2>&1 && ss -H -ltn "sport = :$PORT" | grep -q .; then
  echo "Port $PORT jest już zajęty. Wskaż inny: ./start-project.sh 8002" >&2
  exit 1
fi

echo "Portal: http://$HOST:$PORT/portal"
echo "Swagger: http://$HOST:$PORT/docs"
echo "Zatrzymanie serwera: Ctrl+C"
exec .venv/bin/python -m uvicorn app.main:app --host "$HOST" --port "$PORT"
