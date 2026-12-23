# Keep the router's port forwards for co-op pointing at this PC (the one that runs the server), through UPnP.
# On the host's PC tools\start-server.ps1 runs it; on the friend's, tools\friend-host.ps1 (Windows PowerShell 5.1, ASCII only).
#   pwsh -File tools\upnp.ps1          # check, and re-add any forward that is missing or points at an old LAN address
#   pwsh -File tools\upnp.ps1 -Check   # only report
# The forwards: UDP+TCP 10578 (Skyrim Together server) and TCP 10579 (Mantella voice relay). A router reboot or a
# new DHCP address for this PC drops or strands them; tools\start-server.ps1 runs this every session.
param([switch]$Check)
$ErrorActionPreference = "Stop"

$want = @(
    @{ Port = 10578; Proto = "UDP"; Desc = "Skyrim Together server (UDP)" },
    @{ Port = 10578; Proto = "TCP"; Desc = "Skyrim Together server (TCP)" },
    @{ Port = 10579; Proto = "TCP"; Desc = "Mantella voice relay (TCP)" }
)

$route = Get-NetRoute -DestinationPrefix 0.0.0.0/0 -ErrorAction SilentlyContinue |
    Sort-Object { $_.RouteMetric + $_.InterfaceMetric } | Select-Object -First 1
if (-not $route) { Write-Warning "no default route: is this PC online?"; exit 1 }
$ip = (Get-NetIPAddress -AddressFamily IPv4 -InterfaceIndex $route.InterfaceIndex | Select-Object -First 1).IPAddress

$maps = $null
try { $maps = (New-Object -ComObject HNetCfg.NATUPnP).StaticPortMappingCollection } catch { }
if ($null -eq $maps) {
    Write-Warning "the router did not answer UPnP (turned off, or Windows network discovery is off). The other player may not reach the server; see COOP_GUIDE.md, Networking."
    exit 1
}

$bad = 0
foreach ($w in $want) {
    $m = $null
    try { $m = $maps.Item($w.Port, $w.Proto) } catch { }
    $ok = $m -and $m.InternalClient -eq $ip -and $m.InternalPort -eq $w.Port -and $m.Enabled
    if ($ok) { Write-Host ("  port forward {0} {1} -> {2}: ok" -f $w.Proto, $w.Port, $ip); continue }
    $was = if ($m) { "points at $($m.InternalClient)" } else { "missing" }
    if ($Check) { Write-Warning ("port forward {0} {1} {2}" -f $w.Proto, $w.Port, $was); $bad++; continue }
    try {
        if ($m) { $maps.Remove($w.Port, $w.Proto) }
        [void]$maps.Add($w.Port, $w.Proto, $w.Port, $ip, $true, $w.Desc)
        Write-Host ("  port forward {0} {1} -> {2}: re-added (was {3})" -f $w.Proto, $w.Port, $ip, $was)
    } catch {
        Write-Warning ("could not add port forward {0} {1}: {2}" -f $w.Proto, $w.Port, $_.Exception.Message); $bad++
    }
}
exit [int]($bad -gt 0)
