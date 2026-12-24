"""Offline all-or-A verdict. Actual atomic pipeline publication belongs to C03."""
from hashlib import sha256
import re
import patch

LIBRARY = {i: lib + ".metal" for i, lib in enumerate(patch._LIBS, 1)}
STATE = {"ios": ("ok", "ok", "ok", "ok", "fallback_unused"),
         "macos": ("ok", "ok", "ok", "not_applicable", "not_applicable")}


reference = patch.reference


def inspect_group(folder, expected):
    try:
        root = patch.real(folder)
        if not root.is_dir() or not isinstance(expected, dict):
            return ["group_missing"]
        if set(expected) != set(LIBRARY.values()) or set(p.name for p in root.iterdir()) != set(expected):
            return ["group_members"]
        return [name for name, digest in expected.items()
                if not patch.real(root/name).is_file() or sha256((root/name).read_bytes()).hexdigest() != digest]
    except (ValueError, OSError, TypeError):
        return ["group_missing_or_linked"]


def decide(requested, expected, observed, *, required_id, epoch, platform, variant, mode, expected_seal=None, source_failures=None):
    """expected must come from the signed-off offline build manifest, never from the device."""
    failures = list(source_failures) if type(source_failures) in (list, tuple) else ["sources_not_checked"]
    if not isinstance(observed, dict):
        observed = {}
    if not isinstance(expected, dict):
        expected = {}
    if requested != "F2" or observed.get("actual") != requested or observed.get("requested") != requested:
        failures.append("arm")
    states = STATE.get(platform, ()) if type(platform) is str else ()
    if not states or observed.get("platform") != platform:
        failures.append("platform")
    if (variant not in ("probe", "strict", "power") or mode not in ("on", "split")
            or observed.get("variant") != variant or observed.get("mode") != mode):
        failures.append("build")
    else:
        try:
            if expected != reference(variant, mode):
                failures.append("build_digest")
        except (OSError, ValueError, KeyError):
            failures.append("manifest")
    if type(epoch) is not int or epoch <= 0 or type(observed.get("epoch")) is not int or observed.get("epoch") != epoch:
        failures.append("epoch")
    if (type(required_id) is not int or not 1 <= required_id <= len(states) or states[required_id-1] != "ok"
            or type(observed.get("lib_id")) is not int or observed.get("lib_id") != required_id
            or observed.get("active_sha256") != expected.get(LIBRARY[required_id])):
        failures.append("active")
    if (observed.get("fallback") != "none" or observed.get("partial") != ""
            or type(expected_seal) is not str or not re.fullmatch("[0-9a-f]{16}", expected_seal)
            or observed.get("seal") != expected_seal):
        failures.append("selection")
    libs = observed.get("libs")
    if not isinstance(libs, dict) or set(libs) != set(LIBRARY.values()):
        failures.append("members")
        libs = {}
    if set(expected) != set(LIBRARY.values()):
        failures.append("reference")
    for i, name in LIBRARY.items():
        row = libs.get(name)
        loaded = bool(states and states[i-1] == "ok")
        if (not isinstance(row, dict) or not states or row.get("compiled") != states[i-1]
                or row.get("arm") != requested or row.get("variant") != variant or row.get("mode") != mode
                or type(row.get("epoch")) is not int or row.get("epoch") != epoch
                or type(row.get("id")) is not int or row.get("id") != i
                or not isinstance(expected.get(name), str) or not re.fullmatch("[0-9a-f]{64}", expected[name])
                or row.get("source_sha256") != expected.get(name)
                or row.get("loaded") is not loaded or row.get("note") != ""
                or row.get("origin") != (requested if loaded else "-")
                or row.get("sha256") != (expected.get(name) if loaded else "")):
            failures.append(name)
    return {"requested": requested, "reported": observed.get("actual"),
            "publish": "A" if failures else requested, "group_failed": bool(failures),
            "invalidated_ids": list(LIBRARY) if failures else [],
            "valid_sample": not failures, "reasons": failures}
