#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

if [[ ! -d .git ]] && ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "Błąd: nie znaleziono repozytorium Git. Najpierw wykonaj git init oraz ustaw origin." >&2
  exit 1
fi
if ! git remote get-url origin >/dev/null 2>&1; then
  echo "Błąd: brak remote origin. Ustaw: git remote add origin ADRES_HTTPS_REPOZYTORIUM" >&2
  exit 1
fi

branch="$(git branch --show-current)"
if [[ -z "$branch" ]]; then
  echo "Błąd: detached HEAD. Przełącz się na gałąź (np. git switch main)." >&2
  exit 1
fi

message="${*:-chore: update HR Leave Manager project}"

# Bezpiecznik: nie wysyłaj przypadkiem danych, sekretów ani środowiska wirtualnego.
# Sprawdzamy też już śledzone pliki, bo .gitignore ich nie usuwa z indeksu.
if git ls-files --cached --others --exclude-standard | grep -Ev '(^|/)(uploads|instance)/\.gitkeep$' | grep -E '(^|/)(\.venv|venv|uploads|instance)/|(^|/)\.env($|\.)|\.(db|sqlite|sqlite3|pem|key)$' ; then
  echo "Błąd: wykryto potencjalne dane lokalne/sekrety w plikach planowanych do śledzenia." >&2
  echo "Sprawdź listę i usuń je z indeksu, np. git rm --cached ŚCIEŻKA (bez kasowania pliku lokalnego)." >&2
  exit 1
fi

printf 'Repozytorium: %s\nGałąź: %s\n' "$(git remote get-url origin)" "$branch"
echo "Aktualne zmiany:"
git status --short

if [[ -z "$(git status --porcelain)" ]]; then
  echo "Brak lokalnych zmian do commita. Sprawdzę tylko push istniejących commitów."
else
  printf '\nWykonać git add -A i commit? [t/N]: '
  read -r reply
  if [[ "$reply" != "t" && "$reply" != "T" ]]; then
    echo "Anulowano."
    exit 0
  fi
  git add -A
  git diff --cached --check
  echo "Pliki w commicie:"
  git diff --cached --name-status
  printf '\nPotwierdź commit i push [t/N]: '
  read -r reply
  if [[ "$reply" != "t" && "$reply" != "T" ]]; then
    echo "Anulowano; staged changes pozostały w indeksie."
    exit 0
  fi
  git commit -m "$message"
fi

git push -u origin "$branch"
echo "Gotowe — wysłano gałąź $branch. Tagów nie wysyłam automatycznie."
