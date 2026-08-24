$ErrorActionPreference = "Stop"

Write-Host "=== CTI KG Thesis - Week 0 prerequisite check ==="

Write-Host "`n[1/4] Python"
python --version

Write-Host "`n[2/4] Git"
git --version

Write-Host "`n[3/4] Docker CLI"
docker --version

Write-Host "`n[4/4] Docker Engine"
docker info --format "Server Version: {{.ServerVersion}}"

Write-Host "`nPREREQUISITES_OK"
