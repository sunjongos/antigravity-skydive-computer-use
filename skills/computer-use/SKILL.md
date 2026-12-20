---
name: computer-use
description: >-
  ChatGPT Skydive(10배속 실시간 접근성 트리 + Set-of-Mark 델타 비전 + 화면 HUD 오버레이 + 마우스 개입/ESC 즉시 제어권 반환)와
  Google Mac용 Gemini @Computer Use(커서 비점유 백그라운드 제어 + 앱 허용/차단 목록 + 24시간 파일 자동 백업 + Mac/Windows 생산성 앱 브릿지)를
  통합한 하이브리드 컴퓨터 제어 스킬입니다. `/computer-use`, `@computer-use`, '컴퓨터 유즈', '화면 직접 조작', 'skydive 모드' 요청 시 즉시 활성화합니다.
---

# ⚡ `/computer-use` — Skydive × Gemini Computer-Use Hybrid Skill (v4.0)

미국·영어·Mac 전용 제약을 완전히 제거하고 **한국어+영어 / Windows 11(4K 듀얼모니터 Per-Monitor-DPI-V2) + macOS Sequoia 15+(Apple Silicon)** 양쪽에서 **ChatGPT Skydive 수준(기존 스크린샷 폴링 대비 10배속)** 으로 작동하는 Antigravity 컴퓨터 제어 스킬입니다.

---

## 1. 두 가지 실행 모드 (상황별 자동 선택)

| 모드 | 플래그 | 특징 (ChatGPT Skydive vs Mac Gemini 장점 결합) | 권장 작업 |
| :--- | :--- | :--- | :--- |
| **🟢 Skydive Direct 모드** *(기본)* | `--mode skydive` | **10배속 UIA 접근성 트리(`~30ms`) + SoM 번호 배지(`#1`, `#2`) + 다단계 배치 매크로**. 화면 우측 상단 비차단(Click-Through) **실시간 HUD & 타겟 링 오버레이** 표시. 사용자가 **물리 마우스를 움직이거나(`>48px`) `ESC`를 누르면 즉시 제어권 양보(`yielded_to_user`)**. | 네이티브 데스크톱 앱 연속 조작, 양식 일괄 입력, 이미지/문서 편집기 제어 |
| **🔵 Gemini Background 모드** *(커서 비점유)* | `--mode background` | **대표님의 물리 마우스 커서와 포커스를 전혀 건드리지 않고** 백그라운드에서 UIAutomation `InvokePattern`/`ValuePattern` 및 격리된 Headless Playwright 세션으로 병렬 작업 수행. | 대표님이 다른 작업/통화 중일 때 PDF 추출→견적서 작성, 백그라운드 앱 버튼 클릭, 다운로드 영수증→경비표 작성 |

---

## 2. 표준 실행 워크플로우 (10배속 3-Step Loop)

기존 레거시 방식(`스크린샷 1장 → 클릭 1번 → 스크린샷 1장`) 대신 반드시 아래 **Skydive 3단계 배치 루프**로 실행하십시오.

### Step 1: 초고속 지각 (`perceive` — `<150ms` 내 UI 트리 + SoM 이미지 동시 획득)
```bash
python "$HOME/.gemini/config/skills/computer-use/scripts/skydive_engine.py" perceive
# 특정 창 타겟팅 시:
python "$HOME/.gemini/config/skills/computer-use/scripts/skydive_engine.py" perceive --window "메모장"
```
- 반환된 JSON의 `elements` 배열에서 각 버튼·입력창의 **`badge` 번호(`#1`, `#2`, ...)** 와 물리 좌표 `(x, y)`를 확인합니다.
- 시각 레이아웃 확인이 필요할 때만 `read_file`로 `logs/computer_use_skydive/latest_som_annotated.png`(1600px 경량화 Set-of-Mark 이미지)를 읽습니다.

### Step 2: 파일 수정 전 24시간 스냅샷 자동 백업 (`backup` — 파일 변경 작업 시 필수)
```bash
python "$HOME/.gemini/config/skills/computer-use/scripts/skydive_engine.py" backup --path "대상파일경로"
```

### Step 3: 다단계 원자적 배치 실행 (`batch` — 한글 유니코드 완벽 지원)
한 턴에 여러 동작(`클릭 → 한글/영문 입력 → 탭 이동 → 엔터`)을 JSON 배열로 묶어 **단 한 번에 초고속 실행**합니다:
```bash
python "$HOME/.gemini/config/skills/computer-use/scripts/skydive_engine.py" batch --mode skydive --steps-json "[{\"op\":\"click_badge\",\"badge\":3},{\"op\":\"type_text\",\"text\":\"남양주백병원 Skydive 컴퓨터 유즈 테스트\"},{\"op\":\"press_key\",\"key\":\"enter\"}]"
```
- **커서 비점유 백그라운드 조작 시 (`--mode background`)**:
```bash
python "$HOME/.gemini/config/skills/computer-use/scripts/skydive_engine.py" batch --mode background --steps-json "[{\"op\":\"background_invoke\",\"window\":\"계산기\",\"control\":\"7\",\"action\":\"invoke\"}]"
```

---

## 3. 헌법 안전장치 (Neurosymbolic Safety & App Policy)

1. **앱 허용 / 차단 목록 (`policy.json`) & 2FA/OTP 자동 마스킹**:
   - `1Password`, `Bitwarden`, `Authenticator`, 인터넷뱅킹 등 민감 앱은 기본 차단(`blocked_by_app_policy`)되며, 화면 내 비밀번호 필드 및 2단계 인증번호(OTP) 텍스트는 `[REDACTED_2FA_OTP_CODE]`로 자동 마스킹됩니다.
   - 차단/허용 앱 관리: `python "$HOME/.gemini/config/skills/computer-use/scripts/skydive_engine.py" policy --block-app "앱이름"`
2. **고위험 행위 사전 인간승인 불변 (`KARPATHY_SYSTEM_CONSTITUTION.md` 연동)**:
   - `보내기/전송/발송(Send)`, `결제/송금/구매(Pay)`, `영구 삭제(Delete)`, `제출(Submit)`, `처방/판독 서명 확정` 버튼을 클릭하는 단계는 자동 차단되어 **`status: "human_approval_required"`** 를 반환합니다.
   - 반드시 대표님께 실행 직전 요약을 보고하고 명시적 승인을 받은 뒤에만 `--human-approved` 플래그를 붙여 최종 클릭을 수행하십시오.
3. **생산성 앱 브릿지 (`Windows gws` + `macOS Apple Mail/Notes/Reminders`)**:
   - Windows에서는 `gws` CLI(Gmail, Calendar, Drive, Docs)와 즉시 결합하며, macOS에서는 [macos_native_bridge.py](./scripts/macos_native_bridge.py)로 미국 전용 제한 없이 Apple Mail·Notes·Reminders를 직접 연동합니다.

---

## 4. Antigravity 고급 음성 모드 (`voice-skydive`) 연동

Antigravity의 **Voice Mode(양방향 실시간 음성 대화 + 실시간 끼어들기)** 와 결합하면 ChatGPT Skydive처럼 말로 PC를 직접 조작할 수 있습니다 (`skills/voice-skydive/SKILL.md` 동시 설치):
- **호출 방법**: Antigravity App에서 **Start Voice Mode** 클릭 또는 CLI에서 `/voice live` (`F6`) 실행 후 자연어 음성으로 지시 (예: *"크롬 창 열어 봐"*, *"네이버로 이동해"*, *"마우스 건드리지 말고 백그라운드로 계산기 눌러줘"*).
- **초저지연 MCP 우선 실행**: `luca_computer` MCP 서버(`skydive_perceive_ui`, `skydive_batch_execute`, `skydive_background_invoke`, `skydive_backup_file`)가 등록되어 있으면 네이티브 툴로 즉시 실행하고, 미등록 시 글로벌 CLI로 자동 폴백합니다.
- **음성 전용 UX & 안전 게이트**: 1~2문장 구어체 요약 + 화면 HUD 동시 표시, 물리 마우스 이동(`>48px`)/`ESC`/음성 끼어들기 즉시 중단, 전송·결제·삭제 클릭 시 음성 재확인 후 진행.
