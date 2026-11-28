#!/usr/bin/env bash
# Start Research Desk. The first run sets everything up automatically (takes a minute or two).
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

# 1. uv: a small tool that downloads the right Python version and the app's libraries
if ! command -v uv >/dev/null 2>&1; then
    echo "Research Desk needs 'uv' (a Python installer from astral.sh). It installs into your home folder; no sudo needed."
    read -rp "Install uv now? [Y/n] " answer
    if [[ "${answer:-Y}" =~ ^[Nn] ]]; then
        echo "Cancelled. See README.md for manual steps."; exit 1
    fi
    if command -v curl >/dev/null 2>&1; then
        curl -LsSf https://astral.sh/uv/install.sh | sh
    else
        wget -qO- https://astral.sh/uv/install.sh | sh
    fi
    export PATH="$HOME/.local/bin:$PATH"
fi

# 2. System libraries Qt needs that minimal Debian/Ubuntu installs sometimes lack
if command -v dpkg >/dev/null 2>&1; then
    missing=()
    for pkg in libxcb-cursor0 libxkbcommon-x11-0 libnss3 libegl1; do
        dpkg -s "$pkg" >/dev/null 2>&1 || missing+=("$pkg")
    done
    if ((${#missing[@]})); then
        echo "A few system libraries are needed for the window to open: ${missing[*]}"
        read -rp "Install them now with sudo apt? [Y/n] " answer
        if [[ ! "${answer:-Y}" =~ ^[Nn] ]]; then
            sudo apt-get update && sudo apt-get install -y "${missing[@]}"
        fi
    fi
fi

# 3. Run (uv creates .venv and installs dependencies on first launch)
exec uv run --frozen research-desk "$@"
