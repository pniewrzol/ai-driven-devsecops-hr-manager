#!/bin/sh
set -eu

# Docker Compose file-backed secrets keep host ownership/mode. On some hosts
# that means the postgres UID inside the container cannot read db_app_password
# directly, even though root can. Stage only the HR application password into
# a private runtime directory owned by postgres before the official entrypoint
# drops privileges.
if [ -r /run/secrets/db_app_password ]; then
  install -d -o postgres -g postgres -m 0700 /run/hr-secrets
  install -o postgres -g postgres -m 0600     /run/secrets/db_app_password /run/hr-secrets/db_app_password
fi

exec /usr/local/bin/docker-entrypoint.sh "$@"
