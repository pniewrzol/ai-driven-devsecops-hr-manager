FROM golang:1.26.10-alpine@sha256:87c65a688975c0b1d4585d204874c45ca78354670e3a5f11368c5a492303d696 AS gosu-builder

RUN CGO_ENABLED=0 go install github.com/tianon/gosu@v0.0.0-20250923190938-6456aaa0f3c8

FROM postgres:16-alpine@sha256:1d5b02d3a9941fbd52437db4107f8c52d6297dac553ca1e5c299ebb3756b4857
RUN apk upgrade --no-cache
COPY --from=gosu-builder /go/bin/gosu /usr/local/bin/gosu
RUN gosu nobody true

# File-backed Compose secrets keep host ownership/mode. Before the official
# entrypoint drops privileges, stage only the HR application password into a
# private runtime file owned by postgres. Keep the upstream ENTRYPOINT intact.
RUN python3 - <<'PY'
from pathlib import Path
path = Path("/usr/local/bin/docker-entrypoint.sh")
text = path.read_text()
needle = 'exec gosu postgres "$BASH_SOURCE" "$@"'
replacement = '''if [ -r /run/secrets/db_app_password ]; then
			install -d -o postgres -g postgres -m 0700 /run/hr-secrets
			install -o postgres -g postgres -m 0600 /run/secrets/db_app_password /run/hr-secrets/db_app_password
		fi
		''' + needle
if needle not in text:
    raise SystemExit("Expected privilege-drop line not found in postgres entrypoint")
path.write_text(text.replace(needle, replacement, 1))
PY
