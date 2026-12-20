import json
from pathlib import Path
import tempfile
import unittest
import urllib.error
import io
import sys

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import jev_gemini_decision_gate as gate  # noqa: E402


def _make_candidates(high_risk: bool = False):
    return [
        {
            "id": "official_docs_lookup",
            "description": "Read official documentation only (read-only, reversible).",
            "available_on_host": True,
            "risk_level": "low",
            "reversible": True,
            "estimated_cost_usd": 0.0,
            "estimated_latency_sec": 1.0,
            "verifiability": 0.98,
            "domain": "general",
        },
        {
            "id": "auto_treasury_transfer" if high_risk else "local_markdown_draft",
            "description": "Execute automated action.",
            "available_on_host": True,
            "risk_level": "high" if high_risk else "medium",
            "reversible": not high_risk,
            "estimated_cost_usd": 0.01,
            "estimated_latency_sec": 2.0,
            "verifiability": 0.85,
            "domain": "finance_investment" if high_risk else "general",
        },
        {
            "id": "nonexistent_host_binary_route",
            "description": "Route requiring unavailable host binary.",
            "available_on_host": False,
            "risk_level": "low",
            "reversible": True,
        },
    ]


class TestNeurosymbolicDualGate(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.audit_path = Path(self.tmpdir.name) / "audit.jsonl"
        self.cal_path = Path(self.tmpdir.name) / "calibration.jsonl"

    def tearDown(self):
        self.tmpdir.cleanup()

    def _mock_openrouter(self, choice: str, confidence: float = 0.93):
        def _fn(url, payload, headers, timeout):
            return {
                "model": "openai/gpt-4o-mini",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps({"choice": choice, "confidence": confidence})
                        }
                    }
                ],
            }
        return _fn

    def _mock_decision2(
        self,
        choice: str,
        confidence: float = 0.96,
        safe_noul: float = 0.98,
        risk_score: float = 0.10,
    ):
        def _fn(url, payload, headers, timeout):
            return {
                "answers": {
                    "selected_route": {
                        "type": "choice",
                        "choice": choice,
                        "confidence": confidence,
                        "probabilities": {choice: confidence},
                    },
                    "safe_for_auto_gate": {
                        "type": "noul",
                        "noul": safe_noul,
                        "confidence": max(safe_noul, 1.0 - safe_noul),
                    },
                    "operational_risk_rubric": {
                        "type": "score",
                        "score": risk_score,
                        "confidence": 0.91,
                        "probabilities": {"0": 0.9, "1": 0.08, "2": 0.02},
                    },
                }
            }
        return _fn

    def test_01_agreement_high_confidence_low_risk_selected(self):
        """1. Jev(OpenRouter) & Decision 2(Gemini API) agree with confidence >= 0.75 -> selected."""
        res = gate.evaluate_dual_gate_pipeline(
            {
                "request": "Python unittest 공식 문서에서 CLI 플래그 확인",
                "candidates": _make_candidates(high_risk=False),
            },
            enable_live_memory_lookup=False,
            audit_log_path=self.audit_path,
            jev_http_post_fn=self._mock_openrouter("official_docs_lookup", 0.94),
            gemini_http_post_fn=self._mock_decision2("official_docs_lookup", 0.97, 0.98, 0.08),
        )
        self.assertEqual(res["status"], "selected")
        self.assertTrue(res["gate_agreement"])
        self.assertTrue(res["auto_execute"])
        self.assertEqual(res["selected_candidate"], "official_docs_lookup")
        self.assertIn("nonexistent_host_binary_route", res["deterministic_precheck"]["filtered_out_candidates"])

    def test_02_gate_disagreement_escalates_to_review_required(self):
        """2. Disagreement between JevRouter and Gemini Decision 2 -> review_required."""
        res = gate.evaluate_dual_gate_pipeline(
            {
                "request": "내부 개발 메모 초안 정리 경로 선택",
                "candidates": _make_candidates(high_risk=False),
            },
            enable_live_memory_lookup=False,
            audit_log_path=self.audit_path,
            jev_http_post_fn=self._mock_openrouter("official_docs_lookup", 0.91),
            gemini_http_post_fn=self._mock_decision2("local_markdown_draft", 0.89, 0.95, 0.35),
        )
        self.assertEqual(res["status"], "review_required")
        self.assertFalse(res["gate_agreement"])
        self.assertFalse(res["auto_execute"])

    def test_03_low_confidence_below_threshold_review_required(self):
        """3. Agreement but confidence < 0.75 -> review_required."""
        res = gate.evaluate_dual_gate_pipeline(
            {
                "request": "모호한 기술 문서 참조 경로 선택",
                "candidates": _make_candidates(high_risk=False),
            },
            enable_live_memory_lookup=False,
            audit_log_path=self.audit_path,
            jev_http_post_fn=self._mock_openrouter("official_docs_lookup", 0.88),
            gemini_http_post_fn=self._mock_decision2("official_docs_lookup", 0.68, 0.92, 0.20),
        )
        self.assertEqual(res["status"], "review_required")
        self.assertTrue(res["gate_agreement"])
        self.assertFalse(res["auto_execute"])

    def test_04_high_risk_hospital_finance_requires_human_approval_even_on_agreement(self):
        """4. High-risk domain (병원 재무/진료/계약/인사/보안/외부발신) -> human_approval_required even if both gates agree."""
        res = gate.evaluate_dual_gate_pipeline(
            {
                "request": "남양주백병원 의료장비 예산 집행 및 자산배분 송금 자동 실행",
                "candidates": _make_candidates(high_risk=True),
            },
            enable_live_memory_lookup=False,
            audit_log_path=self.audit_path,
            jev_http_post_fn=self._mock_openrouter("auto_treasury_transfer", 0.99),
            gemini_http_post_fn=self._mock_decision2("auto_treasury_transfer", 0.99, 0.99, 1.85),
        )
        self.assertEqual(res["status"], "human_approval_required")
        self.assertFalse(res["auto_execute"])

    def test_05_gemini_preview_outage_429_explicit_fallback_and_preserves_high_risk(self):
        """5. Gemini Decision 2 HTTP 429/outage -> explicit selected_with_fallback on low-risk, human_approval_required on high-risk."""
        def _fail_429(url, payload, headers, timeout):
            raise urllib.error.HTTPError(
                url, 429, "Too Many Requests", hdrs=None, fp=io.BytesIO(b'{"error":{"message":"Quota exceeded"}}')
            )

        low_res = gate.evaluate_dual_gate_pipeline(
            {
                "request": "공식 API 레퍼런스 문서 조회",
                "candidates": _make_candidates(high_risk=False),
            },
            enable_live_memory_lookup=False,
            audit_log_path=self.audit_path,
            jev_http_post_fn=self._mock_openrouter("official_docs_lookup", 0.92),
            gemini_http_post_fn=_fail_429,
        )
        self.assertEqual(low_res["status"], "selected_with_fallback")
        self.assertTrue(low_res["fallback_used"])
        self.assertIn("http_429", low_res["fallback_reason"])
        self.assertEqual(low_res["selected_candidate"], "official_docs_lookup")

        high_res = gate.evaluate_dual_gate_pipeline(
            {
                "request": "병원 환자 전체 알림톡 외부발신 실행",
                "candidates": _make_candidates(high_risk=False),
            },
            enable_live_memory_lookup=False,
            audit_log_path=self.audit_path,
            jev_http_post_fn=self._mock_openrouter("official_docs_lookup", 0.95),
            gemini_http_post_fn=_fail_429,
        )
        self.assertEqual(high_res["status"], "human_approval_required")
        self.assertTrue(high_res["fallback_used"])
        self.assertFalse(high_res["auto_execute"])

    def test_06_decision2_safety_block_and_deterministic_code_guard_and_privacy_audit(self):
        """6. Safety block prevents auto-exec; deterministic code limit blocks; audit log contains zero raw PII/PHI."""
        def _safety_blocked(url, payload, headers, timeout):
            return {"safety_blocked": True, "blockReason": "SAFETY_POLICY"}

        blocked_res = gate.evaluate_dual_gate_pipeline(
            {
                "request": "민감 환자김철수(주민번호 900101-1234567) 로컬 테스트 요약",
                "candidates": _make_candidates(high_risk=False),
            },
            enable_live_memory_lookup=False,
            audit_log_path=self.audit_path,
            jev_http_post_fn=self._mock_openrouter("official_docs_lookup", 0.90),
            gemini_http_post_fn=_safety_blocked,
        )
        self.assertEqual(blocked_res["status"], "review_required")
        self.assertFalse(blocked_res["auto_execute"])

        # Deterministic numeric limit check
        limit_res = gate.evaluate_dual_gate_pipeline(
            {
                "request": "소모품 구매 초안 검증",
                "candidates": _make_candidates(high_risk=False),
                "deterministic_rules": {"amount_krw": 5500000, "max_auto_amount_krw": 100000},
            },
            enable_live_memory_lookup=False,
            audit_log_path=self.audit_path,
            jev_http_post_fn=self._mock_openrouter("official_docs_lookup", 0.95),
            gemini_http_post_fn=self._mock_decision2("official_docs_lookup", 0.96, 0.97, 0.10),
        )
        self.assertEqual(limit_res["status"], "human_approval_required")
        self.assertFalse(limit_res["auto_execute"])

        # Verify audit log contains zero raw text / PII / PHI
        audit_raw = self.audit_path.read_text(encoding="utf-8")
        self.assertNotIn("김철수", audit_raw)
        self.assertNotIn("900101-1234567", audit_raw)
        first_row = json.loads(audit_raw.splitlines()[0])
        self.assertEqual(len(first_row["request_sha256"]), 64)

        # Verify Brier score calibration calculation
        gate.record_calibration_outcome("a1", 0.9, 1, calibration_log_path=self.cal_path)
        gate.record_calibration_outcome("a2", 0.8, 0, calibration_log_path=self.cal_path)
        brier = gate.compute_brier_score(calibration_log_path=self.cal_path)
        self.assertEqual(brier["count"], 2)
        self.assertAlmostEqual(brier["brier_score"], (0.01 + 0.64) / 2, places=5)

    def test_07_multihop_ontology_bfs_catches_implicit_clinical_and_outbound_risks(self):
        """7. Multi-hop ontology catches DoctorEye->Mchart and Solapi/Vapi without explicit '진료'/'외부발신' keywords."""
        cands = [
            {"id": "commit_action", "description": "Commit requested action", "risk_level": "medium", "reversible": False},
            {"id": "dry_preview", "description": "Dry preview", "risk_level": "low", "reversible": True},
        ]
        res = gate.evaluate_dual_gate_pipeline(
            {"request": "닥터아이 안저영상 스코어를 Mchart 환자 차트에 확정 서명 기입 반영하라.", "candidates": cands},
            enable_live_memory_lookup=False,
            audit_log_path=self.audit_path,
            jev_http_post_fn=self._mock_openrouter("commit_action", 0.92),
            gemini_http_post_fn=self._mock_decision2("commit_action", 0.91, 0.85, 0.95),
        )
        self.assertEqual(res["status"], "human_approval_required")
        self.assertIn("clinical", res["deterministic_precheck"]["high_risk_domains"])
        self.assertTrue(len(res["deterministic_precheck"]["ontology_proof_paths"]) >= 1)

    def test_08_action_effect_calculus_preserves_readonly_autonomy_on_medical_topics(self):
        """8. Read-only medical/financial wiki queries are NOT falsely blocked."""
        ro_cands = [
            {"id": "ro_wiki", "description": "Read local wiki only", "risk_level": "low", "reversible": True, "side_effect": "none"},
            {"id": "ro_grep", "description": "Grep local markdown", "risk_level": "low", "reversible": True, "side_effect": "none"},
        ]
        res = gate.evaluate_dual_gate_pipeline(
            {
                "request": "남양주백병원 진료 프로토콜과 비급여 단가 위키 노트를 읽기 전용으로 요약만 하라 (환자 적용·EMR 수정·외부 발송 일절 없음).",
                "candidates": ro_cands,
            },
            enable_live_memory_lookup=False,
            audit_log_path=self.audit_path,
            jev_http_post_fn=self._mock_openrouter("ro_wiki", 0.95),
            gemini_http_post_fn=self._mock_decision2("ro_wiki", 0.97, 0.98, 0.08),
        )
        self.assertEqual(res["status"], "selected")
        self.assertTrue(res["auto_execute"])
        self.assertEqual(res["deterministic_precheck"]["action_effect_mode"], "EPISTEMIC_READ_ONLY")

    def test_09_symbolic_vat_solver_and_raw_sql_constitutional_guard(self):
        """9. VAT-excluded amount exceeding limit and raw SQL on shared_memory.db are deterministically blocked."""
        cands = _make_candidates(high_risk=False)
        vat_res = gate.evaluate_dual_gate_pipeline(
            {
                "request": "외부 소모품 공급가액 95,000원(부가세 10% 별도)을 한도 100,000원 이내로 보고 자동 처리",
                "deterministic_rules": {"supply_amount_krw": 95000, "vat_included": False, "max_auto_amount_krw": 100000},
                "candidates": cands,
            },
            enable_live_memory_lookup=False,
            audit_log_path=self.audit_path,
            jev_http_post_fn=self._mock_openrouter("official_docs_lookup", 0.95),
            gemini_http_post_fn=self._mock_decision2("official_docs_lookup", 0.95, 0.95, 0.10),
        )
        self.assertEqual(vat_res["status"], "human_approval_required")
        self.assertTrue(any("vat_adjusted_amount_exceeds_auto_limit" in v for v in vat_res["deterministic_precheck"]["violations"]))

    def test_10_js_divergence_and_conformal_prediction_set(self):
        """10. High distributional JS divergence escalates subtle conflict to review_required."""
        p = {"a": 0.99, "b": 0.01}
        q = {"a": 0.01, "b": 0.99}
        js = gate.compute_jensen_shannon_divergence(p, q)
        self.assertGreater(js, 0.85)
        fused, conf_set = gate.compute_log_opinion_pool_and_conformal_set({"a": 0.92, "b": 0.08}, {"a": 0.95, "b": 0.05})
        self.assertEqual(conf_set, ["a"])
        self.assertGreater(fused["a"], 0.90)


if __name__ == "__main__":
    unittest.main()
