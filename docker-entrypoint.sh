#!/bin/sh
set -eu

if [ "$(id -u)" -eq 0 ]; then
    mkdir -p /data
    chown -R kings:kings /data
    exec su -s /bin/sh -c 'exec "$0" "$@"' kings -- "$@"
fi

exec "$@"
