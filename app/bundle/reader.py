"""Technician-side bundle loading, integrity verification, and import.

Two responsibilities, both strictly safe for a critical machine:

  * verify_bundle  — confirm a bundle is internally consistent: every baseline
                     it references is present and its bytes still hash to the
                     value recorded in the manifest. This catches a corrupted
                     transfer or a hand-edited bundle.

  * import_bundle  — take a ``.gsbundle`` the developer handed over (on a USB
                     stick, a network copy, whatever) and install it into the
                     technician app's *own* data directory.

IMPORTANT — what this never does:
  * It never writes anywhere except the app's own bundle store directory.
  * It never touches Mission Planner files, OS network settings, drivers, the
    registry, or anything else on the machine. Importing a bundle only updates
    what the tool compares *against*; the health check itself is read-only.
"""
from __future__ import annotations

import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from app.core.hashing import hash_file
from app.bundle.manifest import BundleManifest, load_manifest, manifest_path


@dataclass
class BundleVerification:
    ok: bool
    manifest: Optional[BundleManifest] = None
    problems: list[str] = field(default_factory=list)

    @property
    def summary(self) -> str:
        if self.ok:
            return "Bundle is valid."
        return "Bundle is invalid:\n  - " + "\n  - ".join(self.problems)


def verify_bundle(bundle_dir: Path) -> BundleVerification:
    """Verify a bundle directory is structurally and cryptographically intact."""
    bundle_dir = Path(bundle_dir)
    if not manifest_path(bundle_dir).exists():
        return BundleVerification(ok=False, problems=["manifest.json not found"])

    try:
        manifest = load_manifest(bundle_dir)
    except Exception as e:
        return BundleVerification(ok=False, problems=[f"manifest.json could not be read: {e}"])

    if manifest is None:
        return BundleVerification(ok=False, problems=["manifest.json not found"])

    problems: list[str] = []
    for frame in manifest.frames:
        for entry in frame.files:
            baseline = bundle_dir / entry.baseline_file
            if not baseline.exists():
                problems.append(
                    f"[{frame.id}] '{entry.display_name}': baseline file missing "
                    f"({entry.baseline_file})"
                )
                continue
            if entry.sha256:
                actual = hash_file(baseline, entry.hash_mode)
                if actual != entry.sha256:
                    problems.append(
                        f"[{frame.id}] '{entry.display_name}': shipped baseline does not "
                        f"match its recorded SHA256 (bundle may be corrupted or edited)"
                    )

    return BundleVerification(ok=not problems, manifest=manifest, problems=problems)


@dataclass
class ImportResult:
    ok: bool
    installed_dir: Optional[Path] = None
    manifest: Optional[BundleManifest] = None
    error: Optional[str] = None


def _safe_extract(zip_path: Path, dest: Path) -> None:
    """Extract a zip, refusing any entry that would escape ``dest`` (zip slip)."""
    dest = dest.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.namelist():
            target = (dest / member).resolve()
            if not (target == dest or dest in target.parents):
                raise ValueError(f"Unsafe path in bundle archive: {member}")
        zf.extractall(dest)


def import_bundle(gsbundle_path: Path, store_dir: Path) -> ImportResult:
    """Import a ``.gsbundle`` file into the app's bundle store, atomically.

    Sequence (the existing bundle is only replaced after the new one is fully
    verified, so a bad import never leaves the technician with no bundle):

      1. extract the archive into a temp dir (zip-slip guarded)
      2. verify it (structure + every baseline hash)
      3. atomically swap it into ``store_dir``
    """
    gsbundle_path = Path(gsbundle_path)
    store_dir = Path(store_dir)

    if not gsbundle_path.is_file():
        return ImportResult(ok=False, error=f"Bundle file not found: {gsbundle_path}")

    tmp_root = Path(tempfile.mkdtemp(prefix="gsbundle_import_"))
    try:
        extract_dir = tmp_root / "bundle"
        extract_dir.mkdir()
        try:
            _safe_extract(gsbundle_path, extract_dir)
        except (zipfile.BadZipFile, ValueError) as e:
            return ImportResult(ok=False, error=f"Not a valid bundle file: {e}")

        verification = verify_bundle(extract_dir)
        if not verification.ok:
            return ImportResult(ok=False, error=verification.summary)

        store_dir.parent.mkdir(parents=True, exist_ok=True)
        backup = store_dir.with_name(store_dir.name + ".previous")
        if backup.exists():
            shutil.rmtree(backup)
        if store_dir.exists():
            store_dir.rename(backup)
        try:
            shutil.copytree(extract_dir, store_dir)
        except Exception:
            # Roll back to the previous bundle if the install copy fails.
            if backup.exists() and not store_dir.exists():
                backup.rename(store_dir)
            raise
        if backup.exists():
            shutil.rmtree(backup)

        return ImportResult(
            ok=True,
            installed_dir=store_dir,
            manifest=verification.manifest,
        )
    except Exception as e:
        return ImportResult(ok=False, error=str(e))
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)
