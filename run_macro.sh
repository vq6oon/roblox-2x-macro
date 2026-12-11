#!/usr/bin/env bash
# Throw for Baddies boost macro - Linux/Wayland launcher.
set -euo pipefail

cd "$(dirname "$0")"
PY=".venv-linux/bin/python"

if [ ! -x "$PY" ]; then
    echo "[setup] creating .venv-linux"
    uv venv .venv-linux
    uv pip install --python "$PY" -r requirements.txt
fi

if ! id -nG "$USER" | tr ' ' '\n' | grep -qx input; then
    echo "[warn] user is not in the 'input' group:"
    echo "       sudo usermod -aG input $USER   # then log out and back in"
fi

if [ ! -w /dev/uinput ]; then
    echo "[warn] /dev/uinput is not writable; clicks will fail."
    echo "       sudo modprobe uinput && sudo chmod 660 /dev/uinput && sudo chgrp input /dev/uinput"
fi

exec "$PY" macro.py "$@"
