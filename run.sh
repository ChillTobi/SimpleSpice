#!/bin/sh
# Starts SimpleSpice from its .venv. Works in sh, bash and other shells.
#   ./run.sh [circuit.asc]
folder="$(cd "$(dirname "$0")" && pwd)"
if [ ! -x "$folder/.venv/bin/simplespice" ]; then
    echo "SimpleSpice is not set up yet. First run: sh \"$folder/install.sh\"" >&2
    exit 1
fi
exec "$folder/.venv/bin/simplespice" "$@"
