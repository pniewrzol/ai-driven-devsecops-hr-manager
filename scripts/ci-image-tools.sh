#!/usr/bin/env bash
# Shared build and scan steps for main CI and continuous security audit.
set -euo pipefail
case "${1:-}" in
  build)
    cp resolved/requirements-resolved.txt requirements.txt
    docker build --pull --platform linux/amd64 \
      --label "org.opencontainers.image.source=https://github.com/$GITHUB_REPOSITORY" \
      --label "org.opencontainers.image.revision=$GITHUB_SHA" \
      -t hr-leave-manager:ci .
    docker compose --env-file .env.example build --pull db keycloak caddy
    ;;
  sbom)
    mkdir -p reports
    trivy image --image-src docker --format cyclonedx --output reports/sbom-app.cdx.json hr-leave-manager:ci
    trivy image --image-src docker --format cyclonedx --output reports/sbom-postgres.cdx.json hr-postgres:local
    trivy image --image-src docker --format cyclonedx --output reports/sbom-keycloak.cdx.json hr-keycloak:local
    trivy image --image-src docker --format cyclonedx --output reports/sbom-caddy.cdx.json hr-caddy:local
    ;;
  *) exit 2 ;;
esac
