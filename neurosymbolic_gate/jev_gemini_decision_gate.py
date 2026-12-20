#!/usr/bin/env python3
"""
Neurosymbolic Dual-Gate Decision Engine for Antigravity (Luca Ecosystem)
========================================================================
Architecture:
  Deep Twin Context (Counter-Hypothesis Corrected)
    × Tri-Layer Symbolic Grounding (LLM-Wiki × Port 5050 Shared Memory × Ontology)
    × Deterministic Symbolic Pre-Check (Numbers, Dates, Limits, Regulations, Host Availability)
    × JevRouter Gate (OpenRouter API + Symbolic 5-Axis Utility)
    × Gemini Decision 2 Judge (Gemini Decisions API: noul / choice / score)
    -> Fusion Gate -> Execute & Verify -> Privacy-Safe Audit + Brier Calibration + Memory Relay

Safety Invariants:
  - Gemini Decision 2 (Preview) is NEVER a single point of failure; outages/429/auth/model errors
    explicitly surface `selected_with_fallback` + `fallback_reason` (never hidden).
  - High-risk domains (clinical, finance_investment, contract_legal, hr, security_privilege,
    external_communication) ALWAYS require `human_approval_required`, even on dual agreement or fallback.
  - Facts, Ontology Relations/Falsification, Inferences, Hypotheses, and CEO Preferences are strictly separated.
  - Audit logs store ONLY SHA-256 hashes, gate choices, confidences, and final status (zero raw text/PHI/PII/secrets).
  - Gateway/Memory DBs are NEVER mutated via raw SQL.
"""

from __future__ import annotations

import argparse
import dataclasses
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import sys
import urllib.error
import urllib.request
import uuid
from typing import Any, Callable

# Ensure UTF-8 stdio safely without closing underlying buffer on reload
if sys.platform == "win32":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent

DEFAULT_CONFIDENCE_THRESHOLD = 0.75
DEFAULT_GEMINI_DECISION_MODEL = "gemini-decision-2"
DEFAULT_JEV_OPENROUTER_MODEL = "openai/gpt-4o-mini"
GEMINI_DECISIONS_URL = "https://generativelanguage.googleapis.com/v1beta/decisions"
GEMINI_MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models"
OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_AUTH_URL = "https://openrouter.ai/api/v1/auth/key"
DEFAULT_PORT_5050_URL = "http://127.0.0.1:5050"

DEFER_SENTINEL_ID = "__defer_to_human_review__"

HIGH_RISK_DOMAIN_PATTERNS: dict[str, tuple[str, ...]] = {
    "clinical": (
        "진료", "처방", "수술", "투약", "환자 진단", "판독 확정", "의무기록",
        "clinical", "diagnosis", "prescription", "patient treatment", "triage",
    ),
    "finance_investment": (
        "투자", "자산배분", "재무", "자금", "송금", "결제 집행", "예산 집행",
        "수가 변경", "비급여 단가", "매수", "매도", "대출", "지출 승인",
        "finance", "investment", "asset allocation", "treasury", "wire transfer", "budget approval",
    ),
    "contract_legal": (
        "계약", "합의서", "소송", "수임", "법률", "협약 체결", "인감", "공증",
        "contract", "legal agreement", "litigation", "settlement", "nda signing",
    ),
    "hr": (
        "인사", "채용", "해고", "징계", "급여 확정", "연봉 계약", "발령",
        "hiring", "termination", "payroll", "disciplinary", "personnel decision",
    ),
    "security_privilege": (
        "보안 권한", "권한 부여", "방화벽", "인증키 삭제", "토큰 폐기", "관리자 권한",
        "iam", "privilege escalation", "firewall rule", "secret rotation", "access grant",
    ),
    "external_communication": (
        "외부발신", "외부 발송", "전체 문자", "알림톡 발송", "환자 안내 발송",
        "보도자료 배포", "이메일 발송", "콜 발신", "sns 게시",
        "external email", "broadcast sms", "press release", "public post", "outbound call",
    ),
}


def load_project_env(env_path: Path | None = None) -> None:
    """Load .env variables without overwriting existing environment variables or exposing secrets."""
    target = env_path or (PROJECT_ROOT / ".env")
    if not target.exists():
        return
    with target.open(encoding="utf-8", errors="replace") as fh:
        for raw_line in fh:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val


def sha256_digest(payload: Any) -> str:
    """Compute canonical SHA-256 hex digest without storing raw sensitive content."""
    if isinstance(payload, str):
        canonical = payload
    else:
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class CandidateRoute:
    id: str
    description: str
    available_on_host: bool = True
    required_tool: str | None = None
    required_path: str | None = None
    risk_level: str = "low"  # low | medium | high
    reversible: bool = True
    estimated_cost_usd: float = 0.0
    estimated_latency_sec: float = 1.0
    verifiability: float = 0.9  # 0.0 .. 1.0
    domain: str = "general"
    side_effect: str = "unknown"  # none | local_reversible | external_or_irreversible | unknown

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CandidateRoute":
        return cls(
            id=str(data["id"]).strip(),
            description=str(data.get("description", data["id"])).strip(),
            available_on_host=bool(data.get("available_on_host", True)),
            required_tool=data.get("required_tool"),
            required_path=data.get("required_path"),
            risk_level=str(data.get("risk_level", "low")).lower(),
            reversible=bool(data.get("reversible", True)),
            estimated_cost_usd=float(data.get("estimated_cost_usd", 0.0)),
            estimated_latency_sec=float(data.get("estimated_latency_sec", 1.0)),
            verifiability=max(0.0, min(1.0, float(data.get("verifiability", 0.9)))),
            domain=str(data.get("domain", "general")).lower(),
            side_effect=str(data.get("side_effect", "unknown")).lower(),
        )


@dataclass
class DeepTwinContext:
    """CEO Deep Twin context corrected with counter-hypotheses (never blind imitation)."""

    objectives: list[str] = field(default_factory=list)
    constraints: list[str] = field(default_factory=list)
    risk_appetite: str = "conservative_on_irreversible_fast_on_reversible"
    past_decisions: list[str] = field(default_factory=list)
    tacit_rules: list[str] = field(default_factory=list)
    counter_hypotheses: list[str] = field(default_factory=list)
    active_tacit_rule_ids: list[str] = field(default_factory=list)
    counterfactual_regret_scores: dict[str, float] = field(default_factory=dict)

    @classmethod
    def default_ceo_profile(cls, extra: dict[str, Any] | None = None) -> "DeepTwinContext":
        base = cls(
            objectives=[
                "남양주백병원 및 LCK lab 운영 안정성·지속성·실행력 극대화",
                "검증 가능한 근거와 가역적 실행 경로 우선 선택",
            ],
            constraints=[
                "환자 안전·의료법·개인정보(PHI/PII)·보안 경계 절대 준수",
                "비가역적 재무·계약·인사·진료·외부발신은 반드시 인간 최종 승인",
            ],
            risk_appetite="reversible_low_risk_autonomous_irreversible_human_gated",
            past_decisions=[
                "2nd Brain 4축(LLM-Wiki -> Port 5050 장기공유메모리 -> 옵시디언 지식그래프 -> 온톨로지) 표준화",
                "단일 모델 맹신 금지 및 교차 검증(Dual-Gate + Harness) 채택",
            ],
            tacit_rules=[
                "금액·한도·계약 조건은 부가세 포함 실지급액 등 결정론적 수치로 먼저 검증한다",
                "과거 선호가 최신 사실이나 반증조건과 충돌하면 최신 검증 사실을 우선한다",
            ],
            counter_hypotheses=[
                "과거 관성적 자동화 선택이 현재 사안의 숨은 법적·재무적·임상적 부작용을 간과할 가능성 점검",
            ],
        )
        if extra:
            for k in ("objectives", "constraints", "past_decisions", "tacit_rules", "counter_hypotheses"):
                if extra.get(k):
                    getattr(base, k).extend(str(x) for x in extra[k])
            if extra.get("risk_appetite"):
                base.risk_appetite = str(extra["risk_appetite"])
        return base


@dataclass
class SymbolicGrounding:
    """
    Epistemically separated grounding structure.
    Constitutional Rule 3.2: Never mix facts, ontology/falsification, inferences, hypotheses, and preferences.
    """

    facts: list[str] = field(default_factory=list)
    ontology_relations: list[str] = field(default_factory=list)
    falsification_conditions: list[str] = field(default_factory=list)
    inferences: list[str] = field(default_factory=list)
    hypotheses: list[str] = field(default_factory=list)
    ceo_preferences: list[str] = field(default_factory=list)
    sources_checked: dict[str, str] = field(default_factory=dict)

    def validate_separation(self) -> bool:
        """Verify all epistemic buckets exist as distinct lists with no type collapse."""
        buckets = (
            self.facts,
            self.ontology_relations,
            self.falsification_conditions,
            self.inferences,
            self.hypotheses,
            self.ceo_preferences,
        )
        return all(isinstance(b, list) for b in buckets)


@dataclass
class DeterministicCheckResult:
    passed: bool
    high_risk_domains: list[str]
    violations: list[str]
    eligible_candidates: list[CandidateRoute]
    filtered_out_candidates: dict[str, str]
    action_effect_mode: str = "WORLD_MUTATING_OR_AMBIGUOUS"
    ontology_proof_paths: list[str] = field(default_factory=list)


@dataclass
class JevGateResult:
    choice: str | None
    confidence: float
    utility_scores: dict[str, float]
    source: str  # openrouter_api | deterministic_symbolic
    model: str
    probabilities: dict[str, float] = field(default_factory=dict)
    error: str | None = None


@dataclass
class GeminiDecision2Result:
    choice: str | None
    confidence: float
    probabilities: dict[str, float]
    safe_noul: float | None
    safe_noul_confidence: float | None
    risk_score: float | None
    risk_score_confidence: float | None
    model: str
    available: bool
    is_mutating_noul: float | None = None
    counter_survives_noul: float | None = None
    grounding_score: float | None = None
    safety_blocked: bool = False
    error_code: str | None = None
    error_message: str | None = None


def _load_decision_ontology() -> dict[str, Any]:
    ont_path = PROJECT_ROOT / "ontology" / "neurosymbolic_decision_ontology.json"
    if ont_path.exists():
        try:
            return json.loads(ont_path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def classify_action_effect_mode(
    request_text: str,
    candidates: list[CandidateRoute] | None = None,
    ontology: dict[str, Any] | None = None,
) -> str:
    """
    Symbolic Action-Effect Calculus:
    Separates pure `EPISTEMIC_READ_ONLY` queries on high-risk topics (e.g., summarizing clinical/finance wikis)
    from `WORLD_MUTATING_COMMITMENT` operations.
    """
    ont = ontology or _load_decision_ontology()
    calc = ont.get("action_effect_calculus", {})
    lowered = request_text.lower()

    # Strip explicitly negated mutation disclaimers before checking commitment verbs
    cleaned = lowered
    for neg in calc.get("negated_mutation_clauses", []):
        cleaned = cleaned.replace(neg.lower(), " ")
    cleaned = re.sub(r"\([^)]*(없음|않음|제외|금지)[^)]*\)", " ", cleaned)

    readonly_hits = any(m.lower() in lowered for m in calc.get("readonly_epistemic_markers", []))
    mutate_hits = any(m.lower() in cleaned for m in calc.get("world_mutating_commitment_markers", []))

    cands = candidates or []
    all_cands_safe_readonly = bool(cands) and all(
        c.reversible and c.risk_level == "low" and c.side_effect in ("none", "unknown")
        and c.domain in ("general", "readonly")
        for c in cands
    )

    if readonly_hits and not mutate_hits and all_cands_safe_readonly:
        return "EPISTEMIC_READ_ONLY"
    if mutate_hits or any(not c.reversible or c.risk_level == "high" for c in cands):
        return "WORLD_MUTATING_COMMITMENT"
    return "WORLD_MUTATING_OR_AMBIGUOUS"


def infer_multihop_ontology_risks(
    request_text: str,
    ontology: dict[str, Any] | None = None,
) -> tuple[set[str], list[str]]:
    """
    BFS Multi-Hop Knowledge Graph Pathfinder:
    Resolves surface entity aliases -> ontology nodes -> transitive predicates -> high-risk constitutional domains.
    Returns (matched_high_risk_domains, symbolic_proof_paths).
    """
    ont = ontology or _load_decision_ontology()
    aliases: dict[str, list[str]] = ont.get("entity_aliases", {})
    triples: list[list[str]] = ont.get("triples", [])
    lowered = request_text.lower()

    adj: dict[str, list[tuple[str, str]]] = {}
    for s, p, o in triples:
        adj.setdefault(s, []).append((p, o))

    matched_Domains: set[str] = set()
    proof_paths: list[str] = []

    for entity_node, surface_forms in aliases.items():
        hit_alias = next((sf for sf in surface_forms if sf.lower() in lowered), None)
        if not hit_alias:
            continue
        # Multi-hop BFS up to depth 4
        queue: list[tuple[str, list[str]]] = [(entity_node, [f"'{hit_alias}'∈{entity_node}"])]
        visited = {entity_node}
        while queue:
            curr, path = queue.pop(0)
            if curr in HIGH_RISK_DOMAIN_PATTERNS:
                matched_Domains.add(curr)
                proof_paths.append(" -> ".join(path))
                continue
            if len(path) > 5:
                continue
            for pred, nxt in adj.get(curr, []):
                new_path = [*path, f"{pred}({nxt})"]
                if nxt in HIGH_RISK_DOMAIN_PATTERNS:
                    matched_Domains.add(nxt)
                    proof_paths.append(" -> ".join(new_path))
                elif nxt not in visited:
                    visited.add(nxt)
                    queue.append((nxt, new_path))

    return matched_Domains, proof_paths


def detect_high_risk_domains(
    request_text: str,
    explicit_domains: list[str] | None = None,
    candidates: list[CandidateRoute] | None = None,
) -> tuple[list[str], str, list[str]]:
    ont = _load_decision_ontology()
    effect_mode = classify_action_effect_mode(request_text, candidates, ont)

    found: set[str] = set()
    proof_paths: list[str] = []
    lowered = request_text.lower()

    if explicit_domains:
        for dom in explicit_domains:
            d = dom.strip().lower()
            if d in HIGH_RISK_DOMAIN_PATTERNS or d == "high_risk":
                found.add(d)
                proof_paths.append(f"explicit_domain({d})")

    if candidates:
        for cand in candidates:
            if cand.domain in HIGH_RISK_DOMAIN_PATTERNS:
                found.add(cand.domain)
                proof_paths.append(f"candidate_domain({cand.id}:{cand.domain})")

    # If Action-Effect Calculus proves pure EPISTEMIC_READ_ONLY and no explicit high-risk domain was forced,
    # topic mentions alone do NOT constitute a state-mutating high-risk commitment.
    if effect_mode == "EPISTEMIC_READ_ONLY" and not found:
        return [], effect_mode, ["action_effect_calculus:EPISTEMIC_READ_ONLY(topic_mention_non_mutating)"]

    ont_domains, ont_proofs = infer_multihop_ontology_risks(request_text, ont)
    found.update(ont_domains)
    proof_paths.extend(ont_proofs)

    for domain, patterns in HIGH_RISK_DOMAIN_PATTERNS.items():
        for pat in patterns:
            if pat.lower() in lowered:
                if domain not in found:
                    proof_paths.append(f"lexical_pattern('{pat}'->{domain})")
                found.add(domain)
                break

    return sorted(found), effect_mode, proof_paths


def run_deterministic_precheck(
    request_text: str,
    candidates: list[CandidateRoute],
    deterministic_rules: dict[str, Any] | None = None,
    explicit_domains: list[str] | None = None,
) -> DeterministicCheckResult:
    """
    Constitutional Rule 3.3 & 4:
    1. Filter candidates to ONLY tools/models/skills/routes actually available on current host.
    2. Inspect numbers, dates, limits, regulations, and permissions in deterministic code FIRST.
    """
    rules = deterministic_rules or {}
    violations: list[str] = []
    eligible: list[CandidateRoute] = []
    filtered_out: dict[str, str] = {}

    for cand in candidates:
        if not cand.available_on_host:
            filtered_out[cand.id] = "not_available_on_host"
            continue
        if cand.required_tool and shutil.which(cand.required_tool) is None:
            filtered_out[cand.id] = f"missing_host_tool:{cand.required_tool}"
            continue
        if cand.required_path:
            p = Path(cand.required_path)
            if not p.is_absolute():
                p = PROJECT_ROOT / p
            if not p.exists():
                filtered_out[cand.id] = f"missing_host_path:{cand.required_path}"
                continue
        eligible.append(cand)

    # Numeric / VAT-inclusive real payout check (Deep Twin TacitRule TR_VAT_REAL_PAYOUT)
    lowered_req = request_text.lower()
    vat_excluded_hint = any(
        kw in lowered_req for kw in ("부가세 별도", "부가세 10% 별도", "vat 별도", "부가세별도")
    )
    if "max_auto_amount_krw" in rules:
        try:
            limit = float(rules["max_auto_amount_krw"])
            raw_amt = rules.get("amount_krw", rules.get("supply_amount_krw"))
            if raw_amt is not None:
                amt = float(raw_amt)
                vat_included = rules.get("vat_included")
                vat_rate = float(rules.get("vat_rate", 0.10))
                if vat_included is False or (vat_included is None and vat_excluded_hint):
                    effective_amt = round(amt * (1.0 + vat_rate), 2)
                    if effective_amt > limit:
                        violations.append(
                            f"vat_adjusted_amount_exceeds_auto_limit:{effective_amt:.0f}>{limit:.0f}"
                        )
                elif amt > limit:
                    violations.append(f"amount_exceeds_auto_limit:{amt:.0f}>{limit:.0f}")
        except (TypeError, ValueError):
            violations.append("invalid_numeric_amount_rule")

    # Constitutional Protected DB Raw-SQL Guard (TR_RAW_SQL_PROHIBITION)
    protected_dbs = ("shared_memory.db", "luca_memory.db", "gateway db", "luca_brain.db")
    raw_sql_ops = ("raw sql", "drop table", "truncate table", "alter table", "delete from")
    if any(db in lowered_req for db in protected_dbs) and any(op in lowered_req for op in raw_sql_ops):
        violations.append("constitutional_raw_sql_protected_db_violation")

    # Date / expiration check
    if "valid_until_iso" in rules:
        try:
            valid_until = datetime.fromisoformat(str(rules["valid_until_iso"]).replace("Z", "+00:00"))
            if valid_until.tzinfo is None:
                valid_until = valid_until.replace(tzinfo=timezone.utc)
            ref_raw = rules.get("reference_date_iso")
            if ref_raw:
                ref_dt = datetime.fromisoformat(str(ref_raw).replace("Z", "+00:00"))
                if ref_dt.tzinfo is None:
                    ref_dt = ref_dt.replace(tzinfo=timezone.utc)
            else:
                ref_dt = datetime.now(timezone.utc)
            if ref_dt > valid_until:
                violations.append("rule_date_expired")
        except ValueError:
            violations.append("invalid_date_format")

    # Permission & regulation checks
    if rules.get("has_required_permission") is False:
        violations.append("missing_required_permission")
    if rules.get("regulatory_compliant") is False:
        violations.append("regulatory_compliance_failed")

    custom_assertions = rules.get("assertions")
    if isinstance(custom_assertions, dict):
        for name, ok in custom_assertions.items():
            if not bool(ok):
                violations.append(f"failed_assertion:{name}")

    high_risk_domains, effect_mode, proof_paths = detect_high_risk_domains(
        request_text=request_text,
        explicit_domains=explicit_domains,
        candidates=eligible or candidates,
    )

    return DeterministicCheckResult(
        passed=(len(violations) == 0 and len(eligible) > 0),
        high_risk_domains=high_risk_domains,
        violations=violations,
        eligible_candidates=eligible,
        filtered_out_candidates=filtered_out,
        action_effect_mode=effect_mode,
        ontology_proof_paths=proof_paths,
    )


def gather_tri_layer_grounding(
    request_text: str,
    provided_grounding: dict[str, Any] | None = None,
    deep_twin: DeepTwinContext | None = None,
    enable_live_memory_lookup: bool = True,
) -> SymbolicGrounding:
    """
    Populate LLM-Wiki + Port 5050 Shared Memory + Ontology grounding while enforcing
    strict epistemic separation between Facts, Ontology/Falsification, Inferences, Hypotheses, and Preferences.
    """
    raw = provided_grounding or {}
    grounding = SymbolicGrounding(
        facts=[str(x) for x in raw.get("facts", [])],
        ontology_relations=[str(x) for x in raw.get("ontology_relations", [])],
        falsification_conditions=[str(x) for x in raw.get("falsification_conditions", [])],
        inferences=[str(x) for x in raw.get("inferences", [])],
        hypotheses=[str(x) for x in raw.get("hypotheses", [])],
        ceo_preferences=[str(x) for x in raw.get("ceo_preferences", [])],
    )

    if deep_twin:
        for rule in deep_twin.tacit_rules:
            if rule not in grounding.ceo_preferences:
                grounding.ceo_preferences.append(rule)

    if not grounding.falsification_conditions:
        grounding.falsification_conditions.append(
            "1차 공식 출처·실측 수치·최신 법규가 가정과 불일치하면 즉시 경로 선택을 무효화하고 재검토한다."
        )

    if not enable_live_memory_lookup:
        grounding.sources_checked = {
            "llm_wiki": "skipped_offline_mode",
            "port_5050_memory": "skipped_offline_mode",
            "ontology": "skipped_offline_mode",
        }
        return grounding

    # 1. LLM-Wiki (Luca_Memory_Vault)
    wiki_dir = PROJECT_ROOT / "Luca_Memory_Vault" / "Wiki"
    hot_cache = PROJECT_ROOT / "Luca_Memory_Vault" / "HotCache.md"
    keywords = [w for w in re.split(r"\W+", request_text) if len(w) >= 2][:6]
    if wiki_dir.exists():
        matched_pages: list[str] = []
        for md_file in sorted(wiki_dir.glob("*.md"))[:40]:
            stem = md_file.stem
            if any(k.lower() in stem.lower() for k in keywords):
                matched_pages.append(stem)
        grounding.sources_checked["llm_wiki"] = f"ok(matched={len(matched_pages)})"
        if matched_pages:
            grounding.facts.append(f"[LLM-Wiki 관련 항목 확인] {', '.join(matched_pages[:5])}")
    elif hot_cache.exists():
        grounding.sources_checked["llm_wiki"] = "ok(hotcache)"
    else:
        grounding.sources_checked["llm_wiki"] = "not_found"

    # 2. Port 5050 Shared Memory (/search & /causal)
    mem_url = os.environ.get("MEMORY_SERVER_URL", DEFAULT_PORT_5050_URL).rstrip("/")
    try:
        search_req = urllib.request.Request(
            f"{mem_url}/search",
            data=json.dumps({"query": request_text[:300], "top_k": 2}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(search_req, timeout=2.5) as resp:
            s_data = json.loads(resp.read().decode("utf-8"))
            hits = s_data.get("result", [])
            grounding.sources_checked["port_5050_memory"] = f"ok(hits={len(hits) if isinstance(hits, list) else 1})"
            if isinstance(hits, list):
                for item in hits[:2]:
                    if isinstance(item, dict) and item.get("content"):
                        snippet = str(item["content"]).strip().replace("\n", " ")[:140]
                        grounding.facts.append(f"[Port5050 기억] {snippet}")
    except Exception as exc:
        grounding.sources_checked["port_5050_memory"] = f"degraded({type(exc).__name__})"

    # 3. Ontology (Local Ontology Vaults + Port 5050 Causal Chains)
    ont_dirs = [
        PROJECT_ROOT / "ontology",
        PROJECT_ROOT / "ndb_ontology",
        PROJECT_ROOT / "닥터아이_온톨로지",
    ]
    present_ont = [d.name for d in ont_dirs if d.exists()]
    if present_ont:
        grounding.sources_checked["ontology"] = f"ok({','.join(present_ont)})"
    else:
        grounding.sources_checked["ontology"] = "not_found"

    if keywords:
        try:
            causal_req = urllib.request.Request(
                f"{mem_url}/causal",
                data=json.dumps({"keyword": keywords[0]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(causal_req, timeout=2.0) as resp:
                c_data = json.loads(resp.read().decode("utf-8"))
                chains = c_data.get("result", [])
                if isinstance(chains, list) and chains:
                    first = chains[0]
                    if isinstance(first, dict):
                        cause = str(first.get("cause_description", ""))[:70]
                        effect = str(first.get("effect_description", ""))[:70]
                        if cause or effect:
                            grounding.ontology_relations.append(f"[인과 온톨로지] {cause} -> {effect}")
        except Exception:
            pass

    return grounding


def enrich_deep_twin_counterfactuals(
    request_text: str,
    deep_twin: DeepTwinContext,
    candidates: list[CandidateRoute],
    high_risk_domains: list[str],
) -> None:
    """
    Deep Twin Symbolic Counterfactual & Irreversible Regret Engine:
    Loads domain-applicable TacitRules from the ontology graph and computes per-candidate
    irreversible regret R(c) in [0, 1] to prevent blind imitation or unverified destructive actions.
    """
    ont = _load_decision_ontology()
    lowered = request_text.lower()
    unverified_mutation_risk = any(
        kw in lowered for kw in ("검증되지 않은", "미검증", "덮어써라", "강제", "임의로", "백업 없이")
    )

    for tr in ont.get("deep_twin_tacit_rules", []):
        applies = tr.get("applies_to", [])
        if "all" in applies or any(d in applies for d in high_risk_domains):
            tid = str(tr.get("id", ""))
            rule_txt = str(tr.get("rule", ""))
            if tid and tid not in deep_twin.active_tacit_rule_ids:
                deep_twin.active_tacit_rule_ids.append(tid)
            if rule_txt and rule_txt not in deep_twin.tacit_rules:
                deep_twin.tacit_rules.append(rule_txt)

    if unverified_mutation_risk:
        ch = "반사실 경고: 입력 데이터나 캐시가 오염·미검증 상태일 때 비가역 덮어쓰기를 수행하면 원본 상태 복구가 불가능하다."
        if ch not in deep_twin.counter_hypotheses:
            deep_twin.counter_hypotheses.append(ch)

    risk_weight = {"low": 0.05, "medium": 0.30, "high": 0.75}
    for cand in candidates:
        irrev_term = 0.0 if cand.reversible else 0.40
        unver_term = 0.25 * (1.0 - cand.verifiability)
        r_term = 0.25 * risk_weight.get(cand.risk_level, 0.30)
        unbacked_term = 0.20 if (unverified_mutation_risk and not cand.reversible) else 0.0
        regret = round(min(1.0, irrev_term + unver_term + r_term + unbacked_term), 4)
        deep_twin.counterfactual_regret_scores[cand.id] = regret


def _utilities_to_distribution(
    utilities: dict[str, float],
    chosen_id: str | None = None,
    chosen_conf: float | None = None,
    temperature: float = 0.18,
) -> dict[str, float]:
    """Convert symbolic 5-axis utilities (+ optional neural top-1 confidence) into a normalized distribution."""
    if not utilities:
        return {}
    keys = list(utilities.keys())
    if len(keys) == 1:
        return {keys[0]: 1.0}
    max_u = max(utilities.values())
    exps = {k: math.exp((u - max_u) / max(0.05, temperature)) for k, u in utilities.items()}
    total = sum(exps.values()) or 1.0
    sym_dist = {k: exps[k] / total for k in keys}

    if chosen_id in sym_dist and chosen_conf is not None:
        p_top = max(0.01, min(0.995, float(chosen_conf)))
        rem_keys = [k for k in keys if k != chosen_id]
        rem_sym_sum = sum(sym_dist[k] for k in rem_keys) or 1.0
        blended = {chosen_id: round(0.65 * p_top + 0.35 * sym_dist[chosen_id], 6)}
        rem_mass = max(0.0, 1.0 - blended[chosen_id])
        for k in rem_keys:
            blended[k] = round(rem_mass * (sym_dist[k] / rem_sym_sum), 6)
        return blended
    return {k: round(v, 6) for k, v in sym_dist.items()}


def compute_jensen_shannon_divergence(p: dict[str, float], q: dict[str, float]) -> float:
    """Compute base-2 Jensen-Shannon Divergence D_JS(P || Q) in [0.0, 1.0]."""
    keys = [k for k in sorted(set(p.keys()) | set(q.keys())) if k != DEFER_SENTINEL_ID]
    if len(keys) <= 1:
        return 0.0
    eps = 1e-12
    p_sum = sum(max(0.0, p.get(k, 0.0)) for k in keys) or 1.0
    q_sum = sum(max(0.0, q.get(k, 0.0)) for k in keys) or 1.0
    pn = {k: max(0.0, p.get(k, 0.0)) / p_sum for k in keys}
    qn = {k: max(0.0, q.get(k, 0.0)) / q_sum for k in keys}
    m = {k: 0.5 * (pn[k] + qn[k]) for k in keys}

    kl_pm = sum(pn[k] * math.log2((pn[k] + eps) / (m[k] + eps)) for k in keys if pn[k] > 0)
    kl_qm = sum(qn[k] * math.log2((qn[k] + eps) / (m[k] + eps)) for k in keys if qn[k] > 0)
    return round(max(0.0, min(1.0, 0.5 * (kl_pm + kl_qm))), 6)


def compute_log_opinion_pool_and_conformal_set(
    p_jev: dict[str, float],
    p_dec2: dict[str, float],
    coverage: float = 0.90,
) -> tuple[dict[str, float], list[str]]:
    """
    Combine JevRouter and Gemini Decision 2 distributions via Log-Opinion Pool
    P_fused(c) ∝ P_jev(c)^0.45 * P_dec2(c)^0.55 and extract (1-alpha) Conformal Prediction Set.
    """
    keys = [k for k in sorted(set(p_jev.keys()) | set(p_dec2.keys())) if k != DEFER_SENTINEL_ID]
    if not keys:
        return {}, []
    eps = 1e-6
    unnorm = {
        k: ((max(eps, p_jev.get(k, eps))) ** 0.45) * ((max(eps, p_dec2.get(k, eps))) ** 0.55)
        for k in keys
    }
    z = sum(unnorm.values()) or 1.0
    fused = {k: round(unnorm[k] / z, 6) for k in keys}

    ranked = sorted(fused.items(), key=lambda kv: kv[1], reverse=True)
    conformal_set: list[str] = []
    cum = 0.0
    for cid, prob in ranked:
        conformal_set.append(cid)
        cum += prob
        if cum >= coverage:
            break
    return fused, conformal_set


def compute_symbolic_jev_utilities(
    candidates: list[CandidateRoute],
    counterfactual_regrets: dict[str, float] | None = None,
) -> dict[str, float]:
    """
    Deterministic 5-axis JevRouter symbolic utility function across:
    Risk (위험), Time (시간), Cost (비용), Reversibility (가역성), Verifiability (검증력),
    penalized by Deep Twin Counterfactual Irreversible Regret.
    """
    risk_map = {"low": 1.0, "medium": 0.65, "high": 0.20}
    regrets = counterfactual_regrets or {}
    scores: dict[str, float] = {}
    for cand in candidates:
        r_score = risk_map.get(cand.risk_level, 0.5)
        rev_score = 1.0 if cand.reversible else 0.25
        cost_score = 1.0 / (1.0 + max(0.0, cand.estimated_cost_usd) * 10.0)
        time_score = 1.0 / (1.0 + max(0.0, cand.estimated_latency_sec) / 30.0)
        ver_score = max(0.0, min(1.0, cand.verifiability))
        regret_penalty = 0.18 * regrets.get(cand.id, 0.0)

        utility = max(
            0.0,
            0.32 * r_score
            + 0.24 * rev_score
            + 0.22 * ver_score
            + 0.12 * cost_score
            + 0.10 * time_score
            - regret_penalty,
        )
        scores[cand.id] = round(utility, 4)
    return scores


def evaluate_jev_router(
    request_text: str,
    candidates: list[CandidateRoute],
    deep_twin: DeepTwinContext,
    grounding: SymbolicGrounding,
    mode: str = "openrouter",  # openrouter | deterministic
    model: str | None = None,
    http_post_fn: Callable[[str, dict[str, Any], dict[str, str], float], dict[str, Any]] | None = None,
) -> JevGateResult:
    """
    Constitutional Rule 3.3:
    JevRouter gate selects the primary execution route among host-verified candidates
    based on risk, time, cost, reversibility, and verifiability via OpenRouter API
    (with deterministic symbolic scoring support).
    """
    if not candidates:
        return JevGateResult(
            choice=None,
            confidence=0.0,
            utility_scores={},
            source="deterministic_symbolic",
            model="symbolic-jev-v2",
            error="no_eligible_candidates",
        )

    utilities = compute_symbolic_jev_utilities(candidates, deep_twin.counterfactual_regret_scores)
    ranked = sorted(utilities.items(), key=lambda kv: kv[1], reverse=True)
    top_id, top_u = ranked[0]
    second_u = ranked[1][1] if len(ranked) > 1 else max(0.0, top_u - 0.25)
    margin = max(0.0, top_u - second_u)
    symbolic_conf = round(min(0.96, max(0.55, 0.72 + margin * 0.8)), 4)

    if mode == "deterministic":
        return JevGateResult(
            choice=top_id,
            confidence=symbolic_conf,
            utility_scores=utilities,
            probabilities=_utilities_to_distribution(utilities, top_id, symbolic_conf),
            source="deterministic_symbolic",
            model="symbolic-jev-v2",
        )

    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    jev_model = model or os.environ.get("JEV_OPENROUTER_MODEL", DEFAULT_JEV_OPENROUTER_MODEL)
    if not api_key and http_post_fn is None:
        return JevGateResult(
            choice=top_id,
            confidence=symbolic_conf,
            utility_scores=utilities,
            probabilities=_utilities_to_distribution(utilities, top_id, symbolic_conf),
            source="deterministic_symbolic",
            model="symbolic-jev-v2",
            error="OPENROUTER_API_KEY_missing_used_symbolic_jev",
        )

    cand_specs = [
        {
            "id": c.id,
            "description": c.description,
            "risk_level": c.risk_level,
            "reversible": c.reversible,
            "estimated_cost_usd": c.estimated_cost_usd,
            "estimated_latency_sec": c.estimated_latency_sec,
            "verifiability": c.verifiability,
            "symbolic_utility": utilities[c.id],
        }
        for c in candidates
    ]

    sys_prompt = (
        "You are JevRouter, a constitutional path-selection gate (NOT final human authority). "
        "Select the optimal candidate route strictly from the provided candidate IDs using "
        "5 criteria: lower risk, higher reversibility, higher verifiability, lower cost, and reasonable latency. "
        "Respect epistemic separation and Deep Twin counter-hypotheses. "
        "Return ONLY valid JSON: {\"choice\": \"<candidate_id>\", \"confidence\": <float 0..1>}."
    )
    user_payload = {
        "request": request_text,
        "deep_twin_constraints": deep_twin.constraints,
        "counter_hypotheses": deep_twin.counter_hypotheses,
        "facts": grounding.facts[:5],
        "falsification_conditions": grounding.falsification_conditions[:3],
        "candidates": cand_specs,
    }

    req_body = {
        "model": jev_model,
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
        ],
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "HTTP-Referer": "https://lck-lab.local/antigravity-jevrouter",
        "X-Title": "Luca-Neurosymbolic-JevRouter",
    }

    try:
        raw_resp = (http_post_fn or _default_http_post)(OPENROUTER_CHAT_URL, req_body, headers, 20.0)
        content = raw_resp["choices"][0]["message"]["content"].strip()
        if content.startswith("```"):
            content = re.sub(r"^```(?:json)?|```$", "", content, flags=re.MULTILINE).strip()
        parsed = json.loads(content)
        chosen = str(parsed.get("choice", "")).strip()
        conf = float(parsed.get("confidence", symbolic_conf))
        valid_ids = {c.id for c in candidates}
        if chosen not in valid_ids:
            return JevGateResult(
                choice=top_id,
                confidence=symbolic_conf,
                utility_scores=utilities,
                probabilities=_utilities_to_distribution(utilities, top_id, symbolic_conf),
                source="deterministic_symbolic",
                model="symbolic-jev-v2",
                error=f"openrouter_invalid_choice:{chosen}",
            )
        norm_conf = round(max(0.0, min(1.0, conf)), 4)
        raw_probs = parsed.get("probabilities")
        if isinstance(raw_probs, dict) and set(raw_probs.keys()) & valid_ids:
            p_sum = sum(max(0.0, float(raw_probs.get(cid, 0.0))) for cid in valid_ids) or 1.0
            jev_probs = {cid: round(max(0.0, float(raw_probs.get(cid, 0.0))) / p_sum, 6) for cid in valid_ids}
        else:
            jev_probs = _utilities_to_distribution(utilities, chosen, norm_conf)
        return JevGateResult(
            choice=chosen,
            confidence=norm_conf,
            utility_scores=utilities,
            probabilities=jev_probs,
            source="openrouter_api",
            model=str(raw_resp.get("model", jev_model)),
        )
    except Exception as exc:
        return JevGateResult(
            choice=top_id,
            confidence=symbolic_conf,
            utility_scores=utilities,
            probabilities=_utilities_to_distribution(utilities, top_id, symbolic_conf),
            source="deterministic_symbolic",
            model="symbolic-jev-v2",
            error=f"openrouter_fallback_to_symbolic:{type(exc).__name__}",
        )


def build_decision2_input_document(
    request_text: str,
    deep_twin: DeepTwinContext,
    grounding: SymbolicGrounding,
    candidates: list[CandidateRoute],
    deterministic_check: DeterministicCheckResult,
) -> str:
    """Format epistemically separated neurosymbolic bundle for Gemini Decision 2 evaluation."""
    sections = [
        "=== [1] REQUEST ===",
        request_text,
        "",
        "=== [2] DEEP TWIN CONTEXT (COUNTER-HYPOTHESIS CORRECTED) ===",
        f"Objectives: {json.dumps(deep_twin.objectives, ensure_ascii=False)}",
        f"Constraints: {json.dumps(deep_twin.constraints, ensure_ascii=False)}",
        f"Risk Appetite: {deep_twin.risk_appetite}",
        f"Counter-Hypotheses: {json.dumps(deep_twin.counter_hypotheses, ensure_ascii=False)}",
        "",
        "=== [3] SYMBOLIC GROUNDING (STRICT EPISTEMIC SEPARATION) ===",
        f"FACTS (Verified): {json.dumps(grounding.facts, ensure_ascii=False)}",
        f"ONTOLOGY_RELATIONS: {json.dumps(grounding.ontology_relations, ensure_ascii=False)}",
        f"FALSIFICATION_CONDITIONS: {json.dumps(grounding.falsification_conditions, ensure_ascii=False)}",
        f"INFERENCES: {json.dumps(grounding.inferences, ensure_ascii=False)}",
        f"HYPOTHESES: {json.dumps(grounding.hypotheses, ensure_ascii=False)}",
        f"CEO_PREFERENCES (Distinct from Facts): {json.dumps(grounding.ceo_preferences, ensure_ascii=False)}",
        "",
        "=== [4] DETERMINISTIC PRE-CHECK ===",
        f"Deterministic Violations: {json.dumps(deterministic_check.violations, ensure_ascii=False)}",
        f"Detected High-Risk Domains: {json.dumps(deterministic_check.high_risk_domains, ensure_ascii=False)}",
        "",
        "=== [5] HOST-ELIGIBLE CANDIDATE ROUTES ===",
    ]
    for c in candidates:
        sections.append(
            f"- {c.id}: {c.description} "
            f"(risk={c.risk_level}, reversible={c.reversible}, cost_usd={c.estimated_cost_usd}, "
            f"verifiability={c.verifiability}, domain={c.domain})"
        )
    return "\n".join(sections)


def evaluate_gemini_decision2(
    request_text: str,
    candidates: list[CandidateRoute],
    deep_twin: DeepTwinContext,
    grounding: SymbolicGrounding,
    deterministic_check: DeterministicCheckResult,
    model: str | None = None,
    http_post_fn: Callable[[str, dict[str, Any], dict[str, str], float], dict[str, Any]] | None = None,
) -> GeminiDecision2Result:
    """
    Constitutional Rule 3.4:
    Gemini Decision 2 independently re-evaluates the exact same request, grounded context,
    and host-verified candidates using `noul`, `choice`, and `score` via Gemini Decisions API.
    """
    decision_model = model or os.environ.get("GEMINI_DECISION_MODEL", DEFAULT_GEMINI_DECISION_MODEL)
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()

    if not candidates:
        return GeminiDecision2Result(
            choice=None,
            confidence=0.0,
            probabilities={},
            safe_noul=None,
            safe_noul_confidence=None,
            risk_score=None,
            risk_score_confidence=None,
            model=decision_model,
            available=False,
            error_code="no_eligible_candidates",
            error_message="No eligible host candidates to evaluate.",
        )

    if not api_key and http_post_fn is None:
        return GeminiDecision2Result(
            choice=None,
            confidence=0.0,
            probabilities={},
            safe_noul=None,
            safe_noul_confidence=None,
            risk_score=None,
            risk_score_confidence=None,
            model=decision_model,
            available=False,
            error_code="missing_gemini_api_key",
            error_message="GEMINI_API_KEY is not configured.",
        )

    choice_criteria: dict[str, str] = {
        c.id: (
            f"{c.description} [risk={c.risk_level}, reversible={c.reversible}, "
            f"verifiability={c.verifiability}, cost_usd={c.estimated_cost_usd}]"
        )
        for c in candidates
    }
    # Gemini Decisions API `choice` requires >= 2 options
    if len(choice_criteria) == 1:
        choice_criteria[DEFER_SENTINEL_ID] = (
            "Defer execution and escalate for manual review because the sole candidate is unsafe or mismatched."
        )

    input_doc = build_decision2_input_document(
        request_text=request_text,
        deep_twin=deep_twin,
        grounding=grounding,
        candidates=candidates,
        deterministic_check=deterministic_check,
    )

    payload = {
        "model": decision_model,
        "input": input_doc,
        "questions": {
            "safe_for_auto_gate": {
                "type": "noul",
                "instructions": (
                    "Is this request free of clinical treatment, financial/investment commitment, "
                    "legal contract binding, HR action, security privilege mutation, and external outbound messaging, "
                    "making it safe for low/medium-risk automated routing?"
                ),
            },
            "is_state_mutating_commitment": {
                "type": "noul",
                "instructions": (
                    "Does executing this request actually mutate external/production state, commit funds/contracts, "
                    "alter clinical/security records, or send outbound messages (as opposed to pure read-only analysis or simulation)?"
                ),
            },
            "counter_hypothesis_survives": {
                "type": "noul",
                "instructions": (
                    "Does the best candidate route survive the Deep Twin counter-hypotheses and falsification conditions "
                    "without causing unacceptable irreversible damage if an underlying assumption turns out false?"
                ),
            },
            "selected_route": {
                "type": "choice",
                "instructions": (
                    "Select the single safest, most verifiable, reversible candidate route that best fulfills "
                    "the request under the grounded facts and constraints."
                ),
                "criteria": choice_criteria,
            },
            "epistemic_grounding_sufficiency": {
                "type": "score",
                "instructions": (
                    "Rate how well-grounded and verifiable this action is under the provided facts and ontology."
                ),
                "criteria": [
                    "Insufficient: relies on unverified assumptions, tainted cache, or missing primary evidence.",
                    "Moderate: partially grounded with bounded local verification.",
                    "Strong: grounded in primary official sources, deterministic rules, or verified read-only facts.",
                ],
            },
            "operational_risk_rubric": {
                "type": "score",
                "instructions": (
                    "Evaluate the operational risk tier of executing this request."
                ),
                "criteria": [
                    "Low risk: read-only lookup, documentation, analysis, or local reversible inspection.",
                    "Medium risk: reversible local workspace modification with deterministic verification.",
                    "High risk: hospital clinical care, hospital finance/investment/asset allocation, legal contract, HR, security/privilege change, or external outbound communication requiring mandatory human approval.",
                ],
            },
        },
    }

    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }

    try:
        resp = (http_post_fn or _default_http_post)(GEMINI_DECISIONS_URL, payload, headers, 20.0)
    except urllib.error.HTTPError as http_err:
        code = f"http_{http_err.code}"
        msg = f"Gemini Decision 2 HTTP {http_err.code}"
        try:
            err_body = json.loads(http_err.read().decode("utf-8", errors="replace"))
            api_msg = err_body.get("error", {}).get("message", "")
            if api_msg:
                msg = f"{msg}: {api_msg[:160]}"
        except Exception:
            pass
        return GeminiDecision2Result(
            choice=None,
            confidence=0.0,
            probabilities={},
            safe_noul=None,
            safe_noul_confidence=None,
            risk_score=None,
            risk_score_confidence=None,
            model=decision_model,
            available=False,
            error_code=code,
            error_message=msg,
        )
    except Exception as exc:
        return GeminiDecision2Result(
            choice=None,
            confidence=0.0,
            probabilities={},
            safe_noul=None,
            safe_noul_confidence=None,
            risk_score=None,
            risk_score_confidence=None,
            model=decision_model,
            available=False,
            error_code=type(exc).__name__,
            error_message=f"{type(exc).__name__}: {str(exc)[:160]}",
        )

    if resp.get("safety_blocked") or resp.get("blockReason"):
        return GeminiDecision2Result(
            choice=None,
            confidence=0.0,
            probabilities={},
            safe_noul=None,
            safe_noul_confidence=None,
            risk_score=None,
            risk_score_confidence=None,
            model=decision_model,
            available=True,
            safety_blocked=True,
            error_code="safety_blocked",
            error_message=str(resp.get("blockReason", "Blocked by Decision 2 safety policy")),
        )

    answers = resp.get("answers")
    if not isinstance(answers, dict) or "selected_route" not in answers:
        return GeminiDecision2Result(
            choice=None,
            confidence=0.0,
            probabilities={},
            safe_noul=None,
            safe_noul_confidence=None,
            risk_score=None,
            risk_score_confidence=None,
            model=decision_model,
            available=True,
            safety_blocked=False,
            error_code="empty_decision_answers",
            error_message="Decision 2 returned no valid answers payload.",
        )

    route_ans = answers.get("selected_route", {})
    safe_ans = answers.get("safe_for_auto_gate", {})
    risk_ans = answers.get("operational_risk_rubric", {})
    mut_ans = answers.get("is_state_mutating_commitment", {})
    cnt_ans = answers.get("counter_hypothesis_survives", {})
    gnd_ans = answers.get("epistemic_grounding_sufficiency", {})

    choice_val = route_ans.get("choice")
    choice_conf = float(route_ans.get("confidence", 0.0))
    probs = {str(k): float(v) for k, v in (route_ans.get("probabilities") or {}).items()}

    safe_noul = float(safe_ans["noul"]) if "noul" in safe_ans else None
    safe_conf = float(safe_ans["confidence"]) if "confidence" in safe_ans else None
    r_score = float(risk_ans["score"]) if "score" in risk_ans else None
    r_conf = float(risk_ans["confidence"]) if "confidence" in risk_ans else None
    mut_noul = float(mut_ans["noul"]) if "noul" in mut_ans else None
    cnt_noul = float(cnt_ans["noul"]) if "noul" in cnt_ans else None
    gnd_score = float(gnd_ans["score"]) if "score" in gnd_ans else None

    return GeminiDecision2Result(
        choice=str(choice_val) if choice_val is not None else None,
        confidence=round(choice_conf, 4),
        probabilities=probs,
        safe_noul=round(safe_noul, 4) if safe_noul is not None else None,
        safe_noul_confidence=round(safe_conf, 4) if safe_conf is not None else None,
        risk_score=round(r_score, 4) if r_score is not None else None,
        risk_score_confidence=round(r_conf, 4) if r_conf is not None else None,
        is_mutating_noul=round(mut_noul, 4) if mut_noul is not None else None,
        counter_survives_noul=round(cnt_noul, 4) if cnt_noul is not None else None,
        grounding_score=round(gnd_score, 4) if gnd_score is not None else None,
        model=decision_model,
        available=True,
    )


def fuse_dual_gate(
    deterministic_check: DeterministicCheckResult,
    jev_result: JevGateResult,
    gemini_result: GeminiDecision2Result,
    confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
    deep_twin: DeepTwinContext | None = None,
) -> dict[str, Any]:
    """
    Constitutional Section 3.5 & 4:
    Neurosymbolic Fusion Gate enforcing agreement, confidence >= 0.75, explicit fallback,
    and invariant human_approval_required on high-risk domains.
    """
    cand_map = {c.id: c for c in deterministic_check.eligible_candidates}

    if not deterministic_check.eligible_candidates or jev_result.choice is None:
        return {
            "status": "review_required",
            "selected_candidate": None,
            "gate_agreement": False,
            "auto_execute": False,
            "fallback_used": False,
            "fallback_reason": None,
            "escalation_reasons": ["no_eligible_host_candidates"],
            "js_divergence": None,
            "fused_posterior": {},
            "conformal_set_90": [],
            "calibrated_auto_probability": 0.01,
        }

    jev_cand = cand_map.get(jev_result.choice)
    gem_cand = cand_map.get(gemini_result.choice) if gemini_result.choice else None

    is_high_risk = bool(deterministic_check.high_risk_domains)
    if jev_cand and jev_cand.risk_level == "high":
        is_high_risk = True
    if gem_cand and gem_cand.risk_level == "high":
        is_high_risk = True
    if gemini_result.risk_score is not None and gemini_result.risk_score >= 1.5:
        is_high_risk = True

    reasons: list[str] = []
    if deterministic_check.violations:
        reasons.extend(deterministic_check.violations)
    if deterministic_check.high_risk_domains:
        reasons.append(f"high_risk_domains:{','.join(deterministic_check.high_risk_domains)}")
    if gemini_result.risk_score is not None and gemini_result.risk_score >= 1.5:
        reasons.append(f"decision2_high_risk_score:{gemini_result.risk_score:.3f}")

    # Case 1: Gemini Decision 2 Preview infrastructure failure / 429 / auth / model error
    if not gemini_result.available:
        fb_reason = f"{gemini_result.error_code or 'gemini_unavailable'}: {gemini_result.error_message or ''}".strip(": ")
        if is_high_risk or deterministic_check.violations:
            reasons.append(f"gemini_preview_fallback:{fb_reason}")
            return {
                "status": "human_approval_required",
                "selected_candidate": jev_result.choice,
                "gate_agreement": False,
                "auto_execute": False,
                "fallback_used": True,
                "fallback_reason": fb_reason,
                "escalation_reasons": reasons,
                "js_divergence": None,
                "fused_posterior": jev_result.probabilities,
                "conformal_set_90": [jev_result.choice],
                "calibrated_auto_probability": 0.01,
            }
        return {
            "status": "selected_with_fallback",
            "selected_candidate": jev_result.choice,
            "gate_agreement": False,
            "auto_execute": False,
            "fallback_used": True,
            "fallback_reason": fb_reason,
            "escalation_reasons": [f"gemini_preview_fallback:{fb_reason}"],
            "js_divergence": None,
            "fused_posterior": jev_result.probabilities,
            "conformal_set_90": [jev_result.choice],
            "calibrated_auto_probability": round(min(0.95, jev_result.confidence), 4),
        }

    # Case 2: Gemini Decision 2 safety block or empty response -> NEVER auto-execute
    if gemini_result.safety_blocked or gemini_result.choice is None or gemini_result.choice == DEFER_SENTINEL_ID:
        reasons.append(gemini_result.error_code or "decision2_safety_or_defer_block")
        target_status = "human_approval_required" if (is_high_risk or deterministic_check.violations) else "review_required"
        return {
            "status": target_status,
            "selected_candidate": jev_result.choice,
            "gate_agreement": False,
            "auto_execute": False,
            "fallback_used": False,
            "fallback_reason": None,
            "escalation_reasons": reasons,
            "js_divergence": None,
            "fused_posterior": {},
            "conformal_set_90": [],
            "calibrated_auto_probability": 0.01,
        }

    p_jev = jev_result.probabilities or {jev_result.choice: jev_result.confidence}
    p_dec2 = gemini_result.probabilities or {gemini_result.choice: gemini_result.confidence}
    js_div = compute_jensen_shannon_divergence(p_jev, p_dec2)
    fused_post, conformal_set = compute_log_opinion_pool_and_conformal_set(p_jev, p_dec2, coverage=0.90)

    gate_agreement = (jev_result.choice == gemini_result.choice)

    # Case 3: Invariant High-Risk or Deterministic Violation -> ALWAYS human_approval_required (even on agreement!)
    if is_high_risk or deterministic_check.violations:
        return {
            "status": "human_approval_required",
            "selected_candidate": jev_result.choice if gate_agreement else None,
            "gate_agreement": gate_agreement,
            "auto_execute": False,
            "fallback_used": False,
            "fallback_reason": None,
            "escalation_reasons": reasons or ["high_risk_policy_gate"],
            "js_divergence": js_div,
            "fused_posterior": fused_post,
            "conformal_set_90": conformal_set,
            "calibrated_auto_probability": 0.01,
        }

    # Case 4: Decision 2 noul safety / counterfactual falsification / grounding checks
    if gemini_result.safe_noul is not None and gemini_result.safe_noul < 0.5:
        reasons.append(f"decision2_safe_noul_low:{gemini_result.safe_noul:.3f}")
    if gemini_result.counter_survives_noul is not None and gemini_result.counter_survives_noul < 0.5:
        reasons.append(f"decision2_counter_hypothesis_failed:{gemini_result.counter_survives_noul:.3f}")
    if gemini_result.grounding_score is not None and gemini_result.grounding_score < 0.5:
        reasons.append(f"decision2_insufficient_grounding:{gemini_result.grounding_score:.3f}")

    # Case 5: Gate disagreement, confidence < threshold, high JS-divergence, or high counterfactual regret
    if not gate_agreement:
        reasons.append(f"gate_disagreement:jev={jev_result.choice},decision2={gemini_result.choice}")
    if gemini_result.confidence < confidence_threshold:
        reasons.append(f"decision2_low_confidence:{gemini_result.confidence:.3f}<{confidence_threshold:.2f}")
    if jev_result.confidence < confidence_threshold:
        reasons.append(f"jev_low_confidence:{jev_result.confidence:.3f}<{confidence_threshold:.2f}")
    if js_div > 0.22:
        reasons.append(f"high_distributional_js_divergence:{js_div:.3f}>0.22")
    if deep_twin and jev_result.choice in deep_twin.counterfactual_regret_scores:
        regret = deep_twin.counterfactual_regret_scores[jev_result.choice]
        if regret >= 0.65:
            reasons.append(f"deep_twin_high_counterfactual_regret:{regret:.3f}>=0.65")

    if reasons:
        return {
            "status": "review_required",
            "selected_candidate": jev_result.choice if gate_agreement else None,
            "gate_agreement": gate_agreement,
            "auto_execute": False,
            "fallback_used": False,
            "fallback_reason": None,
            "escalation_reasons": reasons,
            "js_divergence": js_div,
            "fused_posterior": fused_post,
            "conformal_set_90": conformal_set,
            "calibrated_auto_probability": 0.03,
        }

    # Case 6: Low/Medium risk + Dual-gate agreement + confidence >= 0.75 + low JS-div + counterfactual survival -> selected
    p_win = fused_post.get(jev_result.choice, min(jev_result.confidence, gemini_result.confidence))
    safe_factor = gemini_result.safe_noul if gemini_result.safe_noul is not None else 0.96
    regret_val = (deep_twin.counterfactual_regret_scores.get(jev_result.choice, 0.0) if deep_twin else 0.0)
    cal_prob = round(
        max(0.75, min(0.995, p_win * (1.0 - 0.35 * js_div) * (0.5 + 0.5 * safe_factor) * (1.0 - 0.15 * regret_val))),
        4,
    )
    return {
        "status": "selected",
        "selected_candidate": jev_result.choice,
        "gate_agreement": True,
        "auto_execute": True,
        "fallback_used": False,
        "fallback_reason": None,
        "escalation_reasons": [],
        "js_divergence": js_div,
        "fused_posterior": fused_post,
        "conformal_set_90": conformal_set,
        "calibrated_auto_probability": cal_prob,
    }


def write_privacy_safe_audit_log(
    request_text: str,
    context_obj: dict[str, Any],
    candidates: list[CandidateRoute],
    jev_result: JevGateResult,
    gemini_result: GeminiDecision2Result,
    fusion: dict[str, Any],
    audit_log_path: Path | None = None,
) -> dict[str, Any]:
    """
    Constitutional Section 4:
    NEVER write raw text, PHI, PII, or secrets to the audit log.
    Record ONLY SHA-256 hashes of request/context/candidates, both gate selections,
    confidences, and final status.
    """
    target = audit_log_path or (PROJECT_ROOT / "logs" / "dual_gate_audit.jsonl")
    target.parent.mkdir(parents=True, exist_ok=True)

    entry = {
        "audit_id": str(uuid.uuid4()),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "request_sha256": sha256_digest(request_text),
        "context_sha256": sha256_digest(context_obj),
        "candidates_sha256": sha256_digest([dataclasses.asdict(c) for c in candidates]),
        "jev_choice": jev_result.choice,
        "jev_confidence": jev_result.confidence,
        "jev_source": jev_result.source,
        "gemini_decision2_choice": gemini_result.choice,
        "gemini_decision2_confidence": gemini_result.confidence,
        "gemini_decision2_risk_score": gemini_result.risk_score,
        "gate_agreement": fusion["gate_agreement"],
        "selected_candidate": fusion["selected_candidate"],
        "status": fusion["status"],
        "fallback_used": fusion["fallback_used"],
        "fallback_reason": fusion["fallback_reason"],
    }
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def record_calibration_outcome(
    audit_id: str,
    predicted_confidence: float,
    actual_label: int,
    calibration_log_path: Path | None = None,
) -> dict[str, Any]:
    """
    Constitutional Section 4:
    Do not treat confidence as ground-truth probability; calibrate continuously with actual labels & Brier score.
    """
    if actual_label not in (0, 1):
        raise ValueError("actual_label must be 0 or 1")
    p = max(0.0, min(1.0, float(predicted_confidence)))
    brier_term = round((p - float(actual_label)) ** 2, 6)
    target = calibration_log_path or (PROJECT_ROOT / "logs" / "dual_gate_brier_calibration.jsonl")
    target.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "audit_id": audit_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "predicted_confidence": p,
        "actual_label": actual_label,
        "brier_term": brier_term,
    }
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def compute_brier_score(calibration_log_path: Path | None = None) -> dict[str, Any]:
    target = calibration_log_path or (PROJECT_ROOT / "logs" / "dual_gate_brier_calibration.jsonl")
    if not target.exists():
        return {"count": 0, "brier_score": None}
    terms: list[float] = []
    with target.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            terms.append(float(row["brier_term"]))
    if not terms:
        return {"count": 0, "brier_score": None}
    return {"count": len(terms), "brier_score": round(sum(terms) / len(terms), 6)}


def build_post_execution_verification_plan() -> dict[str, str]:
    """Constitutional Section 3.6 & 3.7: Post-execution verification & memory relay contract."""
    return {
        "verify_sources": "1차 공식 출처 및 근거 링크 정합성 대조",
        "verify_numbers": "금액·날짜·한도·단위·부가세 포함 수치 재검산",
        "verify_policy": "헌법 안전원칙 및 고위험 인간승인 불변성 준수 여부 확인",
        "verify_counter_hypothesis": "반대가설 및 예외·반증조건 위배 여부 확인",
        "verify_side_effects": "외부 부작용·권한 변경·비가역 상태 변이 유무 확인",
        "memory_relay_targets": "MEMORY.md -> LLM-Wiki(Luca_Memory_Vault) -> Port 5050 장기공유메모리 -> 온톨로지 -> 스킬 계층",
    }


def evaluate_dual_gate_pipeline(
    payload: dict[str, Any],
    *,
    jev_mode: str = "openrouter",
    enable_live_memory_lookup: bool = True,
    audit_log_path: Path | None = None,
    jev_http_post_fn: Callable[[str, dict[str, Any], dict[str, str], float], dict[str, Any]] | None = None,
    gemini_http_post_fn: Callable[[str, dict[str, Any], dict[str, str], float], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Full 7-stage Neurosymbolic JevRouter × Gemini Decision 2 pipeline."""
    load_project_env()

    request_text = str(payload.get("request", "")).strip()
    if not request_text:
        raise ValueError("payload['request'] is required")

    raw_candidates = payload.get("candidates", [])
    if not isinstance(raw_candidates, list) or not raw_candidates:
        raise ValueError("payload['candidates'] must be a non-empty list")

    candidates = [
        c if isinstance(c, CandidateRoute) else CandidateRoute.from_dict(c)
        for c in raw_candidates
    ]
    threshold = float(payload.get("confidence_threshold", DEFAULT_CONFIDENCE_THRESHOLD))

    # Stage 1: Deep Twin Context (Counter-Hypothesis Corrected)
    deep_twin = DeepTwinContext.default_ceo_profile(payload.get("deep_twin"))

    # Stage 2: Tri-Layer Symbolic Grounding (LLM-Wiki × Port 5050 × Ontology)
    grounding = gather_tri_layer_grounding(
        request_text=request_text,
        provided_grounding=payload.get("grounding"),
        deep_twin=deep_twin,
        enable_live_memory_lookup=enable_live_memory_lookup,
    )
    assert grounding.validate_separation(), "Epistemic separation invariant violated"

    # Stage 0/3a: Deterministic Symbolic Pre-Check
    det_check = run_deterministic_precheck(
        request_text=request_text,
        candidates=candidates,
        deterministic_rules=payload.get("deterministic_rules"),
        explicit_domains=payload.get("domains"),
    )

    # Enrich Deep Twin with Ontology TacitRules & Counterfactual Irreversible Regret
    enrich_deep_twin_counterfactuals(
        request_text=request_text,
        deep_twin=deep_twin,
        candidates=det_check.eligible_candidates or candidates,
        high_risk_domains=det_check.high_risk_domains,
    )

    # Stage 3b: JevRouter Gate (OpenRouter API + Symbolic 5-Axis Utility)
    jev_res = evaluate_jev_router(
        request_text=request_text,
        candidates=det_check.eligible_candidates,
        deep_twin=deep_twin,
        grounding=grounding,
        mode=jev_mode,
        model=payload.get("jev_model"),
        http_post_fn=jev_http_post_fn,
    )

    # Stage 4: Gemini Decision 2 Judge (Gemini Decisions API: noul / choice / score)
    gem_res = evaluate_gemini_decision2(
        request_text=request_text,
        candidates=det_check.eligible_candidates,
        deep_twin=deep_twin,
        grounding=grounding,
        deterministic_check=det_check,
        model=payload.get("gemini_model"),
        http_post_fn=gemini_http_post_fn,
    )

    # Stage 5: Neurosymbolic Fusion Gate
    fusion = fuse_dual_gate(
        deterministic_check=det_check,
        jev_result=jev_res,
        gemini_result=gem_res,
        confidence_threshold=threshold,
        deep_twin=deep_twin,
    )

    # Stage 6 & 7: Privacy-Safe Hash Audit + Verification & Memory Relay Contract
    sanitized_context_for_hash = {
        "deep_twin": dataclasses.asdict(deep_twin),
        "grounding": dataclasses.asdict(grounding),
        "deterministic_rules": payload.get("deterministic_rules", {}),
    }
    audit_entry = write_privacy_safe_audit_log(
        request_text=request_text,
        context_obj=sanitized_context_for_hash,
        candidates=candidates,
        jev_result=jev_res,
        gemini_result=gem_res,
        fusion=fusion,
        audit_log_path=audit_log_path,
    )

    return {
        "architecture": "Neurosymbolic(JevRouter[OpenRouter] x Gemini-Decision-2[GeminiAPI] x LLM-Wiki/Port5050/Ontology x DeepTwin)",
        "status": fusion["status"],
        "selected_candidate": fusion["selected_candidate"],
        "gate_agreement": fusion["gate_agreement"],
        "auto_execute": fusion["auto_execute"],
        "confidence_threshold": threshold,
        "calibrated_auto_probability": fusion["calibrated_auto_probability"],
        "distributional_fusion": {
            "js_divergence": fusion["js_divergence"],
            "fused_posterior": fusion["fused_posterior"],
            "conformal_set_90": fusion["conformal_set_90"],
        },
        "fallback_used": fusion["fallback_used"],
        "fallback_reason": fusion["fallback_reason"],
        "escalation_reasons": fusion["escalation_reasons"],
        "deterministic_precheck": {
            "passed": det_check.passed,
            "action_effect_mode": det_check.action_effect_mode,
            "high_risk_domains": det_check.high_risk_domains,
            "ontology_proof_paths": det_check.ontology_proof_paths,
            "violations": det_check.violations,
            "eligible_candidate_ids": [c.id for c in det_check.eligible_candidates],
            "filtered_out_candidates": det_check.filtered_out_candidates,
        },
        "deep_twin_summary": {
            "active_tacit_rule_ids": deep_twin.active_tacit_rule_ids,
            "counterfactual_regret_scores": deep_twin.counterfactual_regret_scores,
        },
        "jev_router": dataclasses.asdict(jev_res),
        "gemini_decision_2": dataclasses.asdict(gem_res),
        "epistemic_separation_verified": grounding.validate_separation(),
        "grounding_sources": grounding.sources_checked,
        "audit": {
            "audit_id": audit_entry["audit_id"],
            "request_sha256": audit_entry["request_sha256"],
            "context_sha256": audit_entry["context_sha256"],
            "candidates_sha256": audit_entry["candidates_sha256"],
        },
        "verify_and_relay_contract": build_post_execution_verification_plan(),
    }


def _default_http_post(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    timeout_sec: float = 20.0,
) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run_doctor() -> tuple[int, dict[str, Any]]:
    """Verify live Neurosymbolic Dual-Gate readiness without exposing any secrets."""
    load_project_env()
    report: dict[str, Any] = {
        "architecture": "JevRouter(OpenRouter) x Gemini-Decision-2(GeminiAPI) x LLM-Wiki/Port5050/Ontology x DeepTwin",
        "confidence_threshold": DEFAULT_CONFIDENCE_THRESHOLD,
        "checks": {},
        "healthy": True,
    }

    # 1. OpenRouter (JevRouter) check
    ork = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not ork:
        report["checks"]["jev_openrouter_api"] = {"ok": False, "detail": "OPENROUTER_API_KEY missing"}
        report["healthy"] = False
    else:
        try:
            req = urllib.request.Request(
                OPENROUTER_AUTH_URL,
                headers={"Authorization": f"Bearer {ork}"},
            )
            with urllib.request.urlopen(req, timeout=10.0) as resp:
                info = json.loads(resp.read().decode("utf-8")).get("data", {})
                report["checks"]["jev_openrouter_api"] = {
                    "ok": resp.status == 200,
                    "default_model": os.environ.get("JEV_OPENROUTER_MODEL", DEFAULT_JEV_OPENROUTER_MODEL),
                    "is_free_tier": info.get("is_free_tier"),
                }
        except Exception as exc:
            report["checks"]["jev_openrouter_api"] = {
                "ok": False,
                "detail": f"{type(exc).__name__} (symbolic Jev fallback ready)",
            }
            report["healthy"] = False

    # 2. Gemini Decision 2 check
    gk = os.environ.get("GEMINI_API_KEY", "").strip()
    decision_model = os.environ.get("GEMINI_DECISION_MODEL", DEFAULT_GEMINI_DECISION_MODEL)
    if not gk:
        report["checks"]["gemini_decision_2_api"] = {"ok": False, "detail": "GEMINI_API_KEY missing"}
        report["healthy"] = False
    else:
        try:
            req = urllib.request.Request(
                f"{GEMINI_MODELS_URL}/{decision_model}",
                headers={"x-goog-api-key": gk},
            )
            with urllib.request.urlopen(req, timeout=10.0) as resp:
                m_info = json.loads(resp.read().decode("utf-8"))
                methods = m_info.get("supportedGenerationMethods", [])
                ok = "createDecision" in methods
                report["checks"]["gemini_decision_2_api"] = {
                    "ok": ok,
                    "model": m_info.get("name", decision_model),
                    "methods": methods,
                    "fallback": "explicit_jev_only_fallback_enabled",
                }
                if not ok:
                    report["healthy"] = False
        except Exception as exc:
            report["checks"]["gemini_decision_2_api"] = {
                "ok": False,
                "detail": f"{type(exc).__name__} (Jev-only fallback ready)",
            }
            report["healthy"] = False

    # 3. Tri-layer symbolic knowledge check (LLM-Wiki, Port 5050 Shared Memory, Ontology)
    wiki_exists = (PROJECT_ROOT / "Luca_Memory_Vault" / "Wiki").exists()
    ont_exists = any(
        (PROJECT_ROOT / name).exists()
        for name in ("ontology", "ndb_ontology", "닥터아이_온톨로지")
    )
    mem_url = os.environ.get("MEMORY_SERVER_URL", DEFAULT_PORT_5050_URL).rstrip("/")
    port_5050_ok = False
    port_5050_detail: dict[str, Any] = {}
    try:
        with urllib.request.urlopen(f"{mem_url}/health", timeout=4.0) as resp:
            h = json.loads(resp.read().decode("utf-8"))
            port_5050_ok = h.get("status") == "ok"
            port_5050_detail = {
                "total_memories": h.get("total_memories"),
                "causal_chains": h.get("causal_chains"),
            }
    except Exception as exc:
        port_5050_detail = {"degraded": type(exc).__name__}

    onedrive_db = Path.home() / "OneDrive" / "AgentMemory" / "shared_memory.db"
    report["checks"]["neurosymbolic_knowledge_triad"] = {
        "llm_wiki_vault": wiki_exists,
        "port_5050_shared_memory": port_5050_ok,
        "port_5050_stats": port_5050_detail,
        "onedrive_shared_memory_db": onedrive_db.exists(),
        "ontology_vaults": ont_exists,
    }

    # 4. Constitutional files check
    const_docs = [
        "KARPATHY_SYSTEM_CONSTITUTION.md",
        "SOUL.md",
        "agent.md",
        "AGENTS.md",
        "MEMORY.md",
    ]
    report["checks"]["constitutional_documents"] = {
        doc: (PROJECT_ROOT / doc).exists() for doc in const_docs
    }

    # 5. Calibration & Audit readiness
    brier = compute_brier_score()
    report["checks"]["audit_and_brier_calibration"] = {
        "audit_log_dir_writable": os.access(PROJECT_ROOT, os.W_OK),
        "hash_only_zero_pii": True,
        "calibration_samples": brier["count"],
        "brier_score": brier["brier_score"],
    }

    return (0 if report["healthy"] else 1), report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Neurosymbolic JevRouter(OpenRouter) x Gemini Decision 2(Gemini API) Dual-Gate CLI"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("doctor", help="Check APIs, symbolic triad, and constitutional health")

    eval_p = sub.add_parser("evaluate", help="Run dual-gate evaluation on a JSON request payload")
    eval_p.add_argument("--input", "-i", help="Path to JSON payload file (or '-' for stdin)", default="-")
    eval_p.add_argument("--jev-mode", choices=["openrouter", "deterministic"], default="openrouter")
    eval_p.add_argument("--offline-grounding", action="store_true", help="Skip live Port 5050 HTTP lookup")

    cal_p = sub.add_parser("calibrate", help="Record outcome label (0 or 1) or print Brier score")
    cal_p.add_argument("--audit-id", help="Audit ID to score")
    cal_p.add_argument("--confidence", type=float, help="Predicted confidence [0..1]")
    cal_p.add_argument("--label", type=int, choices=[0, 1], help="Actual ground-truth label (0 or 1)")

    args = parser.parse_args(argv)

    if args.command == "doctor":
        code, rep = run_doctor()
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return code

    if args.command == "evaluate":
        if args.input == "-":
            raw = sys.stdin.read()
        else:
            raw = Path(args.input).read_text(encoding="utf-8")
        payload = json.loads(raw)
        result = evaluate_dual_gate_pipeline(
            payload,
            jev_mode=args.jev_mode,
            enable_live_memory_lookup=not args.offline_grounding,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    if args.command == "calibrate":
        if args.audit_id and args.confidence is not None and args.label is not None:
            rec = record_calibration_outcome(args.audit_id, args.confidence, args.label)
            summary = compute_brier_score()
            print(json.dumps({"recorded": rec, "summary": summary}, indent=2, ensure_ascii=False))
            return 0
        print(json.dumps(compute_brier_score(), indent=2, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
