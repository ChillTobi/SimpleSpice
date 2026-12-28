#!/bin/sh
# Sets up SimpleSpice in this folder: .venv with everything it needs, and an entry in the start menu.
#   sh install.sh
set -eu
cd "$(dirname "$0")"

python=""
for name in python3 python3.14 python3.13 python3.12 python3.11; do
    if command -v "$name" >/dev/null 2>&1 &&
            "$name" -c 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
        python="$name"
        break
    fi
done
if [ -z "$python" ]; then
    echo "Python 3.11 or newer with venv is missing. On Debian and Ubuntu:" >&2
    echo "    sudo apt-get install python3 python3-venv" >&2
    exit 1
fi
if ! ls /usr/lib/*/ngspice/digital.cm /usr/lib/ngspice/digital.cm /usr/lib64/ngspice/digital.cm \
        /usr/local/lib/ngspice/digital.cm 2>/dev/null | grep -q .; then
    echo "ngspice is missing. On Debian and Ubuntu:" >&2
    echo "    sudo apt-get install ngspice libngspice0" >&2
    exit 1
fi

"$python" build.py --venv --shortcut
echo
echo "Done. Start SimpleSpice from the start menu, or with ./run.sh"
