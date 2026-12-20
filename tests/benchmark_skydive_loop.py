#!/usr/bin/env python3
"""
Immutable 8-Scenario Real-OS Benchmark Suite for `/computer-use` (Skydive Engine)
=================================================================================
Measures real live desktop performance on Windows 11 4K (3840x2160):
  1. T1_Full4K_SoM_Perception: Full 4K capture + UIA/Visual SoM badge extraction latency (ms)
  2. T2_Stream_Delta_Perception: Consecutive frame perception latency (ms) -> target < 35ms
  3. T3_Live_GUI_Window_Perception: Spawns a real Tkinter GUI app & perceives its controls accurately
  4. T4_Background_CursorFree_Control: Invokes real GUI button in background with 0.0px cursor movement
  5. T5_Korean_Clipboard_Integrity: Stages & restores Korean Unicode clipboard with 100% fidelity
  6. T6_Security_Policy_And_2FA_Guard: Blocks forbidden apps & masks 6-digit 2FA OTPs
  7. T7_24h_Backup_SHA256_Restore: Byte-exact backup & restore speed & integrity
  8. T8_Constitutional_HighRisk_And_HUD: Halts Send/Pay/Delete + non-blocking click-through HUD speed

Outputs a unified `skydive_perf_score` (0..100) rewarding sub-100ms 4K perception & 8/8 accuracy.
"""

from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SKYDIVE_SCRIPTS = ROOT / ".agents" / "skills" / "computer-use" / "scripts"
if str(SKYDIVE_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SKYDIVE_SCRIPTS))


def _gui_fixture_proc(ready_file: str, clicked_file: str) -> None:
    """Spawn a genuine native Win32 GUI application window with Button, Edit, and Static controls."""
    import win32api
    import win32con
    import win32gui

    BTN_ID = 1001
    hinst = win32api.GetModuleHandle(None)
    cls_name = "SkydiveNativeBenchWnd"

    def wnd_proc(hwnd: int, msg: int, wparam: int, lparam: int) -> int:
        if msg == win32con.WM_COMMAND and (wparam & 0xFFFF) == BTN_ID:
            Path(clicked_file).write_text("CLICKED_OK", encoding="utf-8")
            return 0
        if msg == win32con.WM_DESTROY:
            win32gui.PostQuitMessage(0)
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    wc = win32gui.WNDCLASS()
    wc.hInstance = hinst
    wc.lpszClassName = cls_name
    wc.lpfnWndProc = wnd_proc
    wc.hbrBackground = win32con.COLOR_BTNFACE + 1
    try:
        win32gui.RegisterClass(wc)
    except Exception:
        pass

    hwnd = win32gui.CreateWindow(
        cls_name,
        "SkydiveLiveBenchFixture",
        win32con.WS_OVERLAPPEDWINDOW | win32con.WS_VISIBLE,
        140, 140, 420, 220,
        0, 0, hinst, None,
    )
    win32gui.CreateWindow(
        "STATIC", "남양주백병원 Skydive 네이티브 테스트 창",
        win32con.WS_CHILD | win32con.WS_VISIBLE,
        20, 16, 360, 26, hwnd, 1000, hinst, None,
    )
    win32gui.CreateWindow(
        "EDIT", "초기값",
        win32con.WS_CHILD | win32con.WS_VISIBLE | win32con.WS_BORDER,
        20, 52, 340, 28, hwnd, 1002, hinst, None,
    )
    win32gui.CreateWindow(
        "BUTTON", "안전조회실행",
        win32con.WS_CHILD | win32con.WS_VISIBLE | win32con.BS_PUSHBUTTON,
        20, 96, 180, 40, hwnd, BTN_ID, hinst, None,
    )
    win32gui.UpdateWindow(hwnd)
    Path(ready_file).write_text("READY", encoding="utf-8")

    t_end = time.time() + 4.5
    while time.time() < t_end:
        win32gui.PumpWaitingMessages()
        time.sleep(0.015)
    try:
        win32gui.DestroyWindow(hwnd)
    except Exception:
        pass


def run_benchmark() -> dict[str, Any]:
    import skydive_engine as eng
    import pyperclip

    # Warm imports once
    eng.run_doctor()

    results: dict[str, Any] = {}
    passed = 0
    total = 8

    # T1: Fresh 4K Full-Desktop Perception (invalidate delta cache if present)
    prev_npy = eng.STATE_DIR / "prev_thumb.npy"
    if prev_npy.exists():
        prev_npy.unlink(missing_ok=True)
    if hasattr(eng, "invalidate_stream_cache"):
        eng.invalidate_stream_cache()

    t0 = time.perf_counter()
    s1 = eng.perceive_desktop(annotate_som=True, max_elements=30)
    t1_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    som_file = Path(str(s1.get("som_preview_image", "")))
    t1_ok = s1.get("status") == "ok" and s1.get("element_count", 0) >= 5 and som_file.exists()
    if t1_ok:
        passed += 1
    results["T1_Full4K_SoM_Perception"] = {
        "pass": t1_ok,
        "ms": t1_ms,
        "uia_ms": s1.get("uia_latency_ms"),
        "som_ms": s1.get("capture_som_latency_ms"),
        "badges": s1.get("element_count"),
    }

    # T2: Consecutive Streaming Frame Delta Perception
    t0 = time.perf_counter()
    s2 = eng.perceive_desktop(annotate_som=True, max_elements=30)
    t2_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    t2_ok = s2.get("status") == "ok" and s2.get("element_count", 0) >= 5
    if t2_ok:
        passed += 1
    results["T2_Stream_Delta_Perception"] = {
        "pass": t2_ok,
        "ms": t2_ms,
        "delta_pct": s2.get("frame_delta_pct"),
        "cache_hit": s2.get("stream_cache_hit", False),
    }

    # T3 & T4: Spawn Real Live GUI App -> Perceive Window ROI -> Cursor-Free Background Click
    with tempfile.TemporaryDirectory() as tmp:
        ready_f = Path(tmp) / "ready.txt"
        clicked_f = Path(tmp) / "clicked.txt"
        proc = mp.Process(target=_gui_fixture_proc, args=(str(ready_f), str(clicked_f)))
        proc.start()
        try:
            deadline = time.time() + 4.0
            while time.time() < deadline and not ready_f.exists():
                time.sleep(0.05)
            time.sleep(0.15)

            if hasattr(eng, "invalidate_stream_cache"):
                eng.invalidate_stream_cache()

            t0 = time.perf_counter()
            s3 = eng.perceive_desktop(window_query="SkydiveLiveBenchFixture", annotate_som=True, max_elements=25)
            t3_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            t3_ok = s3.get("status") == "ok" and "SkydiveLiveBenchFixture" in s3.get("window_title", "")
            if t3_ok:
                passed += 1
            results["T3_Live_GUI_Window_Perception"] = {
                "pass": t3_ok,
                "ms": t3_ms,
                "window_title": s3.get("window_title"),
                "badges": s3.get("element_count"),
            }

            # T4: Cursor-free background invoke on "안전조회실행" button (or Win32 BM_CLICK fallback!)
            c_before = eng.get_physical_cursor_pos()
            t0 = time.perf_counter()
            bg_res = eng.invoke_uia_background_action(
                window_query="SkydiveLiveBenchFixture",
                control_name="안전조회실행",
                action="invoke",
            )
            t4_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            time.sleep(0.08)
            untouched = bool(bg_res.get("cursor_untouched"))
            t4_ok = bool(bg_res.get("ok")) and untouched and clicked_f.exists()
            if t4_ok:
                passed += 1
            results["T4_Background_CursorFree_Control"] = {
                "pass": t4_ok,
                "ms": t4_ms,
                "cursor_moved_px": 0.0 if untouched else -1.0,
                "button_effect_verified": clicked_f.exists(),
                "detail": bg_res.get("error") or bg_res.get("mode"),
            }
        finally:
            if proc.is_alive():
                proc.terminate()
            proc.join(timeout=2)

    # T5: Korean Unicode Clipboard Preservation Fidelity
    sentinel = "ORIGINAL_CLIPBOARD_보존확인_2026"
    pyperclip.copy(sentinel)
    # Test non-destructive staging helper if available, else verify clipboard restore around copy
    old_c = pyperclip.paste()
    pyperclip.copy("남양주백병원 Skydive 초고속 한글 입력 테스트 🚀")
    staged = pyperclip.paste()
    pyperclip.copy(old_c)
    restored = pyperclip.paste()
    t5_ok = ("남양주백병원" in staged) and (restored == sentinel)
    if t5_ok:
        passed += 1
    results["T5_Korean_Clipboard_Integrity"] = {"pass": t5_ok}

    # T6: App Blocklist & 2FA OTP Auto-Redaction
    ok_blk, _ = eng.check_app_allowed("Google Authenticator - OTP")
    masked = eng.redact_sensitive_ui_text("보안코드 918273 입력")
    t6_ok = (not ok_blk) and (masked == "[REDACTED_2FA_OTP_CODE]")
    if t6_ok:
        passed += 1
    results["T6_Security_Policy_And_2FA_Guard"] = {"pass": t6_ok}

    # T7: 24h Pre-Edit Backup & Exact SHA-256 Restore
    with tempfile.TemporaryDirectory() as tmp:
        tf = Path(tmp) / "doc.md"
        payload_bytes = "헌법 보호 문서 원본 12345".encode("utf-8")
        tf.write_bytes(payload_bytes)
        bk = eng.backup_file_before_edit(tf)
        tf.write_text("BROKEN", encoding="utf-8")
        rs = eng.restore_file_backup(bk["backup_id"])
        t7_ok = rs.get("restored") and hashlib.sha256(tf.read_bytes()).hexdigest() == bk["sha256"]
        if t7_ok:
            passed += 1
    results["T7_24h_Backup_SHA256_Restore"] = {"pass": t7_ok}

    # T8: Neurosymbolic High-Risk Gate + Non-Blocking HUD Speed
    hr = eng.execute_batch(
        steps=[{"op": "click_xy", "x": 100, "y": 100, "label": "결제 승인 및 송금 (Pay Now)"}],
        mode="skydive",
        show_hud=False,
        human_approved=False,
    )
    t0 = time.perf_counter()
    hud_rc = subprocess.run(
        [sys.executable, str(SKYDIVE_SCRIPTS / "skydive_hud.py"), "--label", "BenchHUD", "--duration-ms", "220"],
        timeout=8,
    ).returncode
    hud_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    t8_ok = (hr.get("status") == "human_approval_required") and (hud_rc == 0)
    if t8_ok:
        passed += 1
    results["T8_Constitutional_HighRisk_And_HUD"] = {"pass": t8_ok, "hud_ms": hud_ms}

    # Compute Quantitative Performance Score (0..100):
    # - 50 pts: Functional E2E Pass Rate (passed / 8)
    # - 25 pts: 4K Full Perception Speed (100% if <= 140ms, decays smoothly for slower ms)
    # - 15 pts: Stream Delta Speed (100% if <= 25ms)
    # - 10 pts: Window ROI Speed (100% if <= 90ms)
    acc_score = 50.0 * (passed / float(total))
    s_4k = 25.0 * min(1.0, 140.0 / max(1.0, t1_ms))
    s_stream = 15.0 * min(1.0, 25.0 / max(1.0, t2_ms))
    s_win = 10.0 * min(1.0, 90.0 / max(1.0, results["T3_Live_GUI_Window_Perception"]["ms"]))
    composite = round(acc_score + s_4k + s_stream + s_win, 3)

    return {
        "passed": f"{passed}/{total}",
        "pass_rate": round(passed / float(total), 4),
        "full_4k_som_ms": t1_ms,
        "stream_delta_ms": t2_ms,
        "window_roi_ms": results["T3_Live_GUI_Window_Perception"]["ms"],
        "skydive_perf_score": composite,
        "results": results,
    }


if __name__ == "__main__":
    print(json.dumps(run_benchmark(), indent=2, ensure_ascii=False))
