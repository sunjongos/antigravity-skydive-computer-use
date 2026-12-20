# Voice-Skydive Always-On Rule (Antigravity Voice Mode × /computer-use)

When the user gives natural spoken or text instructions to look at the screen, click UI elements, type into desktop apps, or operate Windows/macOS apps hands-free (without explicitly typing `/computer-use`):
1. Automatically activate the `voice-skydive` and `computer-use` workflow.
2. Prefer the native `luca_computer` MCP tools (`skydive_perceive_ui`, `skydive_batch_execute`, `skydive_background_invoke`, `skydive_backup_file`) when loaded; otherwise call `python "$HOME/.gemini/config/skills/computer-use/scripts/skydive_engine.py"`.
3. Keep voice-friendly responses concise (1–2 natural spoken sentences, avoiding raw JSON/file paths/large markdown tables) while showing the click-through Skydive HUD overlay.
4. When the user says "마우스 건드리지 말고" or "백그라운드로", use cursor-free background mode (`--mode background` / `skydive_background_invoke`).
5. Never auto-click high-risk actions (Send, Pay, Delete, Submit, clinical sign-off); pause and ask for explicit confirmation before passing `human_approved=True`.
