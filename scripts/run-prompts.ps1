# Runs the 12 Dec prompts one after another with Claude Code (headless).
# For each task: 1) build pass, 2) checks, 3) independent review-and-fix pass, 4) checks again.
# A task is committed on the LOCAL branch "dec12-work" (never pushed) only when the final checks pass.
# The run stops at the first task that still fails, so nothing is built on a broken step.
# Re-running skips finished tasks (scripts/prompts/logs/<task>.done).
#   -Only 03_P2b     run one task again
#   -Model opus      model for both passes (default: opus)
param([string]$Only = "", [string]$Model = "opus")
$ErrorActionPreference = "Stop"
$utf8 = New-Object System.Text.UTF8Encoding $false
$OutputEncoding = $utf8
[Console]::OutputEncoding = $utf8
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
$prompts = Join-Path $PSScriptRoot "prompts"
$logs = Join-Path $prompts "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

function Stop-Run([string]$message) {
  Write-Host ""
  Write-Host "STOPPED: $message" -ForegroundColor Red
  Write-Host "Logs: $logs"
  exit 1
}

function Invoke-Claude([string]$text, [string]$log) {
  $text | claude -p "Do the task given in the input, following its instructions exactly." `
    --model $Model `
    --permission-mode acceptEdits `
    --allowedTools "Bash" "Read" "Edit" "Write" "Glob" "Grep" "TodoWrite" "WebFetch" `
    --disallowedTools "Bash(git commit:*)" "Bash(git push:*)" "Bash(git reset:*)" "Bash(git clean:*)" "Bash(git checkout:*)" "Bash(git switch:*)" "Bash(git stash:*)" "Bash(git rebase:*)" "Bash(rm -rf:*)" "Bash(Remove-Item -Recurse:*)" "Bash(docker system prune:*)" "Bash(docker volume rm:*)" `
    2>&1 | Tee-Object -FilePath $log
  if ($LASTEXITCODE -ne 0) { Stop-Run "Claude Code exited with code $LASTEXITCODE (usage limit reached?). See $log. Run again later to continue." }
}

function Test-Checks([string]$log) {
  powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "check.ps1") *>&1 | Tee-Object -FilePath $log | Out-Host
  return (Select-String -Path $log -Pattern "ALL CHECKS PASSED" -Quiet)
}

if (-not (Get-Command claude -ErrorAction SilentlyContinue)) { Stop-Run "Claude Code (claude) is not installed or not on PATH." }
docker info *> $null
if ($LASTEXITCODE -ne 0) { Stop-Run "Docker Desktop is not running. Start it and run this again." }
docker compose up -d db *> $null

$branch = (git rev-parse --abbrev-ref HEAD).Trim()
if ($branch -ne "dec12-work") {
  git show-ref --verify --quiet refs/heads/dec12-work
  if ($LASTEXITCODE -eq 0) { git checkout dec12-work } else { git checkout -b dec12-work }
  if ($LASTEXITCODE -ne 0) { Stop-Run "Could not switch to branch dec12-work (uncommitted changes?)." }
}

$preamble = Get-Content (Join-Path $prompts "_preamble.md") -Raw -Encoding UTF8
$review = Get-Content (Join-Path $prompts "_review.md") -Raw -Encoding UTF8
$tasks = Get-ChildItem $prompts -Filter "[0-9]*.md" | Sort-Object Name
if ($Only -ne "") { $tasks = $tasks | Where-Object { $_.BaseName -eq $Only } }

foreach ($task in $tasks) {
  $name = $task.BaseName
  $done = Join-Path $logs "$name.done"
  if ((Test-Path $done) -and $Only -eq "") { Write-Host "skip $name (done)"; continue }
  $taskText = Get-Content $task.FullName -Raw -Encoding UTF8

  Write-Host ""
  Write-Host "=== $name  build  $(Get-Date -Format 'yyyy-MM-dd HH:mm') ===" -ForegroundColor Cyan
  Invoke-Claude ($preamble + $taskText) (Join-Path $logs "$name.1-build.log")
  Write-Host "--- checks after build ---"
  $null = Test-Checks (Join-Path $logs "$name.2-check.log")

  Write-Host "=== $name  review  $(Get-Date -Format 'yyyy-MM-dd HH:mm') ===" -ForegroundColor Cyan
  Invoke-Claude ($review + $taskText) (Join-Path $logs "$name.3-review.log")
  Write-Host "--- final checks ---"
  if (-not (Test-Checks (Join-Path $logs "$name.4-check.log"))) {
    Stop-Run "${name}: checks still fail after the review pass. Nothing was committed for this task."
  }

  git add -A
  git commit -q -m "${name}: 12 Dec update (Claude Code build + review, checks passed; to review)"
  if ($LASTEXITCODE -ne 0) { Stop-Run "${name}: git commit failed." }
  New-Item -ItemType File -Force -Path $done | Out-Null
  Write-Host "$name done and committed locally." -ForegroundColor Green
}
Write-Host ""
Write-Host "All tasks finished. Branch dec12-work is LOCAL; nothing was pushed. Tell Claude to review the logs and commits." -ForegroundColor Green
