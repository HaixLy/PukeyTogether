param([string]$GameDirectory)
. (Join-Path $PSScriptRoot 'Pvp-InstallCommon.ps1')
$binary=Get-PvpBinaryDirectory $GameDirectory
Assert-PvpGameStopped $binary
$manifest=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'manifest.json') -Raw | ConvertFrom-Json
$gameHash=(Get-FileHash -LiteralPath (Join-Path $binary 'PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe')).Hash
if ($gameHash -ne $manifest.game_hash) { throw 'Unsupported game version. No files were installed.' }
$payload=Join-Path $PSScriptRoot 'payload'
foreach ($file in $manifest.files) {
 $source=Get-PvpChildPath $payload $file.path
 if ((Get-FileHash -LiteralPath $source).Hash -ne $file.sha256) { throw ('Package checksum failed: '+$file.path) }
 $target=Get-PvpChildPath $binary $file.path
 if (Test-Path -LiteralPath $target -PathType Container) { throw ('Expected a file: '+$target) }
}
$backup=Join-Path $binary ('pukey-pvp-backups\'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+[guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Path $backup -Force | Out-Null
$paths=@($manifest.files | ForEach-Object { $_.path })+@('ue4ss\Mods\mods.txt')
$entries=@()
foreach ($relative in ($paths | Select-Object -Unique)) {
 $target=Get-PvpChildPath $binary $relative
 $exists=Test-Path -LiteralPath $target -PathType Leaf
 $entries+=@{path=$relative;existed=$exists}
 if ($exists) {
  $saved=Get-PvpChildPath $backup $relative
  New-Item -ItemType Directory -Path (Split-Path -Parent $saved) -Force | Out-Null
  Copy-Item -LiteralPath $target -Destination $saved
 }
}
Write-PvpUtf8 (Join-Path $backup 'restore.json') (@{version=$manifest.version;entries=$entries} | ConvertTo-Json -Depth 8)
foreach ($file in $manifest.files) {
 $source=Get-PvpChildPath $payload $file.path
 $target=Get-PvpChildPath $binary $file.path
 New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
 Copy-Item -LiteralPath $source -Destination $target -Force
}
New-Item -ItemType Directory -Force -Path (Join-Path $binary 'ue4ss\Mods\PukeyPvp\bridge\native-out') | Out-Null
$mods=Join-Path $binary 'ue4ss\Mods\mods.txt'
$lines=if (Test-Path -LiteralPath $mods) { @([IO.File]::ReadAllLines($mods)) } else { @() }
$found=$false
$lines=@($lines | ForEach-Object { if ($_ -match '^\s*PukeyPvp\s*:') { $found=$true;'PukeyPvp : 1' } else { $_ } })
if (-not $found) { $lines+= 'PukeyPvp : 1' }
Write-PvpUtf8 $mods (($lines -join [Environment]::NewLine)+[Environment]::NewLine)
foreach ($file in $manifest.files) {
 if ((Get-FileHash -LiteralPath (Get-PvpChildPath $binary $file.path)).Hash -ne $file.sha256) { throw ('Installed checksum failed: '+$file.path) }
}
Write-Output ('Installed '+$manifest.version+' into '+$binary)
Write-Output ('Backup: '+$backup)
