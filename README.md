# 🔒 Antigravity `/computer-use` — Skydive v4.6 Turbo × Gemini `@Computer-Use` (Private Repository)

> **비공개 사내 전용 레포지토리 (LCK lab · Luca HQ Private Asset)**
> 본 저장소는 비공개(`PRIVATE`) 전용으로 관리되며 외부 공개를 금합니다.

미국·영어·macOS 전용 제약을 완전히 제거하고, **ChatGPT Skydive(82.2 FPS 실시간 델타 스트림 · 투명 HUD · 마우스 개입/ESC 즉시 제어권 양보)** 아키텍처와 **Google Mac Gemini `@Computer Use`(커서 이동 0.0px 비점유 백그라운드 제어 · 앱 허용/차단 · 24시간 파일 자동 백업)**, 그리고 **Neurosymbolic Dual-Gate 판단 헌법(`JevRouter[OpenRouter] × Gemini Decision 2[Gemini API]`)** 을 결합한 하이브리드 컴퓨터 제어 엔진입니다.

---

## 1. 실측 성능 극대화 벤치마크 (Windows 11 4K `3840 × 2160` 듀얼모니터)

| 최적화 루프 | 아키텍처 변화 | E2E 통과 | 4K 전체 지각 | 실시간 스트림 델타 | 타겟 창 ROI | 종합 점수 |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| **Iter 0** | 초기형 (Pillow 4K PNG + 무제한 UIA) | `7 / 8` | `3,856.78 ms` | `328.34 ms` | `580.89 ms` | `47.349` |
| **Iter 1** | Win32 `EnumChildWindows` + `45ms` UIA 타임버짓 | `7 / 8` | `256.86 ms` | `268.55 ms` | `314.10 ms` | `61.638` |
| **Iter 2** | Zero-Copy BGRA NumPy + SIMD OpenCV + 창 ROI 크롭 | `7 / 8` | `222.27 ms` | `194.73 ms` | `58.24 ms` | `71.422` |
| **Iter 4** | 정확 창 핸들 우선순위 + GDI `StretchBlt` 델타 캐시 | `7 / 8` | `277.08 ms` | `30.26 ms` | `117.93 ms` | `76.406` |
| **Iter 5** | **v4.6 Turbo** (`imencode` 한글경로 + 비점유 `WM_COMMAND`) | **`8 / 8`** | **`198.00 ms` (19.5×)** | **`12.16 ms` (82.2 FPS, 27×)** | **`33.86 ms` (17.2×)** | **`92.677`** |

---

## 2. 빠른 설치 (Quick Install)

### Windows 11 (4K Per-Monitor DPI V2 완벽 지원 — 순수 Python 원클릭 설치 권장)
```powershell
python install_windows.py
# -> 필수 패키지 설치 + /computer-use & /voice-skydive 글로벌 스킬 복사
#    + luca_computer MCP 자동 등록 + doctor 자동 검증
```

### macOS Sequoia 15+ (Apple Silicon)
```bash
bash skills/computer-use/scripts/install_macos.sh
# 시스템 설정 -> 개인정보 보호 및 보안 -> [손쉬운 사용] 및 [화면 기록] 권한 허용
```

---

## 3. 두 가지 핵심 모드

1. **`skydive` 모드 (`--mode skydive`, 기본)**:
   - 초고속 UIA + OpenCV Set-of-Mark(`#1`, `#2`, ...) 번호 배지 + 다단계 원자 배치 매크로(`batch`)
   - 화면 우측 상단 비차단(Click-Through) 투명 HUD & 타겟 하이라이트 링 표시
   - 물리 마우스 이동(`>48px`) 또는 `ESC` 키 입력 시 즉시 제어권 양보(`yielded_to_user`)
   - 클립보드 보존형 초고속 **한글 유니코드 입력** 지원
2. **`background` 모드 (`--mode background`, 커서 비점유)**:
   - 물리 마우스 커서를 **`0.0 px`** 도 움직이지 않고 Win32 `SendMessage(WM_COMMAND)` / UIA `InvokePattern` / Headless Playwright로 백그라운드 병렬 제어
3. **`voice-skydive` 핸즈프리 음성 제어 (Antigravity Voice Mode × `/computer-use`)**:
   - Antigravity App의 **Start Voice Mode** 또는 CLI의 `/voice live`(`F6`)를 켠 상태에서 `/computer-use`를 직접 입력하지 않고 자연어 음성(*"크롬 창 열어 봐"*, *"네이버로 이동해"*, *"마우스 건드리지 말고 백그라운드로..."*)으로 데스크톱을 즉시 제어
   - `luca_computer` MCP 네이티브 툴 우선 실행 + 1~2문장 구어체 요약 + 실시간 투명 HUD 동시 표시 + 고위험 버튼(전송·결제·삭제) 음성 재확인 게이트
   - 워크스페이스 상시 규칙 템플릿(`rules/voice-skydive.md`)을 프로젝트 `.agent/rules/`에 복사하면 모든 음성 세션에서 자동 활성화

---

## 4. 헌법 안전장치 (5-Layer Protection)
- **앱 차단 목록 (`skills/computer-use/policy.json`)**: `1Password`, `Bitwarden`, `Authenticator`, 인터넷뱅킹 등 기본 차단
- **2FA / OTP 자동 마스킹**: 화면 내 비밀번호 필드 및 6자리 OTP 인증번호 `[REDACTED_2FA_OTP_CODE]` 자동 치환
- **24시간 SHA-256 자동 백업**: 파일 수정 전 자동 스냅샷 백업 및 `restore` 원클릭 복원
- **고위험 인간승인 불변 (`human_approval_required`)**: `전송(Send)`, `결제(Pay)`, `영구삭제(Delete)`, `처방/판독 확정` 클릭 시 사전 승인 없으면 커서 이동 전 즉시 정지
- **Neurosymbolic Dual-Gate (`neurosymbolic_gate/`)**: `JevRouter(OpenRouter API) × Gemini Decision 2(Gemini Decisions API 6-Primitive)` 통합 포함

---

## 5. 디렉토리 구조
```text
├── install_windows.py                       # Windows 11 순수 Python 원클릭 설치기 (/computer-use + /voice-skydive + MCP)
├── install_windows.ps1                      # Windows 11 PowerShell 보조 설치기
├── requirements.txt                         # Python 의존성
├── rules/
│   └── voice-skydive.md                     # Antigravity 음성 모드 상시 적용 워크스페이스 규칙 템플릿
├── skills/
│   ├── computer-use/
│   │   ├── SKILL.md                         # Antigravity /computer-use 메인 스킬 정의
│   │   ├── policy.json                      # 앱 허용/차단 및 백업·마우스 개입 정책
│   │   └── scripts/
│   │       ├── skydive_engine.py            # v4.6 Turbo 하이브리드 지각·배치·백그라운드 엔진
│   │       ├── skydive_hud.py               # 비차단 투명 HUD & 타겟 링 오버레이
│   │       ├── macos_native_bridge.py       # macOS Mail/Notes/Reminders 네이티브 브릿지
│   │       └── install_macos.sh             # macOS Sequoia 15+ 원클릭 설치기 (/computer-use + /voice-skydive)
│   └── voice-skydive/
│       └── SKILL.md                         # Antigravity 고급 음성(Voice Mode) × Skydive 핸즈프리 스킬
├── mcp/mcp_computer_chrome.py               # luca_computer MCP V4 서버 (글로벌 스킬 자동 탐색)
├── neurosymbolic_gate/                      # JevRouter × Gemini Decision 2 헌법 및 게이트 엔진
├── tests/                                   # E2E 및 8종 실환경 성능 벤치마크 스위트
└── docs/Antigravity_Computer-Use_Skydive_Install_Guide.pdf
```
