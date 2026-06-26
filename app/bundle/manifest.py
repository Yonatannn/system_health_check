"""The bundle manifest — one JSON file that is the single source of truth.

A *bundle* is what the developer hands to the technician. On disk it is a
directory (or a ``.gsbundle`` zip of that directory) containing:

    manifest.json          <- everything described here
    baselines/<frame>/...  <- the actual approved files, exactly as shipped

The manifest describes, per frame (copter / plane / ...), three things:

  * files      — the file comparisons (the part the developer edits directly:
                 display name, the baseline shipped in the bundle, the target
                 path on the technician machine, and the expected SHA256).
  * interfaces — expected network adapters + static IPs (read-only checks).
  * components — devices to ping (read-only checks).

Only ``files`` carry a baseline + sha256. Interfaces and components are pure
read-only inspections, so they need no shipped artifact.

JSON (not YAML) is used deliberately: it is the format the developer UI reads
and writes, it has no ambiguous type coercion, and it keeps the whole bundle
definition in exactly one place.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

SCHEMA_VERSION = "2"


@dataclass
class FileEntry:
    """One file the technician's check will compare against a baseline."""
    id: str
    display_name: str
    # Path of the approved baseline *inside the bundle*, e.g.
    # "baselines/copter/joystick.xml". Relative, forward slashes.
    baseline_file: str
    # Where the file lives on the technician machine. May contain environment
    # variables like %USERPROFILE% and is editable by the developer.
    target_path: str
    sha256: str = ""
    # type drives optional extra validation (e.g. "xml" -> must be well-formed).
    type: str = "generic"
    # hash_mode is "text" (line-ending normalized) or "binary" (raw bytes).
    hash_mode: str = "text"
    # required=False turns a failure into a non-blocking WARNING.
    required: bool = True

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "FileEntry":
        return cls(
            id=d["id"],
            display_name=d.get("display_name", d["id"]),
            baseline_file=d["baseline_file"],
            target_path=d["target_path"],
            sha256=d.get("sha256", ""),
            type=d.get("type", "generic"),
            hash_mode=d.get("hash_mode", "text"),
            required=bool(d.get("required", True)),
        )


@dataclass
class InterfaceEntry:
    """Expected network adapter + static IPv4. Read-only check."""
    id: str
    display_name: str
    adapter_name: Optional[str] = None
    mac_address: Optional[str] = None
    description_contains: Optional[str] = None
    expected_ip: Optional[str] = None
    expected_prefix: Optional[int] = None
    required: bool = True

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "InterfaceEntry":
        return cls(
            id=d["id"],
            display_name=d.get("display_name", d["id"]),
            adapter_name=d.get("adapter_name"),
            mac_address=d.get("mac_address"),
            description_contains=d.get("description_contains"),
            expected_ip=d.get("expected_ip"),
            expected_prefix=(int(d["expected_prefix"]) if d.get("expected_prefix") is not None else None),
            required=bool(d.get("required", True)),
        )


@dataclass
class ComponentEntry:
    """A device to ping. Read-only check."""
    name: str
    ip: str
    interface_id: str = ""
    required: bool = True

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "ComponentEntry":
        return cls(
            name=d.get("name", "Unknown"),
            ip=d.get("ip", ""),
            interface_id=d.get("interface_id", d.get("interface", "")),
            required=bool(d.get("required", True)),
        )


@dataclass
class FrameDef:
    """Everything the technician checks for one airframe type."""
    id: str
    display_name: str
    description: str = ""
    ping_timeout_seconds: int = 5
    interfaces: list[InterfaceEntry] = field(default_factory=list)
    components: list[ComponentEntry] = field(default_factory=list)
    files: list[FileEntry] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "display_name": self.display_name,
            "description": self.description,
            "ping_timeout_seconds": self.ping_timeout_seconds,
            "interfaces": [i.to_dict() for i in self.interfaces],
            "components": [c.to_dict() for c in self.components],
            "files": [f.to_dict() for f in self.files],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "FrameDef":
        return cls(
            id=d["id"],
            display_name=d.get("display_name", d["id"]),
            description=d.get("description", ""),
            ping_timeout_seconds=int(d.get("ping_timeout_seconds", 5)),
            interfaces=[InterfaceEntry.from_dict(x) for x in d.get("interfaces", [])],
            components=[ComponentEntry.from_dict(x) for x in d.get("components", [])],
            files=[FileEntry.from_dict(x) for x in d.get("files", [])],
        )


@dataclass
class BundleManifest:
    name: str = "Ground Station Config Bundle"
    version: str = ""
    created_at: str = ""
    created_on_os: str = ""
    schema_version: str = SCHEMA_VERSION
    frames: list[FrameDef] = field(default_factory=list)

    def frame(self, frame_id: str) -> Optional[FrameDef]:
        for f in self.frames:
            if f.id == frame_id:
                return f
        return None

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "bundle": {
                "name": self.name,
                "version": self.version,
                "created_at": self.created_at,
                "created_on_os": self.created_on_os,
            },
            "frames": [f.to_dict() for f in self.frames],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "BundleManifest":
        bundle = d.get("bundle", {})
        return cls(
            name=bundle.get("name", "Ground Station Config Bundle"),
            version=bundle.get("version", ""),
            created_at=bundle.get("created_at", ""),
            created_on_os=bundle.get("created_on_os", ""),
            schema_version=str(d.get("schema_version", SCHEMA_VERSION)),
            frames=[FrameDef.from_dict(x) for x in d.get("frames", [])],
        )


def manifest_path(bundle_dir: Path) -> Path:
    return bundle_dir / "manifest.json"


def load_manifest(bundle_dir: Path) -> Optional[BundleManifest]:
    """Load manifest.json from a bundle directory. Returns None if absent."""
    path = manifest_path(bundle_dir)
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return BundleManifest.from_dict(data)


def save_manifest(bundle_dir: Path, manifest: BundleManifest) -> Path:
    """Write manifest.json (pretty-printed, stable key order) into a bundle dir."""
    bundle_dir.mkdir(parents=True, exist_ok=True)
    path = manifest_path(bundle_dir)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(manifest.to_dict(), f, indent=2, ensure_ascii=False, sort_keys=False)
        f.write("\n")
    return path
