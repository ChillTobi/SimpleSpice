#!/bin/sh
# Installs SimpleSpice for this user, without root:
#   sh install.sh               program, entry in the start menu, icon
#   sh install.sh --uninstall   removes them again
set -eu

data="${XDG_DATA_HOME:-$HOME/.local/share}"
app="$data/simplespice"
command="$HOME/.local/bin/simplespice"
entry="$data/applications/simplespice.desktop"
icon="$data/icons/hicolor/256x256/apps/simplespice.png"

refresh() {     # not every desktop has these programs, or needs them
    update-desktop-database "$data/applications" >/dev/null 2>&1 || true
    gtk-update-icon-cache -q -t "$data/icons/hicolor" >/dev/null 2>&1 || true
}

remove_app() {  # only a folder that this script has made
    if [ -e "$app" ] && [ ! -e "$app/.installed-by-simplespice" ]; then
        echo "$app exists, but was not made by this script. Nothing was changed." >&2
        exit 1
    fi
    rm -rf "$app"
}

if [ "${1:-}" = "--uninstall" ]; then
    remove_app
    rm -f "$command" "$entry" "$icon"
    refresh
    echo "SimpleSpice was removed. Your circuits are still there."
    exit 0
fi

here="$(cd "$(dirname "$0")" && pwd)"
if [ -d "$here/SimpleSpice" ]; then         # dynamic: a folder with the program and its libraries
    program="$app/SimpleSpice/SimpleSpice"
else                                        # static: one file
    program="$app/SimpleSpice"
fi

remove_app
mkdir -p "$app" "$HOME/.local/bin" "$data/applications" "$(dirname "$icon")"
touch "$app/.installed-by-simplespice"
cp -R "$here/SimpleSpice" "$app/"
cp -R "$here/licenses" "$here/install.sh" "$app/"
cp "$here/simplespice.png" "$icon"
ln -sf "$program" "$command"
cat > "$entry" <<END
[Desktop Entry]
Type=Application
Name=SimpleSpice
Comment=Draw and simulate circuits
Exec="$program" %f
Icon=simplespice
Terminal=false
Categories=Science;Electronics;Engineering;
StartupWMClass=SimpleSpice
END
refresh

echo "SimpleSpice is installed and in your start menu."
case ":$PATH:" in
    *":$HOME/.local/bin:"*) echo "In a terminal: simplespice" ;;
    *) echo "In a terminal: $command" ;;
esac
echo "To remove it: sh \"$app/install.sh\" --uninstall"
