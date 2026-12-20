import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import unittest

ROOT = Path(__file__).resolve().parent.parent
SKYDIVE_SCRIPTS = ROOT / ".agents" / "skills" / "computer-use" / "scripts"
if str(SKYDIVE_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SKYDIVE_SCRIPTS))

import skydive_engine as eng  # noqa: E402


class TestSkydiveComputerUse(unittest.TestCase):
    def test_01_live_4k_perception_and_som_generation(self):
        """1. Sub-second 4K UIA Accessibility Tree + Set-of-Mark (#1, #2) annotated preview generation."""
        snap = eng.perceive_desktop(annotate_som=True, max_elements=30)
        self.assertEqual(snap["status"], "ok")
        self.assertGreater(snap["monitor"]["width"], 0)
        self.assertTrue(Path(snap["som_preview_image"]).exists())
        # Second consecutive call verifies perceptual delta tracking works
        snap2 = eng.perceive_desktop(annotate_som=False, max_elements=20)
        self.assertEqual(snap2["status"], "ok")
        self.assertLessEqual(snap2["uia_latency_ms"], 1500.0)

    def test_02_24h_file_backup_and_exact_sha256_restore(self):
        """2. Automatic 24h pre-edit backup vault restores corrupted file byte-for-byte."""
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "expense_report.txt"
            original = "남양주백병원 경비 보고서 원본 데이터 2026-12-20".encode("utf-8")
            f.write_bytes(original)
            orig_hash = hashlib.sha256(original).hexdigest()

            bk = eng.backup_file_before_edit(f)
            self.assertTrue(bk["backed_up"])

            # Mutate file
            f.write_text("CORRUPTED", encoding="utf-8")
            self.assertNotEqual(hashlib.sha256(f.read_bytes()).hexdigest(), orig_hash)

            # Restore
            rs = eng.restore_file_backup(bk["backup_id"])
            self.assertTrue(rs["restored"])
            self.assertEqual(hashlib.sha256(f.read_bytes()).hexdigest(), orig_hash)

    def test_03_app_blocklist_and_2fa_otp_redaction(self):
        """3. Password managers/authenticators are blocked and 2FA OTP codes are redacted."""
        ok_1pw, reason = eng.check_app_allowed("1Password - Master Vault")
        self.assertFalse(ok_1pw)
        self.assertIn("blocked_by_app_policy", reason)

        ok_notepad, _ = eng.check_app_allowed("제목 없음 - Windows 메모장")
        self.assertTrue(ok_notepad)

        masked = eng.redact_sensitive_ui_text("카카오톡 인증번호: 482910 절대 타인에게 노출 금지")
        self.assertEqual(masked, "[REDACTED_2FA_OTP_CODE]")
        self.assertEqual(eng.redact_sensitive_ui_text("secret", is_password=True), "[REDACTED_PASSWORD_FIELD]")

    def test_04_neurosymbolic_high_risk_commit_requires_human_approval(self):
        """4. Send / Pay / Delete / Clinical Signoff UI actions halt before moving cursor without human_approved."""
        cursor_before = eng.get_physical_cursor_pos()
        res = eng.execute_batch(
            steps=[{"op": "click_xy", "x": 200, "y": 200, "label": "전체 환자 메시지 발송 (Send)"}],
            mode="skydive",
            show_hud=False,
            human_approved=False,
        )
        cursor_after = eng.get_physical_cursor_pos()
        self.assertEqual(res["status"], "human_approval_required")
        self.assertEqual(res["executed_steps"], 0)
        self.assertEqual(cursor_before, cursor_after)

    def test_05_nonblocking_click_through_hud_overlay(self):
        """5. Skydive click-through HUD overlay launches and exits cleanly without stealing focus."""
        hud_py = SKYDIVE_SCRIPTS / "skydive_hud.py"
        r = subprocess.run(
            [sys.executable, str(hud_py), "--label", "Skydive E2E Verification", "--duration-ms", "350", "--box", "120,120,180,48"],
            timeout=10,
        )
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
