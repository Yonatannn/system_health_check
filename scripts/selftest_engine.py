"""Headless self-test for the read-only check engine.

Runs anywhere (mock adapters off-Windows). Proves the engine turns a manifest
frame + on-disk files into a correct READY / NOT READY report, including the
newline-robust content check.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.models import OverallStatus, CheckStatus
from app.bundle import builder
from app.bundle.manifest import FrameDef, InterfaceEntry, ComponentEntry
from app.engine.checks import run_frame_check
from app.system.netquery import AdapterInfo

_failures: list[str] = []


def check(label: str, condition: bool) -> None:
    print(f"  [{'PASS' if condition else 'FAIL'}] {label}")
    if not condition:
        _failures.append(label)


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        src = work / "src"; src.mkdir()
        (src / "joystick.xml").write_bytes(b"<joystick>\n  <axis>1</axis>\n</joystick>\n")

        # Build a one-frame bundle.
        bundle = work / "bundle"
        m = builder.new_manifest()
        frame = FrameDef(id="copter", display_name="Copter")
        frame.interfaces.append(InterfaceEntry(
            id="autopilot_link", display_name="Autopilot Link",
            adapter_name="Ethernet 1", expected_ip="192.168.1.100", expected_prefix=24, required=True))
        # A component whose adapter is fine; we won't actually reach it, but it's optional.
        frame.components.append(ComponentEntry(name="Autopilot", ip="203.0.113.7",
                                               interface_id="autopilot_link", required=False))
        m.frames.append(frame)

        # The technician's real file lives here; point the entry's target at it.
        tech = work / "Mission Planner"; tech.mkdir()
        target = tech / "joystick.xml"
        # Note: Windows-style CRLF, while the baseline was authored with LF.
        target.write_bytes(b"<joystick>\r\n  <axis>1</axis>\r\n</joystick>\r\n")

        builder.add_file(m, bundle, "copter", src / "joystick.xml",
                         target_path=str(target), file_id="joystick",
                         display_name="Joystick XML")
        builder.save_bundle(m, bundle)

        adapters_ok = [AdapterInfo("Ethernet 1", 1, "AA-BB-CC-DD-EE-01", "Intel Ethernet", "Up",
                                   [("192.168.1.100", 24)])]
        adapters_bad_ip = [AdapterInfo("Ethernet 1", 1, "AA-BB-CC-DD-EE-01", "Intel Ethernet", "Up",
                                       [("192.168.1.55", 24)])]

        print("\n== Healthy machine ==")
        rep = run_frame_check(frame, bundle, adapters=adapters_ok)
        results = rep.all_results
        sha = next(r for r in results if r.id == "file_joystick_sha256")
        check("CRLF target file passes against LF baseline", sha.status == CheckStatus.PASS)
        check("interface IPv4 passes", any(r.id == "iface_autopilot_link_ipv4" and r.passed for r in results))
        check("overall not NOT_READY (optional ping may warn/fail non-blocking)",
              rep.overall_status in (OverallStatus.READY, OverallStatus.READY_WITH_WARNINGS))

        print("\n== Wrong adapter IP ==")
        rep2 = run_frame_check(frame, bundle, adapters=adapters_bad_ip)
        results2 = rep2.all_results
        check("interface IPv4 fails", any(r.id == "iface_autopilot_link_ipv4" and r.failed for r in results2))
        check("optional component ping is SKIPPED (its interface failed)",
              any(r.id == "component_autopilot" and r.status == CheckStatus.SKIPPED for r in results2))
        check("overall is NOT_READY", rep2.overall_status == OverallStatus.NOT_READY)

        print("\n== Tampered target file ==")
        target.write_bytes(b"<joystick>\r\n  <axis>999</axis>\r\n</joystick>\r\n")
        rep3 = run_frame_check(frame, bundle, adapters=adapters_ok)
        sha3 = next(r for r in rep3.all_results if r.id == "file_joystick_sha256")
        check("modified content fails sha256", sha3.failed)
        check("overall is NOT_READY", rep3.overall_status == OverallStatus.NOT_READY)

    print()
    if _failures:
        print(f"FAILED ({len(_failures)}): " + ", ".join(_failures))
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
