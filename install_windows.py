#!/usr/bin/env python3
"""Pure-Python installer for Windows 11 (avoids PowerShell MDP heuristics on AhnLab Safe Transaction PCs)."""
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parent
subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(root / "requirements.txt")], check=True)
dst = Path.home() / ".gemini" / "config" / "skills" / "computer-use"
dst.mkdir(parents=True, exist_ok=True)
shutil.copytree(root / "skills" / "computer-use", dst, dirs_exist_ok=True)
print(f"Installed /computer-use to {dst}")
subprocess.run([sys.executable, str(dst / "scripts" / "skydive_engine.py"), "doctor"], check=True)
