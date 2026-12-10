<#
Skyrim Co-op launcher: a small window to play, update and check the co-op setup.
Opened by the "Skyrim Co-op" desktop shortcut or Launcher.cmd.

  Play            starts Mod Organizer's "Skyrim Together Reborn" (asks first if an update is waiting)
  Update          runs tools\update.ps1 in its own window (installs anything new from the host, then verifies)
  AI voice relay  tools\mantella_mirror.py join: hear the host's AI NPC voices (keep it open while playing)
  Open folder     the kit folder

-Snapshot <file.png> draws the window to a picture and exits (for testing).
#>
param([string]$Snapshot)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Work = Join-Path $Root '.work'
$UpdatePs1 = Join-Path $Root 'tools\update.ps1'
$PsExe = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
try { Add-Type -Name Dpi -Namespace Native -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'; [void][Native.Dpi]::SetProcessDPIAware() } catch {}
[System.Windows.Forms.Application]::EnableVisualStyles()

function Read-Json([string]$Path) {
    try { if (Test-Path -LiteralPath $Path) { return ([IO.File]::ReadAllText($Path) | ConvertFrom-Json) } } catch {}
    return $null
}

function Format-Release([string]$Id) {
    # 20261203-2215-593dfc240f68 -> Dec 3, 2026 10:15 PM
    if ($Id -match '^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})') {
        try { return ([datetime]::new([int]$Matches[1], [int]$Matches[2], [int]$Matches[3], [int]$Matches[4], [int]$Matches[5], 0)).ToString('MMM d, yyyy h:mm tt', [Globalization.CultureInfo]::InvariantCulture) } catch {}
    }
    if ($Id) { return $Id }
    return 'unknown'
}

$ui = @{ proc = $null; check = $null; available = $false; matches = $false; installed = $false }

# ------------------------------------------------------------------ window
# Layout numbers are for 100% display scaling; S() scales them to this screen (fonts, in points, scale by themselves).
$g = [System.Drawing.Graphics]::FromHwnd([IntPtr]::Zero)
$Scale = $g.DpiX / 96.0
$g.Dispose()
function S([double]$V) { return [int][Math]::Round($V * $Scale) }
function Pt([double]$X, [double]$Y) { return New-Object System.Drawing.Point((S $X), (S $Y)) }
function Sz([double]$W, [double]$H) { return New-Object System.Drawing.Size((S $W), (S $H)) }

$font = New-Object System.Drawing.Font('Segoe UI', 10)
$form = New-Object System.Windows.Forms.Form
$form.Text = 'Skyrim Co-op'
$form.AutoScaleMode = [System.Windows.Forms.AutoScaleMode]::None
$form.ClientSize = Sz 600 350
$form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::FixedSingle
$form.MaximizeBox = $false
$form.StartPosition = [System.Windows.Forms.FormStartPosition]::CenterScreen
$form.Font = $font
$form.BackColor = [System.Drawing.Color]::FromArgb(250, 250, 248)
# The Skyrim Together dragon (the shortcut uses it too); the Skyrim icon until that mod is installed
foreach ($exe in (Join-Path $Root 'MO2\mods\Skyrim Together Reborn\SkyrimTogetherReborn\SkyrimTogether.exe'), (Join-Path $Root 'MO2\Stock Game\SkyrimSE.exe')) {
    try { if (Test-Path -LiteralPath $exe) { $form.Icon = [System.Drawing.Icon]::ExtractAssociatedIcon($exe); break } } catch {}
}

function New-Label([int]$X, [int]$Y, [int]$W, [int]$H, [string]$Text, [System.Drawing.Font]$Font = $font) {
    $l = New-Object System.Windows.Forms.Label
    $l.Location = Pt $X $Y
    $l.Size = Sz $W $H
    $l.Text = $Text
    $l.Font = $Font
    $l.AutoEllipsis = $true
    $form.Controls.Add($l)
    return $l
}

function New-Button([int]$X, [int]$Y, [int]$W, [int]$H, [string]$Text) {
    $b = New-Object System.Windows.Forms.Button
    $b.Location = Pt $X $Y
    $b.Size = Sz $W $H
    $b.Text = $Text
    $b.FlatStyle = [System.Windows.Forms.FlatStyle]::System
    $form.Controls.Add($b)
    return $b
}

$title = New-Label 20 10 560 38 'Skyrim Co-op' (New-Object System.Drawing.Font('Segoe UI Semibold', 17))
$sub = New-Label 22 50 560 20 'Modded Skyrim Special Edition with Skyrim Together Reborn' (New-Object System.Drawing.Font('Segoe UI', 9))
$sub.ForeColor = [System.Drawing.Color]::DimGray

$box = New-Object System.Windows.Forms.GroupBox
$box.Text = 'Status'
$box.Location = Pt 20 78
$box.Size = Sz 560 118
$form.Controls.Add($box)
function New-BoxLabel([int]$Y, [int]$H) {
    $l = New-Object System.Windows.Forms.Label
    $l.Location = Pt 12 $Y
    $l.Size = Sz 536 $H
    $l.AutoEllipsis = $true
    $box.Controls.Add($l)
    return $l
}
$lblMine = New-BoxLabel 24 22
$lblHost = New-BoxLabel 48 22
$lblNote = New-BoxLabel 72 38
$lblNote.ForeColor = [System.Drawing.Color]::DimGray
$lblNote.Font = New-Object System.Drawing.Font('Segoe UI', 9)

$btnPlay = New-Button 20 210 270 56 'Play'
$btnPlay.Font = New-Object System.Drawing.Font('Segoe UI Semibold', 13)
$btnUpdate = New-Button 310 210 270 56 'Update'
$btnUpdate.Font = New-Object System.Drawing.Font('Segoe UI Semibold', 13)
$btnVoice = New-Button 20 278 176 34 'AI voice relay'
$btnFolder = New-Button 212 278 176 34 'Open folder'
$btnGuide = New-Button 404 278 176 34 'Co-op guide'
$foot = New-Label 20 322 560 20 'Ask the host for the server address and password. Logs: .work\update-logs' (New-Object System.Drawing.Font('Segoe UI', 8.5))
$foot.ForeColor = [System.Drawing.Color]::Gray

$green = [System.Drawing.Color]::FromArgb(24, 128, 56)
$orange = [System.Drawing.Color]::FromArgb(196, 98, 0)
$red = [System.Drawing.Color]::FromArgb(180, 30, 30)

# ------------------------------------------------------------------ status
function Update-Local {
    $info = Read-Json (Join-Path $Root 'kit\kit-info.json')
    $us = Read-Json (Join-Path $Work 'update-state.json')
    $fs = Read-Json (Join-Path $Work 'friend-state.json')
    $kitId = $null; if ($info) { $kitId = [string]$info.kit_id }
    $mine = $kitId; if ($us -and $us.release) { $mine = [string]$us.release }
    $ui.mine = $mine
    $ui.installed = $fs -and $fs.installed_kit -and (Test-Path -LiteralPath (Join-Path $Root 'MO2\ModOrganizer.exe'))
    $ui.matches = $fs -and $kitId -and $fs.verified_kit -eq $kitId -and $fs.identical -eq $true
    if (-not $ui.installed) {
        $lblMine.Text = 'This PC: not installed yet. Click Update to install everything.'
        $lblMine.ForeColor = $orange
    } elseif ($ui.matches) {
        $lblMine.Text = "This PC: release from $(Format-Release $mine), identical to the host"
        $lblMine.ForeColor = $green
    } elseif ($fs -and $fs.verified_kit -eq $kitId -and $fs.identical -eq $false) {
        $lblMine.Text = "This PC: release from $(Format-Release $mine). Differences found: click Update."
        $lblMine.ForeColor = $red
    } else {
        $lblMine.Text = "This PC: release from $(Format-Release $mine), not finished: click Update."
        $lblMine.ForeColor = $orange
    }
}

function Show-Check {
    $c = Read-Json (Join-Path $Work 'update-check.json')
    $ui.available = $false
    if (-not $c) { $lblHost.Text = 'Host: not checked yet'; $lblHost.ForeColor = [System.Drawing.Color]::DimGray; return }
    if ($c.error) {
        $lblHost.Text = 'Host: could not check for updates (offline?)'
        $lblHost.ForeColor = [System.Drawing.Color]::DimGray
        $lblNote.Text = [string]$c.error
        return
    }
    if ($c.available) {
        $ui.available = $true
        $lblHost.Text = "Host: new release from $(Format-Release $c.latest). Click Update to get it."
        $lblHost.ForeColor = $orange
        if ($c.notes) { $lblNote.Text = "What's new: $($c.notes)" } else { $lblNote.Text = 'Checked for updates at ' + (Get-Date).ToString('h:mm tt') }
    } else {
        $lblHost.Text = 'Host: same release. You are up to date.'
        $lblHost.ForeColor = $green
        $lblNote.Text = 'Checked for updates at ' + (Get-Date).ToString('h:mm tt')
    }
}

function Start-Check {
    if ($ui.check -and -not $ui.check.HasExited) { return }
    $lblHost.Text = 'Host: checking for updates ...'
    $lblHost.ForeColor = [System.Drawing.Color]::DimGray
    $ui.check = Start-Process -FilePath $PsExe -WindowStyle Hidden -PassThru -ArgumentList @(
        '-NoLogo', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$UpdatePs1`"", '-Check', '-NoPause', '-Unattended')
}

function Set-Busy([bool]$Busy) {
    foreach ($b in $btnPlay, $btnUpdate) { $b.Enabled = -not $Busy }
    if ($Busy) { $btnUpdate.Text = 'Updating ...' } else { $btnUpdate.Text = 'Update' }
}

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 700
$timer.Add_Tick({
    if ($ui.check -and $ui.check.HasExited) { $ui.check = $null; Show-Check }
    if ($ui.proc -and $ui.proc.HasExited) {
        $ui.proc = $null
        Set-Busy $false
        Update-Local
        Start-Check
    }
})

# ------------------------------------------------------------------ buttons
function Start-Update {
    if ($ui.proc -and -not $ui.proc.HasExited) { return }
    $ui.proc = Start-Process -FilePath $PsExe -PassThru -ArgumentList @(
        '-NoLogo', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$UpdatePs1`"")
    Set-Busy $true
    $lblNote.Text = 'Updating in the other window: follow what it says there.'
}

$btnUpdate.Add_Click({ Start-Update })

$btnPlay.Add_Click({
    $mo = Join-Path $Root 'MO2\ModOrganizer.exe'
    if (-not $ui.installed -or -not (Test-Path -LiteralPath $mo)) {
        [void][System.Windows.Forms.MessageBox]::Show('Skyrim Co-op is not installed yet. Click Update first.', 'Skyrim Co-op')
        return
    }
    if ($ui.available -or -not $ui.matches) {
        $why = 'This PC does not match the host yet'
        if ($ui.available) { $why = 'The host has published an update' }
        $r = [System.Windows.Forms.MessageBox]::Show("$why, so Skyrim Together may refuse to connect.`n`nUpdate first?", 'Skyrim Co-op',
            [System.Windows.Forms.MessageBoxButtons]::YesNoCancel, [System.Windows.Forms.MessageBoxIcon]::Question)
        if ($r -eq [System.Windows.Forms.DialogResult]::Yes) { Start-Update; return }
        if ($r -eq [System.Windows.Forms.DialogResult]::Cancel) { return }
    }
    Start-Process -FilePath $mo -WorkingDirectory (Split-Path -Parent $mo) -ArgumentList @('-p', 'Coop', '"moshortcut://:Skyrim Together Reborn"')
    $lblNote.Text = 'Starting Skyrim Together through Mod Organizer ...'
})

$btnVoice.Add_Click({
    $us = Read-Json (Join-Path $Work 'update-state.json')
    $py = 'py'; if ($us -and $us.python -and (Test-Path -LiteralPath $us.python)) { $py = [string]$us.python }
    $mirror = Join-Path $Root 'tools\mantella_mirror.py'
    $args2 = @('-I', "`"$mirror`"", 'join')
    if (-not (Test-Path -LiteralPath (Join-Path $Work 'mantella_mirror.json'))) {
        Add-Type -AssemblyName Microsoft.VisualBasic
        $hostAddr = [Microsoft.VisualBasic.Interaction]::InputBox(
            "The host's address (the same one you connect Skyrim Together to). The relay window then asks for the server password once; it is remembered after that.",
            'AI voice relay', '')
        if (-not $hostAddr.Trim()) { return }
        $args2 += @($hostAddr.Trim(), '--save')
    }
    Start-Process -FilePath $py -WorkingDirectory $Root -ArgumentList $args2
    $lblNote.Text = 'Voice relay started in its own window: leave it open while you play.'
})

$btnFolder.Add_Click({ Start-Process -FilePath 'explorer.exe' -ArgumentList "`"$Root`"" })
$btnGuide.Add_Click({
    $g = Join-Path $Root 'COOP_GUIDE.md'
    if (Test-Path -LiteralPath $g) { Start-Process -FilePath 'notepad.exe' -ArgumentList "`"$g`"" }
})

# ------------------------------------------------------------------ start
Update-Local
if ($Snapshot) {
    Show-Check
    $form.StartPosition = [System.Windows.Forms.FormStartPosition]::Manual
    $form.Location = New-Object System.Drawing.Point(-3000, -3000)
    $form.ShowInTaskbar = $false
    $form.Show()
    [System.Windows.Forms.Application]::DoEvents()
    $bmp = New-Object System.Drawing.Bitmap($form.Width, $form.Height)
    $form.DrawToBitmap($bmp, (New-Object System.Drawing.Rectangle(0, 0, $form.Width, $form.Height)))
    $bmp.Save($Snapshot, [System.Drawing.Imaging.ImageFormat]::Png)
    $form.Close()
    return
}
$form.Add_Shown({ Start-Check; $timer.Start() })
[void]$form.ShowDialog()
$timer.Stop()
