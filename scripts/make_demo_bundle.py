"""Build a demo bundle and import it, so the technician app has something to show.

On macOS/Linux the engine uses mock adapters (Ethernet 1 @ 192.168.1.100/24,
Ethernet 2 @ 192.168.2.100/24). This demo defines frames whose interface
expectations match those mocks and whose files point at demo files it writes
locally, so a Run Check produces a realistic, mostly-green result on your Mac.

Run via:  make demo-bundle    (then: make run-tech)
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.appstore import app_home, bundle_store_dir
from app.bundle import builder
from app.bundle.manifest import FrameDef, InterfaceEntry, ComponentEntry
from app.bundle.reader import import_bundle


def _frame(frame_id: str, name: str, eth2_ip: str) -> FrameDef:
    f = FrameDef(id=frame_id, display_name=name,
                 description=f"Demo {name} frame (mock adapters).")
    f.interfaces.append(InterfaceEntry(
        id="autopilot_link", display_name="Autopilot Link (Ethernet 1)",
        adapter_name="Ethernet 1", expected_ip="192.168.1.100", expected_prefix=24, required=True))
    f.interfaces.append(InterfaceEntry(
        id="payload_link", display_name="Payload Link (Ethernet 2)",
        adapter_name="Ethernet 2", expected_ip=eth2_ip, expected_prefix=24, required=True))
    # Optional component (won't be reachable on your Mac, shown as a non-blocking row).
    f.components.append(ComponentEntry(name="Autopilot", ip="192.168.1.1",
                                       interface_id="autopilot_link", required=False))
    return f


def main() -> int:
    # Demo target files live under the app home so they survive between runs and
    # match the baselines we ship in the bundle (=> file checks pass).
    demo_targets = app_home() / "demo_targets"
    demo_targets.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "src"
        src.mkdir()
        work_bundle = Path(tmp) / "bundle"

        manifest = builder.new_manifest(name="Demo Config Bundle")
        manifest.frames.append(_frame("copter", "Copter", eth2_ip="192.168.2.100"))
        manifest.frames.append(_frame("plane", "Plane", eth2_ip="192.168.2.100"))

        for frame_id in ("copter", "plane"):
            joystick = src / f"{frame_id}_joystick.xml"
            joystick.write_bytes(
                f"<joystick frame='{frame_id}'>\n  <axis id='roll'/>\n</joystick>\n".encode())
            # Write the matching target file so the check passes on this machine.
            target = demo_targets / f"{frame_id}_joystick.xml"
            target.write_bytes(joystick.read_bytes())

            builder.add_file(
                manifest, work_bundle, frame_id, joystick,
                target_path=str(target), file_id="joystick",
                display_name="Joystick Configuration (joystick.xml)")

        builder.save_bundle(manifest, work_bundle)
        gsbundle = builder.export_bundle(work_bundle, Path(tmp) / "demo")
        result = import_bundle(gsbundle, bundle_store_dir())

    if not result.ok:
        print(f"FAILED to import demo bundle: {result.error}")
        return 1

    print("Demo bundle imported into:", bundle_store_dir())
    print("Frames:", ", ".join(f.display_name for f in result.manifest.frames))
    print("\nNow run:  make run-tech")
    return 0


if __name__ == "__main__":
    sys.exit(main())
