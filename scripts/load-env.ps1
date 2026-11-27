# Loads the repo-root .env into the current PowerShell session (dot-source it):
#   . .\scripts\load-env.ps1
# Variables already set in the process are not overwritten.
$envFile = Join-Path (Split-Path $PSScriptRoot -Parent) '.env'
if (-not (Test-Path $envFile)) { throw ".env not found. Copy .env.example to .env and fill it in." }
foreach ($line in Get-Content $envFile -Encoding utf8) {
  if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$' -and -not [Environment]::GetEnvironmentVariable($Matches[1])) {
    [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2].Trim('"'))
  }
}
