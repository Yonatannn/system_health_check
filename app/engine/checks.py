"""The read-only health-check engine, driven entirely by the bundle manifest.

Given a FrameDef (one airframe's expectations) and the imported bundle
directory, it produces a PrecheckReport. Every check here only *reads* — it
enumerates adapters, pings devices, reads files and hashes them. Nothing is
ever written or reconfigured.

Order of checks matters for clarity: interfaces first (so a component ping can
be skipped when its adapter is misconfigured rather than reported as a
confusing second failure), then components, then files.
"""
from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

from app.core.models import CheckResult, CheckStatus, PrecheckReport
from app.core.result import (
    make_pass, make_fail, make_warning, make_skipped,
    group_by_category,
)
from app.core.hashing import hash_file
from app.bundle.manifest import FrameDef, InterfaceEntry, ComponentEntry, FileEntry
from app.system.netquery import AdapterInfo, list_adapters, ping

CAT_INTERFACES = "Network Interfaces"
CAT_COMPONENTS = "Network Components"
CAT_FILES = "Configuration Files"


# --------------------------------------------------------------------------- #
# Interfaces
# --------------------------------------------------------------------------- #

def _match_adapter(entry: InterfaceEntry, adapters: list[AdapterInfo]) -> Optional[AdapterInfo]:
    if entry.mac_address:
        want = entry.mac_address.upper().replace(":", "-")
        for a in adapters:
            if (a.mac or "").upper().replace(":", "-") == want:
                return a
    if entry.adapter_name:
        for a in adapters:
            if a.name.lower() == entry.adapter_name.lower():
                return a
    if entry.description_contains:
        needle = entry.description_contains.lower()
        for a in adapters:
            if needle in (a.description or "").lower():
                return a
    return None


def _prefix_to_mask(prefix: int) -> str:
    mask = (0xFFFFFFFF << (32 - prefix)) & 0xFFFFFFFF
    return ".".join(str((mask >> (8 * i)) & 0xFF) for i in reversed(range(4)))


def check_interface(entry: InterfaceEntry, adapters: list[AdapterInfo]) -> list[CheckResult]:
    results: list[CheckResult] = []
    adapter = _match_adapter(entry, adapters)

    if adapter is None:
        ident = (entry.adapter_name and f"adapter named '{entry.adapter_name}'") \
            or (entry.mac_address and f"adapter with MAC '{entry.mac_address}'") \
            or (entry.description_contains and f"adapter matching '{entry.description_contains}'") \
            or "the configured adapter"
        results.append(make_fail(
            id=f"iface_{entry.id}_exists", category=CAT_INTERFACES,
            title=f"{entry.display_name} — Not Found",
            details=(f"Could not find {ident}. If it is a USB adapter, unplug and re-plug it, "
                     "then re-run. To verify the name: Win+X → Device Manager → Network Adapters."),
            blocking=entry.required,
        ))
        return results

    results.append(make_pass(
        id=f"iface_{entry.id}_exists", category=CAT_INTERFACES,
        title=f"{entry.display_name} — Found", actual=adapter.name,
    ))

    if adapter.status.lower() == "up":
        results.append(make_pass(
            id=f"iface_{entry.id}_up", category=CAT_INTERFACES,
            title=f"{entry.display_name} — Enabled", actual="Up",
        ))
    else:
        results.append(make_fail(
            id=f"iface_{entry.id}_up", category=CAT_INTERFACES,
            title=f"{entry.display_name} — Not Connected",
            expected="Up", actual=adapter.status or "unknown",
            details=(f"Adapter '{adapter.name}' is not connected. Check the cable on both ends. "
                     f"To enable: Win+R → 'ncpa.cpl' → right-click '{adapter.name}' → Enable."),
            blocking=entry.required,
        ))

    if entry.expected_ip and entry.expected_prefix is not None:
        want = f"{entry.expected_ip}/{entry.expected_prefix}"
        have = ", ".join(f"{a}/{p}" for a, p in adapter.ipv4) or "no IPv4 assigned"
        matched = any(a == entry.expected_ip and int(p) == entry.expected_prefix for a, p in adapter.ipv4)
        if matched:
            results.append(make_pass(
                id=f"iface_{entry.id}_ipv4", category=CAT_INTERFACES,
                title=f"{entry.display_name} — IPv4 Correct", expected=want, actual=want,
            ))
        else:
            mask = _prefix_to_mask(entry.expected_prefix)
            results.append(make_fail(
                id=f"iface_{entry.id}_ipv4", category=CAT_INTERFACES,
                title=f"{entry.display_name} — Wrong IP Address",
                expected=want, actual=have,
                details=(f"Adapter '{adapter.name}' has the wrong IP. To fix: Win+R → 'ncpa.cpl' → "
                         f"right-click '{adapter.name}' → Properties → IPv4 → Properties → "
                         f"set IP {entry.expected_ip}, mask {mask}."),
                blocking=entry.required,
            ))

    return results


def check_interfaces(frame: FrameDef, adapters: list[AdapterInfo]) -> tuple[list[CheckResult], set[str]]:
    """Returns (results, set of interface ids that failed a blocking check)."""
    results: list[CheckResult] = []
    failed: set[str] = set()
    for entry in frame.interfaces:
        entry_results = check_interface(entry, adapters)
        results.extend(entry_results)
        if any(r.status == CheckStatus.FAIL and r.blocking for r in entry_results):
            failed.add(entry.id)
    return results, failed


# --------------------------------------------------------------------------- #
# Components (pings)
# --------------------------------------------------------------------------- #

def _component_id(comp: ComponentEntry) -> str:
    return f"component_{comp.name.lower().replace(' ', '_')}"


def check_components(frame: FrameDef, failed_iface_ids: set[str]) -> list[CheckResult]:
    if not frame.components:
        return []
    timeout = frame.ping_timeout_seconds
    results: list[Optional[CheckResult]] = [None] * len(frame.components)

    to_ping: list[tuple[int, ComponentEntry]] = []
    for i, comp in enumerate(frame.components):
        if comp.interface_id and comp.interface_id in failed_iface_ids:
            results[i] = make_skipped(
                id=_component_id(comp), category=CAT_COMPONENTS,
                title=f"{comp.name} — Skipped",
                details=(f"Ping to {comp.name} ({comp.ip}) skipped because its network adapter "
                         "does not have the correct IP. Fix the adapter first, then re-run."),
            )
        else:
            to_ping.append((i, comp))

    def _do(idx: int, comp: ComponentEntry) -> tuple[int, CheckResult]:
        if ping(comp.ip, timeout_seconds=timeout):
            return idx, make_pass(
                id=_component_id(comp), category=CAT_COMPONENTS,
                title=f"{comp.name} — Reachable", expected=comp.ip, actual=comp.ip,
            )
        detail = (f"No response from {comp.name} at {comp.ip}. "
                  "Check it is powered on and cabled, and that the adapter for this subnet has the right IP.")
        if not comp.required:
            detail += " This device is optional."
        return idx, make_fail(
            id=_component_id(comp), category=CAT_COMPONENTS,
            title=f"{comp.name} — Not Responding",
            expected=f"{comp.ip} reachable", actual="no response",
            details=detail, blocking=comp.required,
        )

    if to_ping:
        with ThreadPoolExecutor(max_workers=min(8, len(to_ping))) as ex:
            for idx, res in ex.map(lambda t: _do(*t), to_ping):
                results[idx] = res

    return [r for r in results if r is not None]


# --------------------------------------------------------------------------- #
# Files
# --------------------------------------------------------------------------- #

def check_file(entry: FileEntry, bundle_dir: Path) -> list[CheckResult]:
    results: list[CheckResult] = []
    target = Path(os.path.expandvars(entry.target_path))

    if not target.exists():
        results.append(make_fail(
            id=f"file_{entry.id}_exists", category=CAT_FILES,
            title=f"{entry.display_name} — File Missing",
            expected=str(target), actual="file not found",
            details=f"The file does not exist at the expected path: {target}",
            blocking=entry.required,
        ))
        return results

    results.append(make_pass(
        id=f"file_{entry.id}_exists", category=CAT_FILES,
        title=f"{entry.display_name} — Exists", actual=str(target),
    ))

    if entry.type == "xml":
        try:
            ET.parse(str(target))
            results.append(make_pass(
                id=f"file_{entry.id}_xml", category=CAT_FILES,
                title=f"{entry.display_name} — XML Valid",
            ))
        except Exception as e:
            results.append(make_fail(
                id=f"file_{entry.id}_xml", category=CAT_FILES,
                title=f"{entry.display_name} — XML Corrupted",
                details=f"The file at {target} is not valid XML. Parse error: {e}",
                blocking=entry.required,
            ))

    if not entry.sha256:
        results.append(make_warning(
            id=f"file_{entry.id}_sha256", category=CAT_FILES,
            title=f"{entry.display_name} — No Baseline Hash",
            details="The bundle has no recorded SHA256 for this file, so its content can't be verified.",
        ))
        return results

    actual = hash_file(target, entry.hash_mode)
    if actual == entry.sha256:
        results.append(make_pass(
            id=f"file_{entry.id}_sha256", category=CAT_FILES,
            title=f"{entry.display_name} — Content Verified",
        ))
    else:
        results.append(make_fail(
            id=f"file_{entry.id}_sha256", category=CAT_FILES,
            title=f"{entry.display_name} — Wrong Version",
            expected=entry.sha256[:16] + "…", actual=actual[:16] + "…",
            details=(f"The file at {target} does not match the approved version — it may have been "
                     "changed manually or belong to a different profile."),
            blocking=entry.required,
        ))
    return results


def check_files(frame: FrameDef, bundle_dir: Path) -> list[CheckResult]:
    return [r for entry in frame.files for r in check_file(entry, bundle_dir)]


# --------------------------------------------------------------------------- #
# Runner
# --------------------------------------------------------------------------- #

def run_frame_check(
    frame: FrameDef,
    bundle_dir: Path,
    adapters: Optional[list[AdapterInfo]] = None,
) -> PrecheckReport:
    if adapters is None:
        adapters = list_adapters()

    iface_results, failed_iface_ids = check_interfaces(frame, adapters)
    comp_results = check_components(frame, failed_iface_ids)
    file_results = check_files(frame, bundle_dir)

    all_results = iface_results + comp_results + file_results
    return PrecheckReport(
        profile_id=frame.id,
        profile_name=frame.display_name,
        categories=group_by_category(all_results),
    )
