#!/bin/sh
set -eu

if [ "$(id -u)" -eq 0 ]; then
    data_paths="${KINGS_EDGE_DATA_PATHS:-/edge-data}"
    for data_path in $data_paths; do
        mkdir -p "$data_path"
        chown -R kings:kings "$data_path"
    done
    exec su -s /bin/sh -c 'exec "$0" "$@"' kings -- "$@"
fi

exec "$@"
