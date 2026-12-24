"""Offline contract for C03's all-or-A publication. No active library switch here."""
from hashlib import sha256
import re
from pathlib import Path
import patch

LIBRARY = {i: lib + ".metal" for i, lib in enumerate(patch._LIBS, 1)}


def inspect_group(folder, expected):
    """Compare a five-source group to the pinned candidate fingerprints."""
    root = Path(folder)
    if root.is_symlink() or not root.is_dir():
        return ["group_missing_or_linked"]
    if set(expected) != set(LIBRARY.values()) or set(p.name for p in root.iterdir()) != set(expected):
        return ["group_members"]
    return [name for name, digest in expected.items()
            if (root/name).is_symlink() or not (root/name).is_file()
            or sha256((root/name).read_bytes()).hexdigest() != digest]


def decide(requested, expected, observed, *, required_id, epoch, source_failures=None):
    """Fail closed. Never claim fallback has run until a fresh A readback."""
    failures = (["sources_not_checked"] if source_failures is None else list(source_failures))
    if not isinstance(observed,dict):
        observed = {}
    if not isinstance(expected,dict):
        expected = {}
    if requested not in patch._SLOTS or observed.get("actual") != requested:
        failures.append("arm")
    if not epoch or observed.get("epoch") != epoch or type(observed.get("epoch")) != type(epoch):
        failures.append("snapshot")
    if (type(required_id) is not int or required_id not in LIBRARY
            or type(observed.get("lib_id")) is not int or observed.get("lib_id") != required_id):
        failures.append("active_id")
    if observed.get("requested") != requested or observed.get("fallback") != "none":
        failures.append("selection")
    libs = observed.get("libs")
    if not isinstance(libs, dict) or set(libs) != set(LIBRARY.values()):
        failures.append("members")
        libs = {}
    if set(expected) != set(LIBRARY.values()):
        failures.append("reference")
    for i, name in LIBRARY.items():
        row = libs.get(name)
        if (not isinstance(row, dict) or row.get("compiled") is not True or row.get("arm") != requested
                or row.get("epoch") != epoch or type(row.get("epoch")) != type(epoch)
                or type(row.get("id")) is not int or row.get("id") != i
                or not isinstance(expected.get(name),str) or not re.fullmatch("[0-9a-f]{64}",expected[name])
                or not expected.get(name) or row.get("sha256") != expected.get(name)):
            failures.append(name)
    if type(required_id) is not int or observed.get("active_sha256") != expected.get(LIBRARY.get(required_id)):
        failures.append("active_sha256")
    return {"requested": requested, "reported": observed.get("actual"),
            "publish": "A" if failures else requested, "group_failed": bool(failures),
            "invalidated_ids": list(LIBRARY) if failures else [],
            "valid_sample": not failures, "reasons": failures}
