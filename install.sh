#!/usr/bin/env bash
set -e

echo "============================================="
echo "  Screen Rotator - Dependency Installer      "
echo "============================================="

# 1. Detect Package Manager and Install Dependencies
if [ -x "$(command -v apt-get)" ]; then
    echo "[+] Debian/Ubuntu based system detected (antiX, MX Linux, Q4OS, etc.)"
    echo "[+] Updating package list and installing python3-tk, xinput, x11-xserver-utils..."
    sudo apt-get update
    sudo apt-get install -y python3-tk x11-xserver-utils xinput

elif [ -x "$(command -v pacman)" ]; then
    echo "[+] Arch Linux based system detected (CachyOS, etc.)"
    echo "[+] Installing python-tk, xorg-xrandr, xorg-xinput..."
    sudo pacman -Sy --needed --noconfirm tk xorg-xrandr xorg-xinput

else
    echo "[!] Warning: Unknown package manager."
    echo "Please manually install the following packages:"
    echo "  - python3-tk (Tkinter)"
    echo "  - xrandr (usually in x11-xserver-utils or xorg-xrandr)"
    echo "  - xinput (usually in xinput or xorg-xinput)"
fi

# 2. Make the main script executable
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
chmod +x "${SCRIPT_DIR}/screen_rotator.py"

echo "============================================="
echo "[+] Setup completed successfully!"
echo "To run the GUI utility, execute:"
echo "  ${SCRIPT_DIR}/screen_rotator.py"
echo "To assign physical buttons, use:"
echo "  ${SCRIPT_DIR}/screen_rotator.py --rotate next"
echo "============================================="
