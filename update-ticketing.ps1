param(
  [Parameter(Mandatory=$true)]
  [string]$UpdateZip
)
$ErrorActionPreference = "Stop"
$InstallDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$BackupDir = Join-Path $InstallDir "backups\$Stamp"
$TempDir = Join-Path $env:TEMP "it-ticketing-update-$Stamp"

if (-not (Test-Path $UpdateZip)) { throw "Update zip not found: $UpdateZip" }

Write-Host "IT Ticketing updater"
Write-Host "Install folder: $InstallDir"
Write-Host "Before continuing, close the start-ticketing window so the database is not in use."
Read-Host "Press Enter when the app is stopped"

New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
New-Item -ItemType Directory -Force -Path $TempDir | Out-Null

foreach ($name in @("app.py","README.md","README-LOCAL-WINDOWS.md","README-DOCKER.md","CHANGELOG.md","VERSION","start-ticketing.bat","install-tiny-llm.bat","install-tiny-llm-fast.bat","Dockerfile","docker-compose.yml",".dockerignore",".env.example","docker-start.bat","docker-stop.bat","docker-update.bat","fix-ollama-docker.bat","reset-admin.bat","reset-admin-docker.bat","backup.py","backup-ticketing.bat","check-health.bat","health-monitor.ps1","install-health-monitor.bat","install-daily-backup-task.bat","update-ticketing.ps1","update-ticketing.bat","rollback-ticketing.ps1","rollback-ticketing.bat","test_smoke.py","ticketing.db")) {
  $src = Join-Path $InstallDir $name
  if (Test-Path $src) { Copy-Item $src (Join-Path $BackupDir $name) -Force }
}
$Attachments = Join-Path $InstallDir "attachments"
if (Test-Path $Attachments) {
  Copy-Item $Attachments (Join-Path $BackupDir "attachments") -Recurse -Force
}
$DataDir = Join-Path $InstallDir "data"
if (Test-Path $DataDir) {
  Copy-Item $DataDir (Join-Path $BackupDir "data") -Recurse -Force
}
if (Test-Path (Join-Path $InstallDir "segno")) { Copy-Item (Join-Path $InstallDir "segno") (Join-Path $BackupDir "segno") -Recurse -Force }
if (Test-Path (Join-Path $InstallDir "docs")) { Copy-Item (Join-Path $InstallDir "docs") (Join-Path $BackupDir "docs") -Recurse -Force }
Write-Host "Backup saved to $BackupDir"

Expand-Archive -Path $UpdateZip -DestinationPath $TempDir -Force
$SourceDir = $TempDir
if (-not (Test-Path (Join-Path $SourceDir "app.py"))) {
  $nested = Get-ChildItem $TempDir -Directory | Where-Object { Test-Path (Join-Path $_.FullName "app.py") } | Select-Object -First 1
  if ($nested) { $SourceDir = $nested.FullName }
}
if (-not (Test-Path (Join-Path $SourceDir "app.py"))) { throw "Update zip does not contain app.py" }

foreach ($name in @("app.py","README.md","README-LOCAL-WINDOWS.md","README-DOCKER.md","CHANGELOG.md","VERSION","start-ticketing.bat","install-tiny-llm.bat","install-tiny-llm-fast.bat","Dockerfile","docker-compose.yml",".dockerignore",".env.example","docker-start.bat","docker-stop.bat","docker-update.bat","fix-ollama-docker.bat","reset-admin.bat","reset-admin-docker.bat","backup.py","backup-ticketing.bat","check-health.bat","health-monitor.ps1","install-health-monitor.bat","install-daily-backup-task.bat","update-ticketing.ps1","update-ticketing.bat","rollback-ticketing.ps1","rollback-ticketing.bat","test_smoke.py")) {
  $src = Join-Path $SourceDir $name
  if (Test-Path $src) { Copy-Item $src (Join-Path $InstallDir $name) -Force }
}

if (Test-Path (Join-Path $SourceDir "segno")) { Copy-Item (Join-Path $SourceDir "segno") $InstallDir -Recurse -Force }
if (Test-Path (Join-Path $SourceDir "docs")) { Copy-Item (Join-Path $SourceDir "docs") $InstallDir -Recurse -Force }
$Python = Get-Command python -ErrorAction SilentlyContinue
if ($Python) {
  & python -m py_compile (Join-Path $InstallDir "app.py")
} else {
  & py -3 -m py_compile (Join-Path $InstallDir "app.py")
}
if ($LASTEXITCODE -ne 0) { throw "Updated app.py failed syntax check. Roll back from $BackupDir" }

$Version = if (Test-Path (Join-Path $InstallDir "VERSION")) { Get-Content (Join-Path $InstallDir "VERSION") -Raw } else { "unknown" }
Write-Host "Update complete. Version: $($Version.Trim())"
Write-Host "Your data folder, ticketing.db and attachments were kept and backed up. Database migrations run automatically on startup."
Write-Host "Now double-click start-ticketing.bat and test http://localhost:8080/quick"
Write-Host "If anything is wrong, stop the app and run rollback-ticketing.bat"
