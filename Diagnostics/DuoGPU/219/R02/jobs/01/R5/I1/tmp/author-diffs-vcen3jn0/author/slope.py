#!/usr/bin/env python3
"""Offline, per-run diagnostics. Reads completed exports, writes JSON to stdout."""
import argparse
import csv
import hashlib
import io
import json
import math
import re
from pathlib import Path
from statistics import median
from itertools import combinations

N = 262144
MEMORY = ("contiguous", "scattered", "texlin", "texrand")
RT_SHA = "1fcbc5edfc0687d00037e55df8a1db4f0c6ba343b37ef73f2c70fa12097cb7be"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def finite(value):
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def close(a, b):
    return finite(a) and finite(b) and math.isclose(a, b, abs_tol=1e-9)


def load(path, *, drift_v4=False):
    raw = {name: (path / name).read_bytes() for name in ("checks.json", "device.json", "meter.csv")}
    c = json.loads(raw["checks.json"])
    d = json.loads(raw["device.json"])
    rows = list(csv.DictReader(io.StringIO(raw["meter.csv"].decode()), strict=True))
    keys = ("schema", "build", "run", "status", "mode", "library_sha256", "cancelled")
    require(all(c[k] == d[k] for k in keys) and c["schema"] == 1, "mixed identity")
    require(len(rows) == len(c["tests"]), "CSV length mismatch")
    for row, test in zip(rows, c["tests"]):
        for k, v in row.items():
            expected = c[k] if k in ("run", "mode", "cancelled") else test[k]
            if k.endswith("_ms") and expected is not None:
                require(close(float(v), expected), "CSV time mismatch")
            else:
                text = "" if expected is None else str(expected)
                require(v == (text.lower() if type(expected) is bool else text), "CSV mismatch " + k)
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in raw.items()}
    result = analyse(c, d, hashes)
    if drift_v4:
        diagnose_v4(result, timeline(c, c["status"] == "passed"))
    return result


def same_time(a, b):
    return (a is None and b is None) or (finite(a) and finite(b) and math.isclose(a, b, abs_tol=2e-6))


def heat_changed(row, base):
    levels = row["thermal0"], row["thermal1"]
    require(all(type(x) is int and 0 <= x <= 3 for x in levels), "missing or invalid thermal state")
    return any(x != base for x in levels)


def timeline(c, ok):
    """Merge only for audit. Neither original sample array is altered."""
    modern = c.get("drift_version") == 3
    require(modern or int(c["build"]) < 221, "missing v3 diagnostics")
    if modern:
        require("dvfs_guard" in c and "settle_samples" in c, "missing guard fields")
    guard = c.get("dvfs_guard", False)
    extras = c.get("settle_samples", [])
    require(isinstance(guard, bool) and isinstance(extras, list), "bad guard fields")
    require(not guard or (modern and c["mode"] in ("quick", "full") and not c["recovery_requested"]),
            "invalid guard mode")
    require(guard or not extras, "unexpected settle samples")
    items = [dict(s) for s in c["samples"] + extras]
    require(all(s["role"] != "dvfs_settle" for s in c["samples"]), "guard mixed into core plan")
    require(all(s["role"] == "dvfs_settle" and s["test"] == "writes" and s["n"] == N
                and s["valid"] is False for s in extras), "bad guard probe")
    if modern:
        require(all(type(s["command"]) is int and 0 < s["command"] <= c["submitted"] for s in items),
                "invalid command number")
        for rows in (extras, c["samples"]):
            require(all(x["command"] < y["command"] for x, y in zip(rows, rows[1:])), "out of order")
        items.sort(key=lambda s: s["command"])
        require(len({s["command"] for s in items}) == len(items), "duplicate command")
        if ok:
            first = 3 if c["mode"] == "full" else 2
            require([s["command"] for s in items] == list(range(first, c["submitted"] + 1)),
                    "missing command after BLAS")
    else:
        require("drift_version" not in c and "settle_samples" not in c
                and all("command" not in s for s in items), "unrecognized drift version")
    if ok:
        require(items and items[0]["role"] == "reference_warmup"
                and sum(s["role"] == "reference_warmup" for s in items) == 1, "missing reference")
    last = None
    for i, s in enumerate(items):
        start, end = s.get("gpu_start"), s.get("gpu_end")
        timed = finite(start) and start > 0 and finite(end) and end >= start and finite(s.get("gpu_ms"))
        gap = None
        if timed:
            if ok:
                require(same_time(s["gpu_ms"], (end - start) * 1000), "inconsistent GPU span")
            if last is not None and start >= last and (not modern or items[i - 1]["command"] + 1 == s["command"]):
                gap = (start - last) * 1000
        if modern:
            require(same_time(gap, s["gpu_gap_ms"]), "bad gap")
            if ok:
                require(timed or s["test"] == "empty", "missing stamps")
        last = end if timed else None
        s["_gap"] = gap
    return items


def validate_guard(row, group, modern, enabled):
    probes = [s for s in group if s["role"] == "dvfs_settle"]
    if not modern:
        return
    trigger = row["settle_trigger_ms"]
    cpu = row["post_warmup_cpu_ms"]
    require(finite(cpu) if enabled else cpu is None, "spurious or missing CPU guard observation")
    candidate = max(cpu, group[0]["_gap"] or 0) if enabled else 0
    require(same_time(trigger, candidate if candidate > 5 else None), "wrong settle trigger")
    require((not probes and trigger is None and row["pstate_unsettled"] is False)
            or (2 <= len(probes) <= 4 and finite(trigger) and trigger > 5), "bad guard bounds")
    require([s["ordinal"] for s in probes] == list(range(len(probes))), "bad guard ordinal")
    for i, (a, b) in enumerate(zip(probes, probes[1:]), 2):
        stable = (a["thermal0"] == a["thermal1"] == b["thermal0"] == b["thermal1"]
                  and a["gpu_ms"] > 0 and b["gpu_ms"] > 0
                  and abs(b["gpu_ms"] - a["gpu_ms"]) < .1 * a["gpu_ms"])
        if stable:
            require(i == len(probes) and row["pstate_unsettled"] is False, "late settle stop")
            break
    else:
        require(not probes or (len(probes) == 4 and row["pstate_unsettled"] is True), "short guard")


def bracket_gap(group, incomplete):
    if incomplete:
        return None
    start = next((i for i, v in enumerate(group) if (v["role"], v["ordinal"]) == ("before", 0)), None)
    end = next((i for i, v in enumerate(group) if (v["role"], v["ordinal"]) == ("after", 2)), None)
    if start is None or end is None or start >= end:
        return None
    inside = [v["_gap"] for v in group[start + 1:end + 1]]
    return max(inside) if all(finite(x) for x in inside) else None


def check_completion(c, items):
    require(type(c["submitted"]) is int and type(c["completed"]) is int
            and 0 <= c["completed"] <= c["submitted"]
            and isinstance(c["pre_submit"], bool) and isinstance(c["retirement_unknown"], bool)
            and c["pre_submit"] == (c["submitted"] == 0 and not c["retirement_unknown"]),
            "wrong pre-submit state")
    if c["submitted"] == 0 or c["retirement_unknown"]:
        require(c["status"] in ("cancelled", "failed") and not items and not c["tests"]
                and c["completed"] == c["valid"] == 0 and c["content_bound"] is False
                and c["metadata_stable"] is False and c["recovery_safe"] is False,
                "uncertified zero-submit run")
        if c["retirement_unknown"]:
            require(c["submitted"] == 0 and c["retired"] is False and c["status"] == "failed",
                    "lost ledger certified")
    grace = c["receipt_grace_commands"]
    require(isinstance(grace, list) and (not grace or (c["backgrounded"] is True
            and len(grace) == 1 and type(grace[0]) is int and 0 < grace[0] == c["submitted"]
            and c["recovery_safe"] is False)), "invalid suspension grace")
    if c["missing_callback"] is not None:
        require(c["status"] == "failed" and c["retired"] is False
                and c["recovery_safe"] is False and c["submitted"] == c["completed"] + 1
                and c["missing_callback"]["command"] == c["submitted"], "lost receipt certified")


def check_isolated(c):
    require(c.get("gap_version") == 2 and c.get("lean_host") is True
            and c["mode"] in ("quick", "full") and c["dvfs_guard"] is False
            and c["recovery_requested"] is False and type(c["deferred_verified"]) is bool,
            "invalid isolated mode")
    if not c["deferred_verified"]:
        require(c["status"] != "passed" and c["valid"] == 0 and c["recovery_safe"] is False
                and all(not t["valid"] for t in c["tests"] + c["samples"]), "uncertified samples")
        return
    audit = c["fixture_audit"]
    full = c["mode"] == "full"
    src = 1 << 22 if full else N
    sizes = [1 << 16, N, 1 << 22] if full else [N]
    words = src + sum(sizes)
    count = 9 if full else 5
    require(finite(c["deferred_verify_ms"]) and audit["schema"] == 1
            and audit["source_count"] == 1 and audit["source_words"] == src
            and audit["texture_words"] == sizes and audit["readers"] == (13 if full else 5)
            and audit["planned_input_bytes"] == words * 16 and audit["input_words_checked"] == words
            and audit["sealed_at"] == c["submitted"] == c["completed"] > 0
            and audit["alu_words_checked"] == N and audit["alu_outputs"] == count
            and audit["first_error"] is None and audit["errors"] == 0
            and finite(audit["max_abs"]) and audit["max_abs"] <= 1e-5, "unverified isolated input")
    alu = [s for s in c["samples"] if s["test"] == "alu"]
    require(len(alu) == count and all(s.get("oracle_checked") is True
            and s["max_abs"] == audit["max_abs"] for s in alu), "missing deferred ALU receipt")


def signature(hot, skipped, drift, before, after, gap, points, missing):
    if hot:
        return "thermal_tier"
    if skipped:
        return "incomplete"
    if not drift:
        return "none"
    if min(before, after) > 0 and max(before, after) / min(before, after) >= 1.8 and (gap or 0) > 5:
        return "dvfs_idle_step"
    direction = after - before
    if not missing and len(points) >= 3 and all((p[1] - q[1]) * direction >= 0
                                               for q, p in zip(points, points[1:])):
        trend = median((y - x) / (j - i) for (i, x), (j, y) in combinations(points, 2))
        if trend * direction > 0:
            return "subtier_power_ramp"
    return "unclassified"


def analyse(c, d, hashes):
    out = {k: c[k] for k in ("run", "build", "mode", "status", "valid", "drift", "submitted", "completed")}
    out.update(sha256=hashes, blocks=[], slopes=[], contrasts=[], live=c["resources"]["live"],
               use="diagnosis only", incomplete=False)
    ok = c["status"] == "passed"
    if ok:
        require(c["mode"] in ("quick", "full") and c["library_sha256"] == RT_SHA and d["rt"]
                and c["errors"] == 0 and not c["cancelled"] and not c["injected"]
                and c["submitted"] == c["completed"] > 0 and out["live"] == 0, "invalid passing run")
        if int(c["build"]) >= 220:
            require(c["retired"] and c["metadata_stable"] and c["recovery_safe"]
                    and c["seal_before"] == c["seal_after"] == d["app_libraries"]["seal"],
                    "uncertified snapshot")
    modern = c.get("drift_version") == 3
    items = timeline(c, ok)
    split = c.get("gap_version") == 2
    require("gap_version" not in c or (modern and split), "unknown gap version")
    require(not modern or split or not any(k in c for k in
            ("pre_submit", "receipt_grace_commands", "retirement_unknown")), "missing gap version")
    require(split or not any("bracket_max_gap_ms" in row for row in c["tests"]) or not modern,
            "mixed gap policy")
    out["gap_scope"] = "bracket"
    out["source_gap_policy"] = "bracket" if split else "legacy block"
    out["lean_host"] = c.get("lean_host",False)
    if any(k in c for k in ("lean_host","deferred_verified","deferred_verify_ms","fixture_audit")):
        check_isolated(c)
        out["deferred_verified"] = c["deferred_verified"]
        out["fixture_audit"] = c["fixture_audit"]
        out["use"] = "isolated experiment only"
    out["frequency"] = "unknown"
    if split:
        check_completion(c, items)
        out["pre_submit"] = c["pre_submit"]
        out["receipt_grace_commands"] = c["receipt_grace_commands"]
    if split and not c["submitted"]:
        lab, receipt = d["app_libraries"], c["recovery_seal"]
        require(receipt["seal_version"] == lab["seal_version"] == 2
                and receipt["content"] == lab["content"]
                and (lab["content"] == "" or re.fullmatch(r"[0-9a-f]{16}", lab["content"]))
                and receipt["seal"] == [c["seal_before"], c["seal_after"]]
                and c["seal_before"] == lab["seal"]
                and all(receipt[k] == c[k] for k in ("submitted","completed","retired","metadata_stable"))
                and receipt["live"] == c["resources"]["live"], "inconsistent zero-submit evidence")
    if modern and c["submitted"]:
        lab, receipt = d["app_libraries"], c["recovery_seal"]
        bound = bool(re.fullmatch(r"[0-9a-f]{16}", lab["content"]))
        require(receipt["seal_version"] == lab["seal_version"] == 2
                and receipt["content"] == lab["content"] and c["content_bound"] is bound
                and (not c["recovery_requested"] or bound)
                and receipt["seal"] == [c["seal_before"], c["seal_after"]], "unbound handoff")
        if ok:
            require(c["backgrounded"] is False and c["missing_callback"] is None
                    and c["metal_error"] is None and c["drift_incomplete"] is False,
                    "uncertified completion")
    samples = {}
    base = d["thermal0"]
    thermal_change = heat_changed(d, base)
    seen = []
    reasons = ["thermal:run"] if thermal_change else []
    for item in items:
        thermal_change |= heat_changed(item, base)
        key = (item["block"], item["block_n"])
        if item["role"] == "reference_warmup":
            if heat_changed(item, base):
                reasons.append("thermal:reference_warmup")
        else:
            if not seen or seen[-1] != key:
                seen.append(key)
            samples.setdefault(key, []).append(item)
    if ok:
        require(seen == [(t["test"], t["n"]) for t in c["tests"]], "reordered blocks")
    values = {}
    changed = thermal_change
    out["dvfs_guard"] = c.get("dvfs_guard", False)
    out["settle_count"] = len(c.get("settle_samples", []))
    out["drift_version"] = c.get("drift_version", "legacy")
    for row in c["tests"]:
        test, n = key = (row["test"], row["n"])
        require(key not in values, "duplicate block")
        group = samples.pop(key, [])
        pairs = []
        for role in ("before", "after"):
            controls = [s for s in group if s["role"] == role]
            complete = [s["ordinal"] for s in controls] == [0, 1, 2] and all(
                s["test"] == "writes" and s["n"] == N and s.get("errors") == 0
                and not s.get("cancelled") and finite(s["gpu_ms"]) for s in controls)
            m = median(s["gpu_ms"] for s in controls) if complete else None
            if complete:
                require(close(m, row["control_" + role + "_ms"]), "wrong reference median")
            pairs.append(m)
        a, b = pairs
        incomplete = None in pairs
        thermal = heat_changed(row, row["thermal0"]) or any(heat_changed(s, row["thermal0"]) for s in group)
        run_thermal = heat_changed(row, base) or any(heat_changed(s, base) for s in group)
        thermal_change |= run_thermal
        skipped = incomplete or row.get("control_skipped", False)
        drift = not skipped and abs(b - a) > max(.05, .20 * a)
        if run_thermal:
            reasons.append(f"thermal:run:{test}:{n}")
        if thermal:
            reasons.append(f"thermal:{test}:{n}")
        if drift:
            reasons.append(f"writes:{test}:{n}")
        changed |= run_thermal or thermal or drift
        out["incomplete"] |= incomplete
        gap = max((s["_gap"] for s in group if s["_gap"] is not None), default=None)
        duty = None
        if not incomplete and group and all(s["_gap"] is not None for s in group[1:]):
            span = group[-1]["gpu_end"] - group[0]["gpu_start"]
            if span > 0 and all(finite(s.get("gpu_ms")) for s in group):
                duty = sum(s["gpu_ms"] for s in group) / (span * 1000.)
                require(duty <= 1.0000001, "overlapping work")
                duty = min(duty, 1.)
        points = [(s["ordinal"], s["gpu_ms"]) for s in group if s["valid"]]
        pre_gap = group[0]["_gap"] if group and group[0]["role"] == "warmup" else None
        inner_gap = bracket_gap(group, incomplete)
        cls = signature(run_thermal or thermal, skipped, drift, a, b,
                        inner_gap, points, row["missed_timestamps"])
        previous = signature(run_thermal or thermal, skipped, drift, a, b,
                             gap, points, row["missed_timestamps"])
        if split and ok:
            require(same_time(row["pre_warmup_gap_ms"], pre_gap)
                    and same_time(row["bracket_max_gap_ms"], inner_gap), "wrong bracket timing")
        block = dict(test=test, n=n, before_ms=a, after_ms=b, thermal=thermal,
                     run_thermal_drift=run_thermal, drift_class=cls, gpu_duty=duty, max_gap_ms=gap,
                     pre_warmup_gap_ms=pre_gap, bracket_max_gap_ms=inner_gap,
                     legacy_gap_class=previous if not split else None,
                     settle_count=sum(s["role"] == "dvfs_settle" for s in group),
                     pstate_unsettled=row.get("pstate_unsettled"), writes_drift=drift,
                     incomplete=incomplete, recorded_drift=row["drift"])
        out["blocks"].append(block)
        values[key] = block
        if not ok:
            continue
        if modern:
            require(not skipped and not row["drift_incomplete"]
                    and row["thermal_drift"] is thermal and row["control_drift"] is drift
                    and row["run_thermal_drift"] == run_thermal and row["drift_class"] == (cls if split else previous)
                    and same_time(row["gpu_duty"], duty) and same_time(row["max_gap_ms"], gap),
                    "drift diagnostics mismatch")
        validate_guard(row, group, modern, out["dvfs_guard"])
        require(not incomplete and not row["errors"] and row["drift"] == (thermal or drift),
                "incomplete or inconsistent passing block")
        check = test.startswith("checkTrace")
        count = 2 if check else 16 if test == "repeatWrites" else 8 if c["mode"] == "full" else 4
        order = ([("warmup", 0)] + [("dvfs_settle", i) for i in range(block["settle_count"])]
                 + [("before", i) for i in range(3)]
                 + [("check" if check else "sample", i) for i in range(count)]
                 + [("after", i) for i in range(3)])
        require(order == [(s["role"], s["ordinal"]) for s in group], "wrong sample order")
        require(all(not s.get("errors") and not s.get("cancelled")
                    and ((s["test"], s["n"]) == key or s["role"] in ("before", "after", "dvfs_settle"))
                    and (not s["valid"] or s["role"] == "sample") for s in group), "bad sample")
        require(len(points) == row["valid"] and all(finite(ms) for _, ms in points), "bad times")
        if check:
            require(not points and row["checks"] == 2, "missing boundary checks")
            continue
        require(test == "empty" or len(points) == count, "missing measurements")
        if points:
            m = median(ms for _, ms in points)
            require(close(m, row["gpu_median_ms"]), "wrong sample median")
            block["median_ms"] = m
        if len(points) > 1:
            # Theil-Sen within a fixed workload. Keep real ordinal gaps.
            block["ms_per_ordinal"] = median((y1 - y0) / (x1 - x0)
                                              for (x0, y0), (x1, y1) in combinations(points, 2))
    out["incomplete"] |= not out["blocks"]
    out["thermal_changed_run"] = thermal_change
    out["legacy_thermal_omission"] = bool(not modern and thermal_change and not c["drift"])
    out["observed_drift"] = changed
    out["observed_reasons"] = reasons
    out["unsettled_blocks"] = sum(b["pstate_unsettled"] is True for b in out["blocks"])
    if not ok:
        out["use"] = "outcome only, no slope"
        return out
    if modern:
        require(reasons == c["drift_reasons"], "inconsistent drift reasons")
    require(not samples and c["valid"] == sum(t["valid"] for t in c["tests"])
            and (changed == c["drift"] or out["legacy_thermal_omission"]), "inconsistent run")
    if out["unsettled_blocks"]:
        out["use"] = "unsettled guard, independent repeat needed"
    if changed:
        out["use"] = "drift, independent repeat needed"
    full = c["mode"] == "full"
    sizes = [1, 4, 64] if full else [4]
    require(len(values) == (26 if full else 12), "bad workload count")
    def compare(lo, hi, units, delta, kind):
        left, right = values[lo], values[hi]
        diff = right["median_ms"] - left["median_ms"]
        out[kind].append(dict(lo=list(lo), hi=list(hi), delta_ms=diff, units=units,
                               value=diff / delta, signed_nonpositive=diff <= 0,
                               drift_endpoint=(left["recorded_drift"] or right["recorded_drift"]
                                               or left["run_thermal_drift"] or right["run_thermal_drift"])))
    for name in MEMORY:
        for a, b in zip(sizes, sizes[1:]):
            compare((name, a << 16), (name, b << 16), "ms/source_MiB", b - a, "slopes")
    for w in sizes:
        for lo, hi in (("contiguous", "scattered"), ("texlin", "texrand")):
            compare((lo, w << 16), (hi, w << 16), "ms", 1, "contrasts")
    for variant in (("Coherent", "Spread") if full else ("Coherent",)):
        compare(("closest" + variant, N), ("narrow" + variant, N), "ms", 1, "contrasts")
    compare(("contiguous", N), ("alu", N), "ms", 1, "contrasts")
    return out


def q20(values):
    """Linear empirical quantile on all six independent controls per block."""
    if not values or any(not finite(v) or not v for v in values):
        return None
    seq = sorted(values)
    i, fraction = divmod(len(seq) - 1, 5)
    return seq[i] if not fraction else seq[i] + (seq[i + 1] - seq[i]) * fraction / 5


def kendall_ordinal(values):
    """Kendall tau-b against the (strictly ordered) dispatch ordinal."""
    signs = [(y > x) - (y < x) for x, y in combinations(values, 2)]
    non_ties = sum(abs(s) for s in signs)
    return sum(signs) / math.sqrt(len(signs) * non_ties) if non_ties else None


def bracket_step(bracket):
    # Normalize the two kinds of work separately. Only fit homogeneous
    # relative deviations. No duration or control in the source is changed.
    work = [s["gpu_ms"] for s in bracket if s["role"] == "sample"]
    ref = [s["gpu_ms"] for s in bracket if s["role"] != "sample"]
    centers = {True: math.log(median(work)), False: math.log(median(ref))}
    values = [math.log(s["gpu_ms"]) - centers[s["role"] == "sample"] for s in bracket]

    def sse(part):
        avg = math.fsum(part) / len(part)
        return math.fsum((x - avg) ** 2 for x in part)

    # Select the minimum once, independently of the gaps. Do not move the
    # split to a less optimal timestamp until it happens to match a gap.
    fits = sorted((sse(values[:i]) + sse(values[i:]), i) for i in range(2, len(values) - 1))
    score, k = fits[0]
    if math.isclose(score, fits[1][0], rel_tol=1e-12, abs_tol=1e-15):
        return None
    gap = bracket[k]["_gap"]
    change = median(values[k:]) - median(values[:k])
    if gap is None or gap <= 5 or abs(change) + 1e-14 < math.log(1.25):
        return None
    return dict(command=bracket[k]["_id"], role=bracket[k]["role"],
                ordinal=bracket[k]["ordinal"], gap_ms=gap, log_shift=change)


def signature_v4(block, group, anchor, prior_slow):
    """Observational labels only. Do not replace v3 classifications or warnings."""
    diag = dict(drift_signature_v4=[], step_command=None, step=None, regime_coherence=None,
                kendall_tau_b=None, prior_slow=prior_slow, reason=None, log_work_ratio=None,
                log_control_ratio=None)
    if block["thermal"] or block["run_thermal_drift"]:
        diag["reason"] = "thermal_change"
    elif not block["writes_drift"]:
        diag["reason"] = "no_control_drift"
    elif block["pstate_unsettled"]:
        diag["reason"] = "unsettled_guard"
    elif anchor is None or block["incomplete"] or block["bracket_max_gap_ms"] is None:
        diag["reason"] = "incomplete_reference"
    if diag["reason"]:
        return diag
    bracket = [s for s in group if s["role"] in ("before", "sample", "check", "after")]
    if (not all(finite(s["gpu_ms"]) and s["gpu_ms"] > 0 for s in bracket)
            or not all(y["_id"] == x["_id"] + 1 and finite(y["_gap"])
                       for x, y in zip(bracket, bracket[1:]))):
        diag["reason"] = "missing_or_discontinuous"
        return diag
    a, b = block["before_ms"], block["after_ms"]
    labels = diag["drift_signature_v4"]
    gap = block["pre_warmup_gap_ms"]
    if (not block["settle_count"] and a >= 1.8 * anchor and b <= 1.35 * anchor
            and (prior_slow or (gap is not None and gap > 5))):
        labels.append("carryover_recovery")
    work = [s["gpu_ms"] for s in bracket if s["role"] == "sample" and s["valid"]]
    if len(work) < 4 or len(work) % 2 or len(bracket) != len(work) + 6:
        diag["reason"] = "no_complete_measured_series"
        return diag
    step = bracket_step(bracket)
    if step is not None:
        labels.append("intra_bracket_step")
        diag.update(step=step, step_command=step["command"])
    tau = kendall_ordinal(work)
    if tau is not None and abs(tau) >= .60 and (b - a) * tau > 0:
        labels.append("subtier_trend_kendall")
    half = len(work) // 2
    work_log = math.log(median(work[half:])) - math.log(median(work[:half]))
    ctrl_log = math.log(b) - math.log(a)
    same = work_log * ctrl_log > 0 and abs(work_log - ctrl_log) <= .25
    diag.update(kendall_tau_b=tau, log_work_ratio=work_log, log_control_ratio=ctrl_log,
                regime_coherence="global_power_or_clock_signature" if same else "workload_divergent_shift")
    return diag


def diagnose_v4(out, items):
    """Run-local, additive analysis, invoked only after the original validator."""
    modern = out["drift_version"] == 3
    background = dict(version=4, frequency="unknown", fps_adjusted=False,
                      sample_selection=False, q20_reference_ms=None, controls=0,
                      command_source="recorded" if modern else "inferred_after_blas",
                      scope="serial meter only, descriptive evidence, no hardware attribution")
    out["drift_diag"] = background
    if out["status"] != "passed":
        background.update(reason="outcome_only", command_source=None)
        return
    first = 3 if out["mode"] == "full" else 2
    if out["submitted"] != len(items) + first - 1:
        background.update(reason="unverified_order", command_source=None)
        return
    controls, groups = [], {}
    for number, s in enumerate(items, first):
        if s["role"] == "reference_warmup":
            continue
        key = s["block"], s["block_n"]
        groups.setdefault(key, []).append(dict(s, _id=s.get("command", number)))
        if s["role"] in ("before", "after"):
            controls.append(s["gpu_ms"])
    anchor = q20(controls)
    background.update(q20_reference_ms=anchor, controls=len(controls))
    previous = None
    for block in out["blocks"]:
        group = groups[block["test"], block["n"]]
        linked = (previous is not None and group[0]["_gap"] is not None
                  and not block["settle_count"] and group[0]["_id"] == previous[0] + 1)
        block["drift_diag"] = signature_v4(block, group, anchor, previous[1] if linked else None)
        usable = (anchor is not None and not block["thermal"] and not block["run_thermal_drift"]
                  and not block["pstate_unsettled"] and block["bracket_max_gap_ms"] is not None)
        previous = (group[-1]["_id"], block["after_ms"] >= 1.8 * anchor) if usable else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    ap.add_argument("exports", nargs="+", type=Path, help="directories containing the three files")
    ap.add_argument("--drift-v4", action="store_true",
                    help="append read-only per-run/per-block signatures, never rescale or select")
    args = ap.parse_args()
    runs = [load(p, drift_v4=args.drift_v4) for p in args.exports]
    require(len({r["run"] for r in runs}) == len(runs), "duplicate run")
    print(json.dumps(dict(schema=1, runs=runs, scope=[
        "Each run stands alone. No FPS correction or ranking.",
        "Idle-step and ramp names describe signatures only. No clock counter or causal attribution.",
        "R4 classification uses adjacent pairs wholly inside before[0]..after[2]. Legacy diagnostics are also checked against their original scope.",
        "Ordinal slopes are median pairwise differences within one measured block.",
        "Working-set slopes include dispatch size and equal-sized writeback.",
        "Contrasts include setup arithmetic. Pure ALU, RT per-ray slopes and overlap are unidentifiable."
    ]), allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
