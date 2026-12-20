$ErrorActionPreference = "Stop"
python -m pip install -r requirements.txt
$Dst = Join-Path $HOME ".gemini\config\skills\computer-use"
New-Item -ItemType Directory -Force -Path $Dst | Out-Null
Copy-Item -Recurse -Force ".\skills\computer-use\*" $Dst
Write-Host "✅ Installed /computer-use (Skydive v4.6 Turbo) to $Dst" -ForegroundColor Green
python "$Dst\scripts\skydive_engine.py" doctor
