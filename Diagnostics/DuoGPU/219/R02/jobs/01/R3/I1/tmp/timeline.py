def same_time(a, b):
    return (a is None and b is None) or (finite(a) and finite(b) and math.isclose(a, b, abs_tol=2e-6))


def heat_changed(row, base):
    levels = row["thermal0"], row["thermal1"]
    require(all(type(x) is int and 0 <= x <= 3 for x in levels), "missing or invalid thermal state")
    return any(x != base for x in levels)


def timeline(c, ok):
    """Merge only for audit. Neither original sample array is altered."""
    modern = c.get("drift_version") == 3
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


def validate_guard(row, group, modern):
    probes = [s for s in group if s["role"] == "dvfs_settle"]
    if not modern:
        return
    trigger = row["settle_trigger_ms"]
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


