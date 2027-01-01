#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

cd /app
: "${TS_AUTH_KEY:?Set TS_AUTH_KEY as a secret in Render}"
: "${TS_DB_HOST:?Set TS_DB_HOST to the Windows server Tailscale IPv4 address}"
: "${POSTGRESQL_ADDON_DB:?Set the PostgreSQL database name}"
: "${POSTGRESQL_ADDON_USER:?Set the dedicated PostgreSQL application role}"
: "${POSTGRESQL_ADDON_PASSWORD:?Set the PostgreSQL application password}"
: "${SECRET_KEY:?Set the Django secret key}"

# The only database path is the local relay -> Tailscale -> Windows TCP 5432.
export PRODUCTION=1 DEBUG=0 DJANGO_SETTINGS_MODULE=config.render_settings
export POSTGRESQL_ADDON_HOST=127.0.0.1 POSTGRESQL_ADDON_PORT=15432
export TS_DB_HOST
python - <<'PY'
import ipaddress
import os
try:
    target = ipaddress.IPv4Address(os.environ["TS_DB_HOST"])
except ValueError:
    raise SystemExit("TS_DB_HOST must be a Tailscale IPv4 address.")
if target not in ipaddress.IPv4Network("100.64.0.0/10"):
    raise SystemExit("TS_DB_HOST must be in the Tailscale 100.64.0.0/10 range.")
PY

runtime_dir="$(mktemp -d /tmp/easywallet-ts.XXXXXXXX)"
export TS_SOCKET="$runtime_dir/tailscaled.sock"
daemon_pid=""
relay_pid=""
web_pid=""

cleanup() {
    local code=$?
    trap - EXIT INT TERM
    if [[ -n "$web_pid" ]]; then
        kill -TERM "$web_pid" 2>/dev/null || true
        wait "$web_pid" 2>/dev/null || true
    fi
    for pid in "$relay_pid" "$daemon_pid"; do
        if [[ -n "$pid" ]]; then
            kill -TERM "$pid" 2>/dev/null || true
            wait "$pid" 2>/dev/null || true
        fi
    done
    rm -rf -- "$runtime_dir"
    exit "$code"
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT

# Avoid placing the auth key in command arguments or the web server environment.
printf '%s' "$TS_AUTH_KEY" > "$runtime_dir/authkey"
unset TS_AUTH_KEY

echo "[startup] Starting private Tailscale networking"
tailscaled --tun=userspace-networking --state=mem: \
    --statedir="$runtime_dir" --socket="$TS_SOCKET" &
daemon_pid=$!

for ((i=0; i<30; i++)); do
    [[ -S "$TS_SOCKET" ]] && break
    kill -0 "$daemon_pid" 2>/dev/null || { echo "Tailscale daemon exited." >&2; exit 1; }
    sleep 1
done
[[ -S "$TS_SOCKET" ]] || { echo "Tailscale socket not ready." >&2; exit 1; }

timeout 60s tailscale --socket="$TS_SOCKET" up \
    --auth-key="file:$runtime_dir/authkey" --hostname="${TS_HOSTNAME:-colbert-render}" \
    --accept-dns=false --accept-routes=false
rm -f -- "$runtime_dir/authkey"

# Require the restricted service identity, not an untagged user identity.
tailscale --socket="$TS_SOCKET" status --json | python -c '
import json, sys
state = json.load(sys.stdin)
if state.get("BackendState") != "Running" or "tag:colbert-render" not in ((state.get("Self") or {}).get("Tags") or []):
    sys.exit("Tailscale must be connected with tag:colbert-render.")
'
echo "[startup] Tailscale connected with the deployment tag"

# Django/libpq uses regular TCP; socat gives each connection a separate Tailscale nc.
socat TCP4-LISTEN:15432,bind=127.0.0.1,reuseaddr,fork EXEC:/app/deploy/tailscale-db-proxy.sh &
relay_pid=$!

python deploy/wait_for_db.py
kill -0 "$relay_pid"
python manage.py check --deploy

# Never change database schema unless explicitly requested after a verified backup.
case "${RUN_MIGRATIONS:-0}" in
    1) python manage.py migrate --noinput ;;
    0) python manage.py migrate --check ;;
    *) echo "RUN_MIGRATIONS must be 0 or 1." >&2; exit 1 ;;
esac

echo "[startup] Starting Gunicorn"
gunicorn config.wsgi:application \
    --bind "0.0.0.0:${PORT:-10000}" \
    --workers "${WEB_CONCURRENCY:-1}" --threads "${GUNICORN_THREADS:-2}" \
    --timeout 60 --graceful-timeout 20 --access-logfile - \
    --access-logformat '%(h)s %(m)s %(s)s %(L)s' --error-logfile - &
web_pid=$!

# If any critical component stops, stop the container rather than serve a broken app.
wait -n "$daemon_pid" "$relay_pid" "$web_pid" || exit $?
echo "A critical process stopped." >&2
exit 1
