# Isolated production-mode Compose smoke, persistence, migration and backup/restore.
$ErrorActionPreference='Stop'
$env:POSTGRES_PASSWORD=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(24))
$env:WEB_ORIGIN='https://evalforge-validation.example.test'
$env:WEB_PORT='13001'
$env:EVALFORGE_ALLOW_REGISTRATION='true'
$validationProject='evalforge-validation-'+[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
$arguments=@('-p',$validationProject,'-f','compose.yml','-f','compose.production.yml')
function Compose-Check { & docker compose @arguments @args; if($LASTEXITCODE -ne 0){throw "Compose failed"} }
$report=@{}
try {
  Compose-Check up -d --build --wait --wait-timeout 90
  $report.startup='PASS'
  $uri='http://localhost:13001/api/auth/register'
  $body=@{email='verify@evaluation.test';password='validation-only-password-2026'}|ConvertTo-Json
  $account=Invoke-RestMethod -Method Post -Uri $uri -ContentType 'application/json' -Body $body
  $headers=@{Authorization='Bearer '+$account.token}
  $workspaces=Invoke-RestMethod 'http://localhost:13001/api/workspaces' -Headers $headers
  if($workspaces.total -ne 1){throw 'Unexpected persisted workspace'}
  try {
    Invoke-RestMethod -Method Post -Uri $uri -ContentType 'application/json' -Body '{"email":"demo@evalforge.local","password":"EvalForge-demo-local-2026"}' | Out-Null
    throw 'Demo registration accepted'
  } catch {
    if($_.Exception.Response.StatusCode.value__ -ne 403){throw}
  }
  $report.production_demo_disabled='PASS'
  Compose-Check exec -T api alembic check
  $report.migrations='PASS'
  Compose-Check exec -T db pg_dump -U evalforge -Fc -f /tmp/validation-backup.dump evalforge
  Compose-Check exec -T db createdb -U evalforge evalforge_restore
  Compose-Check exec -T db pg_restore -U evalforge -d evalforge_restore /tmp/validation-backup.dump
  $count=(& docker compose @arguments exec -T db psql -U evalforge -d evalforge_restore -Atc "select count(*) from users")
  if($LASTEXITCODE -ne 0 -or $count.Trim() -ne '1'){throw 'Restore verification failed'}
  $report.backup_restore='PASS'
  Compose-Check restart api worker web
  Compose-Check up -d --wait --wait-timeout 90
  $after=Invoke-RestMethod 'http://localhost:13001/api/workspaces' -Headers $headers
  if($after.total -ne 1){throw 'State did not survive restart'}
  $report.service_restart_and_persistence='PASS'
  Compose-Check down
  Compose-Check up -d --wait --wait-timeout 90
  $again=Invoke-RestMethod 'http://localhost:13001/api/workspaces' -Headers $headers
  if($again.total -ne 1){throw 'Volume persistence failed'}
  $report.volume_persistence='PASS'
  $report | ConvertTo-Json | Set-Content -Encoding utf8 docs/deployment-validation.json
} finally {
  # Only the unique, synthetic validation project created by this script is stopped.
  & docker compose @arguments down -v
  Remove-Item Env:POSTGRES_PASSWORD,Env:WEB_ORIGIN,Env:WEB_PORT,Env:EVALFORGE_ALLOW_REGISTRATION -ErrorAction SilentlyContinue
}
