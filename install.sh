#!/bin/bash
# Install X20 Control Center into Decky Loader. Run from the repo folder: sudo ./install.sh
# Also removes the plugin's old folder from when it was called X20 Power (its settings folder stays;
# the new plugin copies those settings on its first start).
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
SRC=$(cd "$(dirname "$0")" && pwd)
USER_HOME=$(getent passwd "${SUDO_USER:?run with sudo from your user account}" | cut -d: -f6)
PLUGINS="$USER_HOME/homebrew/plugins"
DST="$PLUGINS/x20-control-center"
[ -d "$PLUGINS" ] || { echo "Decky Loader not found in $USER_HOME/homebrew"; exit 1; }
install -d -o root -g root -m 755 "$DST" "$DST/dist" "$DST/py_modules" "$DST/py_modules/x20cc"
install -o root -g root -m 644 "$SRC/plugin.json" "$SRC/package.json" "$SRC/main.py" "$SRC/LICENSE" "$SRC/README.md" "$DST/"
install -o root -g root -m 644 "$SRC/dist/index.js" "$DST/dist/"
install -o root -g root -m 644 "$SRC"/py_modules/x20cc/*.py "$DST/py_modules/x20cc/"
if [ -d "$PLUGINS/x20-power" ]; then
    rm -rf -- "$PLUGINS/x20-power"
    echo "Removed the old X20 Power plugin folder (its settings in ~/homebrew/settings/x20-power stay)."
fi
if [ "${1:-}" = "--replace-deckyplumber" ] && [ -d "$PLUGINS/DeckyPlumber" ]; then
    rm -rf -- "$PLUGINS/DeckyPlumber"
    echo "Removed DeckyPlumber (its settings in ~/homebrew/settings/DeckyPlumber stay and are imported)."
fi
systemctl restart plugin_loader
echo "Installed to $DST and restarted Decky."
