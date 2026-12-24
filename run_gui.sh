#!/usr/bin/env bash
# Optional Material Design 3 desktop; the CLI launcher stays unchanged by default.
set -euo pipefail
exec "$(dirname "$0")/run_macro.sh" --gui "$@"
