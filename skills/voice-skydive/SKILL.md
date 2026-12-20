---
name: voice-skydive
description: >-
  Antigravity 고급 음성 모드(Voice Mode / Gemini Live)와 /computer-use(Skydive v4.6 Turbo)를 결합하여
  ChatGPT Skydive처럼 말로 화면을 보고 데스크톱 앱을 실시간 제어하는 핸즈프리 음성 컴퓨터 제어 스킬입니다.
  사용자가 음성으로 '화면 봐줘', '컴퓨터 조작해줘', '메모장/엑셀/크롬 열어서 ~해줘', '이거 눌러줘',
  '마우스 건드리지 말고 백그라운드로 ~해줘', '스카이다이브 음성 모드' 등을 요청할 때 자동 활성화합니다.
---

# 🎙️ Voice-Skydive — Antigravity 고급 음성 × `/computer-use` 핸즈프리 제어 프로토콜

Antigravity의 **Voice Mode(양방향 실시간 음성 대화 + 실시간 끼어들기)** 와 **Skydive v4.6 Turbo (`luca_computer` MCP / `skydive_engine.py`)** 를 결합하여, 키보드·마우스 없이 말로 PC를 직접 조작하는 스킬입니다.

---

## 1. 음성 대화 응답 규율 (Voice-First UX)

음성 모드에서는 응답이 소리 내어 읽히므로 반드시 아래 규칙을 지킵니다:
1. **초간결 구어체 브리핑**: 작업 전 1문장 안내 → 즉시 실행 → 완료 후 1문장 결과 보고.
   - 좋은 예: *"메모장을 찾아서 오늘 회의 내용을 적어둘게요."* → (배치 실행) → *"입력을 마쳤습니다. 다음은 뭘 할까요?"*
   - 금지: JSON 원문, 긴 파일 경로, 마크다운 표, 코드 블록을 길게 낭독하지 않습니다.
2. **실시간 HUD 동시 표시**: 화면 조작 시 `show_hud=True`(기본값)를 유지하여 사용자가 시각적으로도 어디를 클릭하는지 즉시 볼 수 있게 합니다.
3. **실시간 끼어들기(Live Steering) 즉시 반영**:
   - 사용자가 작업 도중 *"잠깐"*, *"멈춰"*, *"취소"*, *"그거 말고 다른 거"* 라고 말하거나 물리 마우스를 움직이거나(`>48px`) `ESC`를 누르면 즉시 중단하고 현재 상태만 짧게 보고합니다.
4. **오디오 우선 판독**: 음성 전사 텍스트가 문맥상 어색하거나 잘렸을 때(예: `"그럼 창"` vs `"크롬 창"`) 첨부된 원본 오디오를 기준으로 정확한 앱·명령을 복원해 실행합니다.

---

## 2. 초저지연 실행 라우팅 (MCP 우선, CLI 자동 폴백)

### 우선순위 1: `luca_computer` MCP 네이티브 툴 (최저 지연)
1. **지각**: `skydive_perceive_ui(window_query="창이름")` → 배지 번호(`#1`, `#2`, ...) 확인
2. **수정 전 백업**: 파일 수정 시 `skydive_backup_file(file_path="...")`
3. **실행**:
   - 직접 조작(기본): `skydive_batch_execute(steps_json=..., mode="skydive", show_hud=True)`
   - 커서 비점유 백그라운드 조작 (*"마우스 건드리지 말고"*, *"백그라운드로"*): `skydive_background_invoke(window_query=..., control_name=..., action="invoke")`

### 우선순위 2: 글로벌 CLI 폴백
MCP 툴이 아직 로드되지 않았을 때는 즉시 아래 글로벌 경로를 사용합니다:
```powershell
python "$HOME\.gemini\config\skills\computer-use\scripts\skydive_engine.py" perceive --window "대상창"
python "$HOME\.gemini\config\skills\computer-use\scripts\skydive_engine.py" batch --mode skydive --steps-json "[...]"
```

---

## 3. 음성 전용 안전 헌법 (Neurosymbolic Safety Gate)

1. **고위험 동작 음성 재확인 필수**: `전송(Send)`, `결제/송금(Pay)`, `영구 삭제(Delete)`, `제출(Submit)`, `처방/판독 확정` 버튼은 절대 자동 클릭하지 않습니다.
   - 반드시 음성으로 *"○○ 버튼(전송/결제/삭제)을 누르기 직전입니다. 진행할까요?"* 라고 묻고, 명시적 승인을 받은 뒤에만 `human_approved=True`로 실행합니다.
2. **민감 앱·2FA 자동 차단**: `1Password`, `Authenticator`, 인터넷뱅킹, 안랩 보안창은 자동 차단되며 6자리 OTP/비밀번호는 절대 읽거나 노출하지 않습니다.
