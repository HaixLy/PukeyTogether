$ErrorActionPreference='Stop'
function Get-PvpBinaryDirectory([string]$GameDirectory) {
 $candidates=@()
 if ($GameDirectory) { $candidates+= $GameDirectory }
 else {
  $steam=(Get-ItemProperty -LiteralPath 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).SteamPath
  if ($steam) {
   $libraries=@($steam)
   $vdf=Join-Path $steam 'steamapps\libraryfolders.vdf'
   if (Test-Path -LiteralPath $vdf) {
    foreach ($match in [regex]::Matches([IO.File]::ReadAllText($vdf),'"path"\s+"([^"]+)"')) { $libraries+=$match.Groups[1].Value.Replace('\\','\') }
   }
   foreach ($library in $libraries) { $candidates+=Join-Path $library 'steamapps\common\PUKEY_GODDESS_SHOT_TRICK' }
  }
 }
 foreach ($candidate in $candidates) {
  foreach ($suffix in @('','Binaries\Win64','PUKEY_GODDESS_SHOT_TRICK\Binaries\Win64')) {
   $directory=if ($suffix) { Join-Path $candidate $suffix } else { $candidate }
   if (Test-Path -LiteralPath (Join-Path $directory 'PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe') -PathType Leaf) { return [IO.Path]::GetFullPath($directory).TrimEnd('\') }
  }
 }
 throw 'Game not found. Supply -GameDirectory with the Steam game folder.'
}
function Get-PvpChildPath([string]$Root,[string]$Relative) {
 $absolute=[IO.Path]::GetFullPath((Join-Path $Root $Relative))
 if (-not $absolute.StartsWith($Root.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Invalid package path' }
 return $absolute
}
function Assert-PvpGameStopped([string]$BinaryDirectory) {
 foreach ($process in (Get-CimInstance Win32_Process | Where-Object { $_.Name -in @('PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe','PukeyNativeBridge.exe') })) {
  if ($process.ExecutablePath -and $process.ExecutablePath.StartsWith($BinaryDirectory+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Close the game and its room helper before installing or restoring.' }
 }
}
function Write-PvpUtf8([string]$Path,[string]$Text) { [IO.File]::WriteAllText($Path,$Text,[Text.UTF8Encoding]::new($false)) }
