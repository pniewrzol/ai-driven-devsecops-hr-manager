#!/usr/bin/env bash
# Retry bounded transient failures; never ignore an unsuccessful installation.
set -euo pipefail
retry() {
  local attempt
  for attempt in 1 2 3; do
    if "$@"; then return 0; fi
    if (( attempt < 3 )); then sleep "$((attempt * 10))"; fi
  done
  return 1
}
case "${1:-}" in
  browsers)
    shift
    (( $# > 0 ))
    for browser in "$@"; do
      case "$browser" in chromium|firefox|webkit) ;; *) exit 2;; esac
    done
    npm ci
    retry npx playwright install --with-deps "$@"
    ;;
  packages)
    shift
    (( $# > 0 ))
    for package in "$@"; do
      case "$package" in acl|poppler-utils|age) ;; *) exit 2;; esac
    done
    retry sudo apt-get -o Acquire::Retries=3 update
    retry sudo apt-get -o Acquire::Retries=3 install -y "$@"
    ;;
  *) exit 2 ;;
esac
