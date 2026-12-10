# Give the existing "Skyrim Co-op" launcher shortcut the Skyrim Together dragon icon, as on the host's launcher.
# New installs get it from the updater's Ensure-Shortcut; this updates a shortcut made before (the desktop one,
# under whatever name, and a copy pinned to the taskbar). Shortcuts that don't open this kit's launcher are left alone.
param($Kit)

$icon = Join-Path $Kit.Mods 'Skyrim Together Reborn\SkyrimTogetherReborn\SkyrimTogether.exe'
if (-not (Test-Path -LiteralPath $icon)) { Say '   Skyrim Together is not installed yet: the shortcut keeps its icon'; return }
$launcher = Join-Path $Kit.Root 'tools\launcher.ps1'

$desk = $Kit.Desktop
if (-not $desk) { $desk = [Environment]::GetFolderPath('Desktop') }
$dirs = @($desk, (Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar'))

$ws = New-Object -ComObject WScript.Shell
$done = 0
foreach ($d in $dirs) {
    if (-not $d -or -not (Test-Path -LiteralPath $d)) { continue }
    foreach ($f in @(Get-ChildItem -LiteralPath $d -Filter '*.lnk' -File -ErrorAction SilentlyContinue)) {
        try {
            $lnk = $ws.CreateShortcut($f.FullName)
            if ($lnk.Arguments.IndexOf($launcher, [StringComparison]::OrdinalIgnoreCase) -lt 0) { continue }
            if ($lnk.IconLocation -eq "$icon,0") { continue }
            $lnk.IconLocation = "$icon,0"
            $lnk.Save()
            $done++
        } catch { Say "   could not change the icon of $($f.Name): $($_.Exception.Message)" 'Yellow' }
    }
}
if ($done) { Say "   gave $done launcher shortcut(s) the Skyrim Together icon" 'Green' }
