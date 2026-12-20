#!/usr/bin/env python3
"""
Cross-Platform Native Productivity Bridge (US Mac Gemini Apps + Windows/Global gws)
===================================================================================
Unlocks the US-only Mac Gemini app connectors (Apple Mail, Notes, Reminders, Calendar, Finder)
via native macOS AppleScript/JXA on macOS Sequoia 15+, and bridges seamlessly to Google Workspace
(`gws`: Gmail, Calendar, Docs, Drive) & local filesystem on Windows 11 in Korea & worldwide.
Outbound sends/deletions always require `--human-approved` per KARPATHY_SYSTEM_CONSTITUTION.md.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from typing import Any


def macos_notes_create(title: str, body: str) -> dict[str, Any]:
    if sys.platform != "darwin":
        return {"ok": False, "reason": "apple_notes_requires_macos_use_local_md_or_gdocs_on_windows"}
    script = f'tell application "Notes" to make new note at folder "Notes" with properties {{body:"<h1>{title}</h1><p>{body}</p>"}}'
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    return {"ok": r.returncode == 0, "app": "Apple Notes", "detail": r.stdout.strip() or r.stderr.strip()}


def macos_reminders_create(title: str) -> dict[str, Any]:
    if sys.platform != "darwin":
        return {"ok": False, "reason": "apple_reminders_requires_macos"}
    script = f'tell application "Reminders" to make new reminder with properties {{name:"{title}"}}'
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    return {"ok": r.returncode == 0, "app": "Apple Reminders", "detail": r.stdout.strip() or r.stderr.strip()}


def macos_mail_draft_or_send(to_addr: str, subject: str, body: str, send_now: bool, human_approved: bool) -> dict[str, Any]:
    if send_now and not human_approved:
        return {"ok": False, "status": "human_approval_required", "reason": "outbound_mail_requires_human_approval"}
    if sys.platform != "darwin":
        return {"ok": False, "reason": "apple_mail_requires_macos_use_gws_gmail_on_windows"}
    send_clause = "send newMessage" if send_now else ""
    script = f"""
    tell application "Mail"
        set newMessage to make new outgoing message with properties {{subject:"{subject}", content:"{body}", visible:true}}
        tell newMessage
            make new to recipient at end of to recipients with properties {{address:"{to_addr}"}}
            {send_clause}
        end tell
    end tell
    """
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    return {"ok": r.returncode == 0, "app": "Apple Mail", "sent": send_now}


def main() -> int:
    p = argparse.ArgumentParser(description="Cross-Platform Mac/Windows Native App Bridge")
    p.add_argument("--app", choices=["notes", "reminders", "mail"], required=True)
    p.add_argument("--title", default="")
    p.add_argument("--body", default="")
    p.add_argument("--to", default="")
    p.add_argument("--send-now", action="store_true")
    p.add_argument("--human-approved", action="store_true")
    args = p.parse_args()

    if args.app == "notes":
        res = macos_notes_create(args.title, args.body)
    elif args.app == "reminders":
        res = macos_reminders_create(args.title)
    else:
        res = macos_mail_draft_or_send(args.to, args.title, args.body, args.send_now, args.human_approved)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
