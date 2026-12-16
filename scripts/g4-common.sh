#!/usr/bin/env bash
# Shared remote-demo context. Source after resolving external file arguments.
g4_die() { printf 'G4: %s\n' "$*" >&2; exit 2; }
g4_init() {
  local name
  while IFS= read -r name; do
    case "$name" in HR_*|COMPOSE_*|DOCKER_HOST|DOCKER_CONTEXT|PYTHONOPTIMIZE) g4_die "unset ambient variable $name";; esac
  done < <(compgen -e)
  [[ "$(docker context show)" == default ]] || g4_die 'default local Docker context required'
  cd "$1"
  [[ -f .env && -f compose.remote-demo.yaml ]] || g4_die 'existing deployment required'
  G4_ROOT=$(pwd -P)
  G4_COMPOSE=(docker compose --env-file .env -p hr-manager-remote-demo -f compose.remote-demo.yaml)
  if [[ -e .g4-images.json || -L .g4-images.json ]]; then
    [[ -f .g4-images.json && ! -L .g4-images.json ]] || g4_die 'invalid persistent image override'
    G4_COMPOSE+=(-f .g4-images.json)
  fi
}
compose() { "${G4_COMPOSE[@]}" "$@"; }
g4_lock() {
  local lock
  lock=$(git rev-parse --git-path g4-operations.lock)
  exec 9>"$lock"
  flock -n 9 || g4_die 'another G4 operation is running'
}
