#!/bin/bash
set -euo pipefail
[[ $EUID = 0 ]] || exit 1
systemctl disable --now hr-demo-control.service hr-demo-broker.socket 2>/dev/null || true
systemctl stop 'hr-demo-broker@*.service' 2>/dev/null || true
rm -f /etc/systemd/system/{hr-demo-control.service,hr-demo-broker.socket,hr-demo-broker@.service}
systemctl daemon-reload
# Only panel-owned paths. No HR data or Docker resources are removed.
rm -rf /opt/hr-demo-control /etc/hr-demo-control
echo 'Panel usunięty. Historia /var/lib/hr-demo-broker zachowana.'
