"""Headless self-test for the bundle core.

Runs on any OS (no Qt, no Windows, no network). Proves the two properties that
matter most for this project:

  1. The cross-platform newline guarantee: a text baseline created on "Linux"
     (LF) matches a technician file that has Windows line endings (CRLF), and a
     binary file is NOT normalized (so genuine binary differences are caught).

  2. The full developer->technician round-trip: build a bundle, export it to a
     .gsbundle, import it into a fresh store, and verify integrity.

Usage:  python scripts/selftest_bundle.py
Exit code 0 = all checks passed.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

# Make the project root importable when run directly.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.hashing import hash_bytes, hash_file, HASH_MODE_TEXT, HASH_MODE_BINARY
from app.bundle.manifest import load_manifest
from app.bundle import builder
from app.bundle.reader import import_bundle, verify_bundle

_failures: list[str] = []


def check(label: str, condition: bool) -> None:
    status = "PASS" if condition else "FAIL"
    print(f"  [{status}] {label}")
    if not condition:
        _failures.append(label)


def test_newline_normalization() -> None:
    print("\n== Newline normalization ==")
    lf = b"<root>\n  <item>1</item>\n</root>\n"
    crlf = b"<root>\r\n  <item>1</item>\r\n</root>\r\n"
    cr = b"<root>\r  <item>1</item>\r</root>\r"

    check("text mode: LF == CRLF",
          hash_bytes(lf, HASH_MODE_TEXT) == hash_bytes(crlf, HASH_MODE_TEXT))
    check("text mode: LF == CR (old-Mac)",
          hash_bytes(lf, HASH_MODE_TEXT) == hash_bytes(cr, HASH_MODE_TEXT))
    check("binary mode: LF != CRLF (no normalization)",
          hash_bytes(lf, HASH_MODE_BINARY) != hash_bytes(crlf, HASH_MODE_BINARY))
    check("text mode: genuinely different content still differs",
          hash_bytes(lf, HASH_MODE_TEXT) != hash_bytes(b"<root></root>\n", HASH_MODE_TEXT))


def test_roundtrip(workdir: Path) -> None:
    print("\n== Build -> export -> import -> verify ==")

    # Developer's source files (as if authored on Linux, LF endings).
    src = workdir / "src"
    src.mkdir()
    (src / "joystick.xml").write_bytes(b"<joystick>\n  <axis>1</axis>\n</joystick>\n")
    (src / "firmware.bin").write_bytes(bytes(range(256)))

    # Build the bundle.
    bundle_dir = workdir / "work_bundle"
    manifest = builder.new_manifest()
    builder.add_file(
        manifest, bundle_dir, "copter",
        source_path=src / "joystick.xml",
        target_path="%USERPROFILE%/Documents/Mission Planner/joystick.xml",
        file_id="joystick", display_name="Joystick XML",
    )
    builder.add_file(
        manifest, bundle_dir, "copter",
        source_path=src / "firmware.bin",
        target_path="C:/Arc/firmware.bin",
        file_id="firmware", display_name="Firmware blob",
    )
    builder.save_bundle(manifest, bundle_dir)

    joystick_entry = manifest.frame("copter").files[0]
    firmware_entry = manifest.frame("copter").files[1]
    check("joystick auto-detected as text mode", joystick_entry.hash_mode == HASH_MODE_TEXT)
    check("firmware auto-detected as binary mode", firmware_entry.hash_mode == HASH_MODE_BINARY)

    # Export to a single .gsbundle.
    gsbundle = builder.export_bundle(bundle_dir, workdir / "handoff")
    check("exported .gsbundle exists", gsbundle.exists() and gsbundle.suffix == ".gsbundle")

    # Import into a fresh technician store.
    store = workdir / "store" / "bundle"
    result = import_bundle(gsbundle, store)
    check("import succeeded", result.ok)
    check("manifest.json installed", (store / "manifest.json").exists())

    # Verify the installed bundle.
    v = verify_bundle(store)
    check("installed bundle verifies", v.ok)

    # The core promise: a technician file with Windows CRLF endings still
    # matches the LF baseline hash recorded by the developer.
    tech_file = workdir / "tech_joystick.xml"
    tech_file.write_bytes(b"<joystick>\r\n  <axis>1</axis>\r\n</joystick>\r\n")
    installed = load_manifest(store)
    entry = installed.frame("copter").files[0]
    actual = hash_file(tech_file, entry.hash_mode)
    check("CRLF technician file matches LF baseline sha256", actual == entry.sha256)

    # A corrupted bundle is rejected.
    (store / firmware_entry.baseline_file).write_bytes(b"tampered")
    v2 = verify_bundle(store)
    check("tampered baseline is detected", not v2.ok)


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        test_newline_normalization()
        test_roundtrip(workdir)

    print()
    if _failures:
        print(f"FAILED ({len(_failures)}): " + ", ".join(_failures))
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
