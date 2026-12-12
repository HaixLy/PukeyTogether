param([string]$GameDirectory,[string]$BackupName)
. (Join-Path $PSScriptRoot 'Pvp-InstallCommon.ps1')
$binary=Get-PvpBinaryDirectory $GameDirectory
Assert-PvpGameStopped $binary
$backupRoot=Join-Path $binary 'pukey-pvp-backups'
if ($BackupName) { $backup=Get-PvpChildPath $backupRoot $BackupName }
else {
 $latest=Get-ChildItem -LiteralPath $backupRoot -Directory | Sort-Object Name -Descending | Select-Object -First 1
 if (-not $latest) { throw 'No installation backup was found.' };$backup=$latest.FullName
}
$manifest=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'manifest.json') -Raw | ConvertFrom-Json
$allowed=@($manifest.files | ForEach-Object { $_.path })+@('ue4ss\Mods\mods.txt')
$restore=Get-Content -LiteralPath (Join-Path $backup 'restore.json') -Raw | ConvertFrom-Json
foreach ($entry in $restore.entries) {
 if ($entry.path -notin $allowed) { throw 'Unexpected path in restore manifest' }
 $target=Get-PvpChildPath $binary $entry.path
 if (Test-Path -LiteralPath $target -PathType Container) { throw 'A payload path became a directory; restore stopped.' }
 if ($entry.existed) {
  $saved=Get-PvpChildPath $backup $entry.path
  if (-not (Test-Path -LiteralPath $saved -PathType Leaf)) { throw 'An original backup file is missing.' }
 }
}
foreach ($entry in $restore.entries) {
 $target=Get-PvpChildPath $binary $entry.path
 if ($entry.existed) { Copy-Item -LiteralPath (Get-PvpChildPath $backup $entry.path) -Destination $target -Force }
 elseif (Test-Path -LiteralPath $target -PathType Leaf) { Remove-Item -LiteralPath $target }
}
Write-Output ('Restored original files from '+$backup)
Write-Output 'Save files, room data and backup folders were retained.'
