"""Developer-side bundle authoring.

This is the logic behind the developer app: drop in the real config files, the
tool copies them into the bundle and computes their SHA256, you map each one to
the target path the technician machine should have it at, and you export a
single ``.gsbundle`` file to hand off.

Pure file/data operations — no GUI, no network, no OS-settings changes — so it
runs and is testable on any platform (the developer may well be on Ubuntu).
"""
from __future__ import annotations

import os
import platform
import shutil
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.core.hashing import hash_file, default_hash_mode
from app.bundle.manifest import (
    BundleManifest, FrameDef, FileEntry, save_manifest, load_manifest, manifest_path,
)

BUNDLE_SUFFIX = ".gsbundle"
_TEXT_VALIDATION_TYPES = {"xml", "json", "ini", "generic"}


def new_manifest(name: str = "Ground Station Config Bundle") -> BundleManifest:
    return BundleManifest(name=name)


def _ensure_frame(manifest: BundleManifest, frame_id: str, display_name: str = "") -> FrameDef:
    frame = manifest.frame(frame_id)
    if frame is None:
        frame = FrameDef(id=frame_id, display_name=display_name or frame_id.title())
        manifest.frames.append(frame)
    return frame


def _baseline_rel_path(frame_id: str, file_id: str, filename: str) -> str:
    # Per-id subfolder prevents collisions when two entries ship a same-named file.
    return f"baselines/{frame_id}/{file_id}/{filename}"


def add_file(
    manifest: BundleManifest,
    bundle_dir: Path,
    frame_id: str,
    source_path: Path,
    target_path: str,
    file_id: Optional[str] = None,
    display_name: Optional[str] = None,
    hash_mode: Optional[str] = None,
    file_type: Optional[str] = None,
    required: bool = True,
) -> FileEntry:
    """Copy a real file into the bundle, hash it, and register the comparison.

    If an entry with the same id already exists in the frame, it is replaced
    (re-uploading an updated file refreshes its baseline and hash).
    """
    source_path = Path(source_path)
    if not source_path.is_file():
        raise FileNotFoundError(f"Source file not found: {source_path}")

    filename = source_path.name
    fid = file_id or Path(filename).stem
    mode = hash_mode or default_hash_mode(filename)
    ftype = file_type or (Path(filename).suffix.lower().lstrip(".") or "generic")

    rel = _baseline_rel_path(frame_id, fid, filename)
    dest = bundle_dir / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source_path, dest)

    sha = hash_file(dest, mode)

    entry = FileEntry(
        id=fid,
        display_name=display_name or filename,
        baseline_file=rel,
        target_path=target_path,
        sha256=sha,
        type=ftype,
        hash_mode=mode,
        required=required,
    )

    frame = _ensure_frame(manifest, frame_id)
    # Replace existing entry with same id, else append.
    for i, existing in enumerate(frame.files):
        if existing.id == fid:
            # Remove the old baseline if it lived at a different path.
            old = bundle_dir / existing.baseline_file
            if existing.baseline_file != rel and old.exists():
                old.unlink()
            frame.files[i] = entry
            break
    else:
        frame.files.append(entry)

    return entry


def remove_file(manifest: BundleManifest, bundle_dir: Path, frame_id: str, file_id: str) -> bool:
    """Remove a file comparison and its shipped baseline from the bundle."""
    frame = manifest.frame(frame_id)
    if frame is None:
        return False
    for i, entry in enumerate(frame.files):
        if entry.id == file_id:
            baseline = bundle_dir / entry.baseline_file
            if baseline.exists():
                baseline.unlink()
            del frame.files[i]
            return True
    return False


def rehash_file(manifest: BundleManifest, bundle_dir: Path, frame_id: str, file_id: str) -> Optional[str]:
    """Recompute the SHA256 for an entry from its shipped baseline.

    Use after the developer changes hash_mode (text<->binary) so the stored hash
    stays consistent with the baseline that ships in the bundle.
    """
    frame = manifest.frame(frame_id)
    if frame is None:
        return None
    for entry in frame.files:
        if entry.id == file_id:
            baseline = bundle_dir / entry.baseline_file
            if not baseline.exists():
                return None
            entry.sha256 = hash_file(baseline, entry.hash_mode)
            return entry.sha256
    return None


def finalize_version(manifest: BundleManifest) -> None:
    """Stamp version / timestamp / build OS just before saving or exporting."""
    now = datetime.now()
    manifest.version = now.strftime("%Y.%m.%d-%H%M")
    manifest.created_at = now.isoformat(timespec="seconds")
    manifest.created_on_os = platform.system() or "unknown"


def save_bundle(manifest: BundleManifest, bundle_dir: Path) -> Path:
    """Persist manifest.json into the working bundle directory."""
    finalize_version(manifest)
    return save_manifest(bundle_dir, manifest)


def export_bundle(bundle_dir: Path, dest: Path) -> Path:
    """Zip a bundle directory into a single ``.gsbundle`` file for hand-off.

    Files are stored in sorted order with normalized arcnames so the same
    bundle content always produces a comparable archive.
    """
    bundle_dir = Path(bundle_dir)
    if not manifest_path(bundle_dir).exists():
        raise FileNotFoundError("manifest.json not found — nothing to export")

    dest = Path(dest)
    if dest.suffix != BUNDLE_SUFFIX:
        dest = dest.with_suffix(BUNDLE_SUFFIX)
    dest.parent.mkdir(parents=True, exist_ok=True)

    files = sorted(p for p in bundle_dir.rglob("*") if p.is_file())
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            zf.write(p, arcname=p.relative_to(bundle_dir).as_posix())
    return dest
