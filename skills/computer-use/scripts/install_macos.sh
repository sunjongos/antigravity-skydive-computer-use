#!/usr/bin/env bash
set -euo pipefail
# Portable macOS Sequoia 15+ installer for Antigravity /computer-use (Skydive Edition)
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DST_DIR="${HOME}/.gemini/config/skills/computer-use"

mkdir -p "${DST_DIR}"
cp -R "${SRC_DIR}/"* "${DST_DIR}/"
python3 -m pip install --quiet mss pyautogui pyperclip pillow numpy

echo "✅ Installed /computer-use (Skydive x Gemini Edition) to ${DST_DIR}"
echo "👉 On macOS Sequoia 15+, enable System Settings -> Privacy & Security -> Accessibility & Screen Recording for Terminal / Antigravity."
