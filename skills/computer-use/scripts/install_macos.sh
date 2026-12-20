#!/usr/bin/env bash
set -euo pipefail
# Portable macOS Sequoia 15+ installer for Antigravity /computer-use (Skydive Edition)
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILLS_ROOT="$(cd "${SRC_DIR}/.." && pwd)"
DST_DIR="${HOME}/.gemini/config/skills/computer-use"
VOICE_DST_DIR="${HOME}/.gemini/config/skills/voice-skydive"

mkdir -p "${DST_DIR}"
cp -R "${SRC_DIR}/"* "${DST_DIR}/"
if [ -d "${SKILLS_ROOT}/voice-skydive" ]; then
  mkdir -p "${VOICE_DST_DIR}"
  cp -R "${SKILLS_ROOT}/voice-skydive/"* "${VOICE_DST_DIR}/"
  echo "✅ Installed /voice-skydive (Antigravity Voice Mode x Skydive) to ${VOICE_DST_DIR}"
fi
python3 -m pip install --quiet mss pyautogui pyperclip pillow numpy

echo "✅ Installed /computer-use (Skydive x Gemini Edition) to ${DST_DIR}"
echo "👉 On macOS Sequoia 15+, enable System Settings -> Privacy & Security -> Accessibility & Screen Recording for Terminal / Antigravity."
