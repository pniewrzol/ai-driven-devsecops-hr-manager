#!/usr/bin/env bash
set -euo pipefail
mkdir -p reports
trivy fs --scanners secret --exit-code 1 --format json \
  --output reports/trivy-secrets.json .
mkdir -p reports
status=0
trivy image --image-src docker --scanners vuln --severity HIGH,CRITICAL --exit-code 1 \
  --format json --output reports/trivy.json hr-leave-manager:ci || status=1
config=$(docker compose --env-file .env.example config --format json)
# Validate every service recipe, but scan each identical image ID once.
declare -A scanned=()
for service in db identity-db keycloak caddy; do
  image=$(jq -er --arg service "$service" '.services[$service].image' <<< "$config")
  recipe=$(jq -er --arg service "$service" '.services[$service].build.dockerfile' <<< "$config")
  # Every external stage in these deployment recipes must have a digest.
  while read -r stage; do
    if [[ ! $stage =~ @sha256:[0-9a-f]{64}([[:space:]]|$) ]]; then
      echo "Unpinned base image in $recipe" >&2
      exit 1
    fi
  done < <(grep -Ei '^[[:space:]]*FROM[[:space:]]' "$recipe")
  image_id=$(docker image inspect --format '{{.Id}}' "$image")
  if [[ -n "${scanned[$image_id]:-}" ]]; then
    echo "Image for $service already scanned as ${scanned[$image_id]}"
    continue
  fi
  scanned[$image_id]=$service
  case "$service" in db) report=postgres ;; *) report=$service ;; esac
  trivy image --image-src docker --scanners vuln --severity HIGH,CRITICAL --exit-code 1 \
    --format json --output "reports/trivy-$report.json" "$image" || status=1
done
exit "$status"
