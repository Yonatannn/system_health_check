"""Read-only network/system queries.

This is the ONLY module in the technician app that talks to network adapters or
the network, and every operation here is strictly read-only:

  * Get-NetAdapter / Get-NetIPAddress  (enumerate adapters + their IPs)
  * ping                               (reachability test)

There is deliberately no Set-*, New-NetIPAddress, Remove-NetIPAddress, or any
other state-changing command anywhere in the technician code path. Keeping all
system access funnelled through this one read-only module makes that guarantee
easy to audit.

On non-Windows (developer machines) the adapter enumeration returns mock data so
the engine and UI can be exercised without a Windows host.
"""
from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass, field

IS_WINDOWS = sys.platform == "win32"

# Read-only PowerShell: lists adapters and their IPv4 addresses. No mutation.
_LIST_ADAPTERS_PS = r"""
$adapters = Get-NetAdapter | Where-Object { $_.Status -ne 'Not Present' }
$result = @()
foreach ($a in $adapters) {
    $ips = Get-NetIPAddress -InterfaceIndex $a.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue
    $ipList = @()
    foreach ($ip in $ips) { $ipList += @{ address = $ip.IPAddress; prefix = [int]$ip.PrefixLength } }
    $result += @{
        name        = $a.Name
        index       = [int]$a.InterfaceIndex
        mac         = $a.MacAddress
        description = $a.InterfaceDescription
        status      = "$($a.Status)"
        ipv4        = $ipList
    }
}
ConvertTo-Json -Depth 4 $result
"""


@dataclass
class AdapterInfo:
    name: str
    index: int
    mac: str
    description: str
    status: str
    ipv4: list[tuple[str, int]] = field(default_factory=list)


def _mock_adapters() -> list[AdapterInfo]:
    return [
        AdapterInfo("Ethernet 1", 1, "AA-BB-CC-DD-EE-01", "Intel(R) Ethernet Connection", "Up",
                    [("192.168.1.100", 24)]),
        AdapterInfo("Ethernet 2", 2, "AA-BB-CC-DD-EE-02", "USB Ethernet Adapter", "Up",
                    [("192.168.2.100", 24)]),
        AdapterInfo("Wi-Fi", 3, "AA-BB-CC-DD-EE-03", "Wireless LAN Adapter", "Disconnected", []),
    ]


def _no_window_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def list_adapters() -> list[AdapterInfo]:
    """Enumerate network adapters (read-only). Mock data off-Windows."""
    if not IS_WINDOWS:
        return _mock_adapters()
    try:
        proc = subprocess.run(
            ["powershell", "-NonInteractive", "-NoProfile", "-Command", _LIST_ADAPTERS_PS],
            capture_output=True, text=True, timeout=20,
            creationflags=_no_window_flags(),
        )
    except Exception:
        return []
    if proc.returncode != 0 or not proc.stdout.strip():
        return []
    try:
        data = json.loads(proc.stdout)
    except Exception:
        return []
    if isinstance(data, dict):
        data = [data]
    adapters: list[AdapterInfo] = []
    for d in data:
        ipv4 = [(i["address"], int(i["prefix"])) for i in (d.get("ipv4") or [])]
        adapters.append(AdapterInfo(
            name=d.get("name", ""),
            index=int(d.get("index", 0)),
            mac=d.get("mac", "") or "",
            description=d.get("description", "") or "",
            status=d.get("status", "") or "",
            ipv4=ipv4,
        ))
    return adapters


def ping(host: str, timeout_seconds: int = 5) -> bool:
    """Return True if a single echo reply comes back. Read-only.

    A plain `ping <ip>` — exactly what works from a terminal. We require an
    actual TTL reply because ping can exit 0 on a router's "destination
    unreachable" message.
    """
    if IS_WINDOWS:
        cmd = ["ping", "-n", "1", host]
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True,
                timeout=timeout_seconds + 5, creationflags=_no_window_flags(),
            )
            return proc.returncode == 0 and "TTL=" in (proc.stdout or "").upper()
        except Exception:
            return False
    else:
        try:
            proc = subprocess.run(
                ["ping", "-c", "1", "-W", str(timeout_seconds), host],
                capture_output=True, timeout=timeout_seconds + 2,
            )
            return proc.returncode == 0
        except Exception:
            return False
