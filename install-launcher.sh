#!/usr/bin/env bash
# Add Research Desk to your application menu (Activities / app launcher).
set -euo pipefail
here="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
apps="$HOME/.local/share/applications"
mkdir -p "$apps"
cat > "$apps/research-desk.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Research Desk
Comment=Find, collect, read and annotate scientific research
Exec="$here/run.sh"
Icon=$here/research_desk/resources/icon.png
Terminal=false
Categories=Education;Science;Office;
StartupWMClass=research-desk
DESKTOP
chmod +x "$here/run.sh"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$apps" || true
echo "Done! Research Desk is now in your application menu."
echo "(Run ./run.sh once from a terminal first so the initial setup can ask its questions.)"
