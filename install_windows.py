#!/usr/bin/env python3
"""Pure-Python installer for Windows 11 (avoids PowerShell MDP heuristics on AhnLab Safe Transaction PCs)."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parent
subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(root / "requirements.txt")], check=True)

skills_base = Path.home() / ".gemini" / "config" / "skills"
for skill_name in ("computer-use", "voice-skydive"):
    src = root / "skills" / skill_name
    if src.is_dir():
        dst = skills_base / skill_name
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, dst, dirs_exist_ok=True)
        print(f"Installed /{skill_name} to {dst}")

# Register luca_computer MCP server safely into Antigravity mcp_config.json if present
mcp_cfg = Path.home() / ".gemini" / "antigravity" / "mcp_config.json"
mcp_script = root / "mcp" / "mcp_computer_chrome.py"
if mcp_script.exists():
    try:
        mcp_cfg.parent.mkdir(parents=True, exist_ok=True)
        data = json.loads(mcp_cfg.read_text(encoding="utf-8")) if mcp_cfg.exists() else {}
        servers = data.setdefault("mcpServers", {})
        if "luca_computer" not in servers:
            servers["luca_computer"] = {
                "command": sys.executable,
                "args": [str(mcp_script)],
                "env": {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
            }
            mcp_cfg.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"Registered luca_computer MCP server in {mcp_cfg}")
    except Exception as exc:
        print(f"Note: Skipped MCP auto-registration ({exc})")

subprocess.run([sys.executable, str(skills_base / "computer-use" / "scripts" / "skydive_engine.py"), "doctor"], check=True)
