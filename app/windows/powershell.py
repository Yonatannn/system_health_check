from __future__ import annotations
import subprocess
import sys
from dataclasses import dataclass
from typing import Optional

IS_WINDOWS = sys.platform == "win32"


@dataclass
class PSResult:
    stdout: str
    stderr: str
    exit_code: int
    timed_out: bool = False
    exception: Optional[str] = None

    @property
    def success(self) -> bool:
        return self.exit_code == 0 and not self.timed_out and self.exception is None


def run_ps(command: str, timeout: int = 30) -> PSResult:
    if not IS_WINDOWS:
        return PSResult(stdout="", stderr="Not running on Windows", exit_code=1)

    try:
        proc = subprocess.run(
            ["powershell", "-NonInteractive", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return PSResult(
            stdout=proc.stdout or "",
            stderr=proc.stderr or "",
            exit_code=proc.returncode,
        )
    except subprocess.TimeoutExpired:
        return PSResult(stdout="", stderr="Command timed out", exit_code=-1, timed_out=True)
    except Exception as e:
        return PSResult(stdout="", stderr=str(e), exit_code=-1, exception=str(e))


def ping_host(host: str, timeout_seconds: int = 5, source_ip: Optional[str] = None) -> bool:
    """Returns True if host is reachable. source_ip pins the outgoing source address."""
    if IS_WINDOWS:
        # Use native ping.exe (same as cmd). ping's -S flag binds the source
        # address at the routing layer. Note: Test-Connection's -Source is NOT
        # an equivalent — it designates a remote originating computer over WMI
        # and fails for local IPs, so it must not be used here.
        cmd = ["ping", "-n", "1", "-w", str(timeout_seconds * 1000)]
        if source_ip:
            cmd += ["-S", source_ip]
        cmd.append(host)
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout_seconds + 5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            # ping.exe can exit 0 even for "Destination host unreachable"
            # replies that come from a router, so require an actual echo reply.
            return proc.returncode == 0 and "TTL=" in (proc.stdout or "").upper()
        except subprocess.TimeoutExpired:
            return False
        except Exception:
            return False
    else:
        import subprocess as sp
        try:
            cmd = ["ping", "-c", "1", "-W", str(timeout_seconds)]
            if source_ip:
                cmd += ["-I", source_ip]
            cmd.append(host)
            r = sp.run(cmd, capture_output=True, timeout=timeout_seconds + 2)
            return r.returncode == 0
        except Exception:
            return False
