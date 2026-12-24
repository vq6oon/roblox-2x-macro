#!/usr/bin/env bash
# Throw for Baddies boost macro - Linux/Wayland launcher.
set -euo pipefail

cd "$(dirname "$0")"
PY=".venv-linux/bin/python"
ENTRY="macro.py"
REQUIREMENTS="requirements.txt"

if [ "${1:-}" = "--gui" ]; then
    ENTRY="gui_app.py"
    REQUIREMENTS="requirements-gui.txt"
    shift
fi

if [ ! -x "$PY" ]; then
    echo "[setup] creating .venv-linux"
    uv venv .venv-linux
    uv pip install --python "$PY" -r "$REQUIREMENTS"
elif [ "$ENTRY" = "gui_app.py" ] && ! "$PY" -c 'import PySide6.QtQuickControls2; import materialyoucolor.hct' 2>/dev/null; then
    echo "[setup] installing optional desktop dependencies"
    uv pip install --python "$PY" -r "$REQUIREMENTS"
fi

# Help must not query input permissions or open the desktop.
if [ "${1:-}" = "--help" ] || [ "${1:-}" = "-h" ]; then
    exec "$PY" "$ENTRY" "$@"
fi

if ! id -nG "$USER" | tr ' ' '\n' | grep -qx input; then
    echo "[warn] user is not in the 'input' group:"
    echo "       sudo usermod -aG input $USER   # then log out and back in"
fi

if [ ! -w /dev/uinput ]; then
    echo "[warn] /dev/uinput is not writable; clicks will fail."
    echo "       sudo modprobe uinput && sudo chmod 660 /dev/uinput && sudo chgrp input /dev/uinput"
fi

exec "$PY" "$ENTRY" "$@"
