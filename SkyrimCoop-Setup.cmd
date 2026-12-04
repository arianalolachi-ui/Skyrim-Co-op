<# : batch portion
@echo off
title Skyrim co-op setup
set "SKYCOOP_SETUP=%~f0"
set "PSModulePath="
setlocal EnableDelayedExpansion
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "Invoke-Expression ([IO.File]::ReadAllText($env:SKYCOOP_SETUP))" & exit /b !errorlevel!
#>
# Source of SkyrimCoop-Setup.cmd, the one-click installer the second player runs (make-friend-kit.ps1 builds
# it: a cmd header plus this file, with the repo and the host's public signing key filled in).
# It finds or picks the kit folder, downloads the host's latest release from GitHub, checks the host's
# signature, puts the updater in place and hands over to tools\update.ps1, which does everything else.
# Keep this file ASCII-only: cmd.exe reads the same file.
$ErrorActionPreference = 'Stop'
$Repo = 'jfrancislandau/Skyrim-Co-op'
$Branch = 'main'
$PubKey = '<RSAKeyValue><Modulus>rU8gVd15HUIVkyVQZEddSfk1IwZlPS6ZznO43L7i9QjeFgX0O4bSVcCEaCT0g2rIniWC9O/K5rYVhRPIhqf9gfxHEq6auHdmULmpCdvN0gYQQ5ntRbRSF9h9IiifDTVTqU76vqaI9fF3uKlnNOCxwbCGpW+ejZt+yV2TUTVqqpn3evlcshSYnyWBMOYa3AAdDS9Ck0+vP44ewDbvHRPhm0cLFxuCzctqNewlu5SVIk12ggABLijUZYqwW2ndqvzTP7gzCm/w07YPmv/6KOdmJCIgd3SJ52fPWPnEvvp2+BhTkjWj5kAakW3JTrAEst5gJpioHyZaR/8H7ySwB7PW/CXBeM3An9t5JRiOguOoXaOmGEzW1EzzU1t4k5X22UfEQ1bHnLchhY0U3OAGqGvE9cqEBE3beWiUQ0wzNjutqwny1Has8sf1f71yrM6aI4y2LLyGih4mE4KGIG5Q5AyiPm7l8YgqqTln296BZ0s2Mu6s+5TvbZM5SBjv8cXuGAe5</Modulus><Exponent>AQAB</Exponent></RSAKeyValue>'
$DefaultDir = 'C:\Games\SkyrimCoop'

function Stop-Setup([string]$Text) {
    Write-Host ''
    Write-Host $Text -ForegroundColor Red
    [void](Read-Host 'Press Enter to close this window')
    exit 1
}

function Test-Kit([string]$Dir) { return $Dir -and (Test-Path -LiteralPath (Join-Path $Dir 'kit\kit-info.json')) }

try {
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch {}
    $ProgressPreference = 'SilentlyContinue'
    Write-Host ''
    Write-Host 'Skyrim co-op setup' -ForegroundColor White
    Write-Host 'Installs (or updates) the modded Skyrim co-op setup so it matches the host''s PC exactly.'
    Write-Host ''

    # 1. Where: an existing kit folder if there is one, otherwise ask (default C:\Games\SkyrimCoop).
    $cands = @()
    if ($env:SKYCOOP_SETUP) { $cands += (Split-Path -Parent $env:SKYCOOP_SETUP) }
    try { $cands += [string](Get-ItemProperty -Path 'HKCU:\Software\SkyrimCoop' -ErrorAction Stop).InstallDir } catch {}
    $cands += $DefaultDir
    $dir = $cands | Where-Object { Test-Kit $_ } | Select-Object -First 1
    if ($dir) {
        Write-Host "Found your Skyrim co-op folder: $dir" -ForegroundColor Green
        Write-Host 'It will be brought up to date with the host.'
    } else {
        Write-Host "Where should it go? Press Enter for $DefaultDir, or type another folder."
        Write-Host 'Already have the co-op kit in another folder? Type that folder to update it.'
        Write-Host 'Keep it out of OneDrive, Desktop, Documents and Program Files, and keep the path short.' -ForegroundColor DarkGray
        $ans = Read-Host 'Folder'
        $dir = $DefaultDir
        if ($ans.Trim()) { $dir = $ans.Trim().Trim('"') }
    }
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $dir = (Resolve-Path -LiteralPath $dir).ProviderPath

    # 2. The host's latest release, checked against the key built into this file.
    $upd = Join-Path $dir '.work\update'
    $staging = Join-Path $upd 'staging'
    $zip = Join-Path $upd 'release.zip'
    New-Item -ItemType Directory -Force -Path $upd | Out-Null
    $url = "https://codeload.github.com/$Repo/zip/refs/heads/$Branch"
    if ($env:SKYCOOP_SOURCE_URL) { $url = $env:SKYCOOP_SOURCE_URL }   # testing only
    Write-Host ''
    Write-Host "Downloading the host's latest release ..."
    for ($try = 1; ; $try++) {
        try { Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing -Headers @{ 'User-Agent' = 'SkyrimCoopSetup' }; break }
        catch { if ($try -ge 3) { Stop-Setup "Could not download $url ($($_.Exception.Message)). Check the internet connection and run this again." }; Start-Sleep -Seconds (3 * $try) }
    }
    if (Test-Path -LiteralPath $staging) { Remove-Item -LiteralPath $staging -Recurse -Force }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::ExtractToDirectory($zip, $staging)
    $rel = $staging
    if (-not (Test-Path -LiteralPath (Join-Path $rel 'release.json'))) {
        $rel = (Get-ChildItem -LiteralPath $staging -Directory | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'release.json') } | Select-Object -First 1).FullName
    }
    if (-not $rel) { Stop-Setup 'The download is not a release of this kit (no release.json). Tell the host.' }
    $bytes = [IO.File]::ReadAllBytes((Join-Path $rel 'release.json'))
    $sig = [Convert]::FromBase64String(([IO.File]::ReadAllText((Join-Path $rel 'release.sig'))).Trim())
    $rsa = New-Object System.Security.Cryptography.RSACryptoServiceProvider
    $rsa.PersistKeyInCsp = $false
    $rsa.FromXmlString($PubKey)
    if (-not $rsa.VerifyData($bytes, $sig, [Security.Cryptography.HashAlgorithmName]::SHA256, [Security.Cryptography.RSASignaturePadding]::Pkcs1)) {
        Stop-Setup 'SIGNATURE CHECK FAILED: this download was not signed by the host. Nothing was changed. Tell the host.'
    }
    $files = ([Text.Encoding]::UTF8.GetString($bytes) | ConvertFrom-Json).files
    foreach ($f in 'tools/update.ps1', 'Update.cmd', 'kit/update-pubkey.xml', 'kit/update-source.json') {
        $p = Join-Path $rel $f
        $hash = ''
        if (Test-Path -LiteralPath $p) {
            $sha = [Security.Cryptography.SHA256]::Create()
            $hash = ([BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($p)))).Replace('-', '').ToLowerInvariant()
        }
        if ($hash -ne [string]$files.$f) {
            Stop-Setup "The download is damaged ($f does not match the host's signature). Run this again."
        }
        $dst = Join-Path $dir $f
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dst) | Out-Null
        Copy-Item -LiteralPath $p -Destination $dst -Force
    }
    Write-Host 'Signature OK. Handing over to the updater, which does the rest.' -ForegroundColor Green

    # 3. tools\update.ps1 checks every file again and runs the whole install.
    & powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File (Join-Path $dir 'tools\update.ps1') -StagedRelease $rel
    exit $LASTEXITCODE
} catch {
    Stop-Setup "Setup failed: $($_.Exception.Message)"
}
