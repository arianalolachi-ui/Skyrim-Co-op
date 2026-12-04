@setlocal EnableDelayedExpansion & set "PSModulePath=" & title Skyrim co-op update & powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\update.ps1" %* & exit /b !errorlevel!
