#!/usr/bin/env bash
# Run the tests in a bubblewrap sandbox: they can't reach the network, the real home folder, libvirt, the
# desktop session or root. A test that tries is a test that would one day touch a learner's computer
# (docs/LESSONS-FROM-BACKUPMANAGER.md: "Tests never reach the real computer").
#
#   tools/test_in_sandbox.sh [pytest arguments]        PYTHON=/path/to/venv/bin/python to pick the Python
#
# The repo and the Python are mounted read-only; /tmp, /run and the home folder are empty and thrown away.
set -euo pipefail
command -v bwrap >/dev/null || { echo "bubblewrap isn't installed (Ubuntu/Debian: sudo apt install bubblewrap)" >&2; exit 2; }
REPO=$(cd "$(dirname "$0")/.." && pwd)
PY=${PYTHON:-$(command -v python3)}
PY_REAL=$(readlink -f "$PY")
VENV=$(cd "$(dirname "$PY")/.." && pwd)         # a venv's bin/python: mount the whole venv
args=(--ro-bind / / --dev /dev --proc /proc
      --tmpfs /tmp --tmpfs /run --tmpfs /var/tmp
      --tmpfs "$HOME"
      --ro-bind "$REPO" "$REPO"
      --ro-bind "$VENV" "$VENV" --ro-bind "$(dirname "$PY_REAL")" "$(dirname "$PY_REAL")"
      --unshare-net --unshare-ipc --unshare-pid --unshare-uts --hostname sandbox
      --new-session --die-with-parent --chdir "$REPO"
      --unsetenv DBUS_SESSION_BUS_ADDRESS --unsetenv DISPLAY --unsetenv WAYLAND_DISPLAY
      --unsetenv SSH_AUTH_SOCK --unsetenv XDG_RUNTIME_DIR
      --setenv PYTHONDONTWRITEBYTECODE 1)
exec bwrap "${args[@]}" "$PY" -m pytest -q -p no:cacheprovider "${@:-tests}"
