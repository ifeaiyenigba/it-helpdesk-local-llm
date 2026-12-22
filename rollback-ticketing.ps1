$ErrorActionPreference = "Stop"
$InstallDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackupsRoot = Join-Path $InstallDir "backups"
$Latest = Get-ChildItem $BackupsRoot -Directory | Sort-Object Name -Descending | Select-Object -First 1
if (-not $Latest) { throw "No backup found in $BackupsRoot" }
Write-Host "Latest backup: $($Latest.FullName)"
Write-Host "Close the start-ticketing window first. This restores app files, database and attachments from that backup."
$confirm = Read-Host "Type ROLLBACK to continue"
if ($confirm -ne "ROLLBACK") { Write-Host "Cancelled."; exit 0 }
foreach ($name in @("app.py","README.md","README-LOCAL-WINDOWS.md","README-DOCKER.md","CHANGELOG.md","VERSION","start-ticketing.bat","install-tiny-llm.bat","install-tiny-llm-fast.bat","Dockerfile","docker-compose.yml",".dockerignore",".env.example","docker-start.bat","docker-stop.bat","docker-update.bat","fix-ollama-docker.bat","reset-admin.bat","reset-admin-docker.bat","backup.py","backup-ticketing.bat","check-health.bat","health-monitor.ps1","install-health-monitor.bat","install-daily-backup-task.bat","update-ticketing.ps1","update-ticketing.bat","rollback-ticketing.ps1","rollback-ticketing.bat","test_smoke.py","ticketing.db")) {
  $src = Join-Path $Latest.FullName $name
  if (Test-Path $src) { Copy-Item $src (Join-Path $InstallDir $name) -Force }
}
$BackupAttachments = Join-Path $Latest.FullName "attachments"
if (Test-Path $BackupAttachments) {
  $CurrentAttachments = Join-Path $InstallDir "attachments"
  if (Test-Path $CurrentAttachments) { Remove-Item $CurrentAttachments -Recurse -Force }
  Copy-Item $BackupAttachments $CurrentAttachments -Recurse -Force
}
$BackupData = Join-Path $Latest.FullName "data"
if (Test-Path $BackupData) {
  $CurrentData = Join-Path $InstallDir "data"
  if (Test-Path $CurrentData) { Remove-Item $CurrentData -Recurse -Force }
  Copy-Item $BackupData $CurrentData -Recurse -Force
}
Write-Host "Rollback complete. Start the app again with start-ticketing.bat"
