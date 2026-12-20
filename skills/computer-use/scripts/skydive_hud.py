#!/usr/bin/env python3
"""
Skydive Dynamic On-Screen HUD & Target Reticle Overlay
=======================================================
Projects a non-focus-stealing, click-through (WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_TOPMOST)
status banner and target highlight box onto the screen in real time, matching ChatGPT Skydive's
visual feedback UX without interfering with mouse clicks or keyboard focus.
"""

from __future__ import annotations

import argparse
import ctypes
import sys
import tkinter as tk


def _enable_dpi_awareness() -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                pass


def _make_window_click_through(hwnd: int) -> None:
    if sys.platform != "win32":
        return
    GWL_EXSTYLE = -20
    WS_EX_LAYERED = 0x00080000
    WS_EX_TRANSPARENT = 0x00000020
    WS_EX_TOPMOST = 0x00000008
    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_NOACTIVATE = 0x08000000
    user32 = ctypes.windll.user32
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongW(
        hwnd,
        GWL_EXSTYLE,
        style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
    )


def show_hud_overlay(
    label: str,
    duration_ms: int = 1100,
    target_box: tuple[int, int, int, int] | None = None,
) -> None:
    _enable_dpi_awareness()
    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.attributes("-alpha", 0.88)
    root.configure(bg="#0f172a")

    screen_w = root.winfo_screenwidth()
    pill_w = min(680, max(420, len(label) * 11 + 220))
    pill_h = 44
    pos_x = max(20, screen_w - pill_w - 36)
    pos_y = 24
    root.geometry(f"{pill_w}x{pill_h}+{pos_x}+{pos_y}")

    frame = tk.Frame(root, bg="#0f172a", highlightbackground="#38bdf8", highlightthickness=2)
    frame.pack(fill="both", expand=True)

    txt = f"⚡ SKYDIVE · {label}   [마우스 이동 / ESC 시 즉시 중단]"
    lbl = tk.Label(
        frame,
        text=txt,
        fg="#f8fafc",
        bg="#0f172a",
        font=("Malgun Gothic", 10, "bold"),
        padx=12,
        pady=6,
    )
    lbl.pack(fill="both", expand=True)

    reticle = None
    if target_box is not None:
        tx, ty, tw, th = target_box
        if tw > 2 and th > 2:
            reticle = tk.Toplevel(root)
            reticle.overrideredirect(True)
            reticle.attributes("-topmost", True)
            if sys.platform == "win32":
                reticle.configure(bg="#ff00ff")
                reticle.attributes("-transparentcolor", "#ff00ff")
            pad = 4
            rw, rh = tw + pad * 2, th + pad * 2
            reticle.geometry(f"{rw}x{rh}+{max(0, tx - pad)}+{max(0, ty - pad)}")
            canvas = tk.Canvas(reticle, width=rw, height=rh, bg="#ff00ff", highlightthickness=0)
            canvas.pack()
            canvas.create_rectangle(2, 2, rw - 2, rh - 2, outline="#00f5d4", width=3)

    root.update_idletasks()
    if sys.platform == "win32":
        _make_window_click_through(root.winfo_id())
        if reticle is not None:
            reticle.update_idletasks()
            _make_window_click_through(reticle.winfo_id())

    root.after(max(200, duration_ms), root.destroy)
    root.mainloop()


def main() -> int:
    p = argparse.ArgumentParser(description="Skydive Non-Blocking HUD Overlay")
    p.add_argument("--label", default="Active Desktop Perception", help="Status text")
    p.add_argument("--duration-ms", type=int, default=1100)
    p.add_argument("--box", help="Optional target box x,y,w,h")
    args = p.parse_args()

    box = None
    if args.box:
        parts = [int(v) for v in args.box.split(",")]
        if len(parts) == 4:
            box = (parts[0], parts[1], parts[2], parts[3])

    try:
        show_hud_overlay(args.label, args.duration_ms, box)
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
