#!/bin/bash
set -euo pipefail
umask 077
[[ $EUID = 0 && $# -ge 1 && $# -le 3 ]] || { echo "sudo bash install.sh /ścieżka/hr-manager-remote-demo"; exit 1; }
source_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
deployment="$(realpath -e -- "$1")"
shift
for option in "$@"; do
    [[ "$option" = --reset-password || "$option" = --service-account ]] || exit 1
done
[[ "$(basename "$deployment")" = hr-manager-remote-demo ]] || exit 1
[[ -f "$deployment/.env" && -f "$deployment/compose.remote-demo.yaml" ]] || exit 1
apt-get update
apt-get install -y --no-install-recommends python3-fastapi python3-uvicorn python3-jinja2 tzdata
if ! getent passwd hr-demo >/dev/null; then
    useradd --system --user-group --no-create-home --shell /usr/sbin/nologin hr-demo
fi
# Reject a preexisting account with unexpected membership rather than reusing it.
[[ "$(id -gn hr-demo)" = hr-demo && "$(id -Gn hr-demo)" = hr-demo ]] || { echo 'Unexpected hr-demo group membership'; exit 1; }
systemctl stop hr-demo-control.service hr-demo-broker.socket 2>/dev/null || true
# Stop any in-flight broker instances before replacing code.
systemctl stop 'hr-demo-broker@*.service' 2>/dev/null || true
install -d -o root -g root -m 0755 /opt/hr-demo-control /opt/hr-demo-control/templates /opt/hr-demo-control/static
install -d -o root -g hr-demo -m 0750 /etc/hr-demo-control
install -d -o root -g root -m 0700 /var/lib/hr-demo-broker
for f in app.py broker.py hr_operations.py configure.py approval.py approve.py approved-initial.json; do
    install -o root -g root -m 0644 "$source_dir/$f" "/opt/hr-demo-control/$f"
done
for f in login.html index.html result.html; do
    install -m 0644 "$source_dir/templates/$f" "/opt/hr-demo-control/templates/$f"
done
for f in style.css theme.js favicon.svg; do
    install -m 0644 "$source_dir/static/$f" "/opt/hr-demo-control/static/$f"
done
cd /opt/hr-demo-control
/usr/bin/python3 configure.py "$deployment" "$@"
chown root:hr-demo /etc/hr-demo-control/web-password.json
chmod 0640 /etc/hr-demo-control/web-password.json
chmod 0600 /etc/hr-demo-control/{broker.json,kc-password,ca.crt,approved.json}
for f in hr-demo-control.service hr-demo-broker.socket hr-demo-broker@.service; do
    install -m 0644 "$source_dir/systemd/$f" "/etc/systemd/system/$f"
done
systemctl daemon-reload
systemctl enable --now hr-demo-broker.socket
systemctl enable --now hr-demo-control.service
systemctl is-active hr-demo-broker.socket hr-demo-control.service
echo 'Panel: SSH -L 8090:127.0.0.1:8090, następnie http://127.0.0.1:8090'
