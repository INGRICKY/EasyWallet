#!/bin/sh
set -eu
# Each invocation forwards raw PostgreSQL TCP traffic; no public listener.
exec tailscale --socket="$TS_SOCKET" nc "$TS_DB_HOST" 5432
