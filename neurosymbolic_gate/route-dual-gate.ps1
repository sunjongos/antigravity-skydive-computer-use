param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$GateArgs
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$GatePy = Join-Path $ScriptDir "jev_gemini_decision_gate.py"

if (-not $GateArgs -or $GateArgs.Count -eq 0) {
    $GateArgs = @("doctor")
}

& python $GatePy @GateArgs
exit $LASTEXITCODE
