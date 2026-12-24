#!/usr/bin/env python3
"""SkyArc simulator streaming verification tool for SkyArcEngine.

Reuses the native `--profile-simulator` diagnostic CSV path (cf. profile-sim.py)
along with Build 128 streaming flags (`--stream-real-clock`, `--stream-transitions`)
and, on builds 128–129, the `critical_missing` column to verify:
  - Startup and steady-state frame latency (interval, draw, slow frames, spikes)
  - Simulation tick continuity (fixed-step, real-clock, and across transitions)
  - Critical terrain block readiness (`critical_missing == 0` after every load)

Default cases cover:
  1. high_speed  - Preset 12 (TRANSONIC, seek 160): supersonic terrain streaming
  2. sharp_turn  - Preset 13 (VORTEX, seek 90): high-G sharp banking turn
  3. takeoff     - Preset 2  (DEPARTURE, seek 908, --outside): takeoff & climb
  4. approach    - Preset 3  (APPROACH, seek 40, --outside): final approach & rollout
  5. transitions - Preset 1  (SEA RUN, seek 488, --stream-transitions):
                   frame 20 -> preset 14, 40 -> preset 3, 60 -> preset 1,
                   80 -> dusk, 100 -> night
  6. real_clock  - Preset 14 (WATERFRONT, seek 120, --stream-real-clock):
                   real wall-clock dt over dense city streaming

Extra selectable case:
  7. transitions_real_clock - Preset 1 with both --stream-transitions and
                              --stream-real-clock

Examples:
  IOS_SIM=<UDID> python3 platform/Apple/check-streaming.py \\
      --app /path/to/SkyArc.app

  IOS_SIM=<UDID> python3 platform/Apple/check-streaming.py \\
      --app /path/to/SkyArc.app --output reports/stream128 \\
      --cases high_speed,sharp_turn,transitions

  python3 platform/Apple/check-streaming.py --analyze-only reports/stream128
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, replace
import io
import json
import math
import os
from pathlib import Path
import plistlib
import re
import secrets
from statistics import mean, median
import subprocess
import sys
import time
from typing import Any

BUNDLE = "org.skyarc.flightlab"
DEFAULT_OUTPUT = Path("reports/stream138")
WARMUP = 12
DEFAULT_EXPECTED_FRAMES = 132
PHYSICS_HZ = 120
# Session::update skips steps when elapsed > 350ms (max legitimate single-frame delta ~= 42..43 ticks).
REAL_CLOCK_SKIP_US = 350_000
REAL_CLOCK_MAX_DTICK = 44
# Period bits in ArcInfo.pressed / CSV `flags`: bit 2 (4) = Day, bit 12 (4096) = Night, neither = Dusk.
PERIOD_MASK = (1 << 2) | (1 << 12)  # 4100

REQUIRED_BASE_COLUMNS = (
    "frame",
    "preset",
    "camera",
    "tick",
    "width",
    "height",
    "interval_us",
    "draw_us",
    "retries",
    "peak_rss_bytes",
    "startup_us",
    "flags",
)
CRITICAL_COLUMN = "critical_missing"


@dataclass(frozen=True)
class TransitionSpec:
    name: str
    expected_frame: int
    preset: int
    period: str  # "day" | "dusk" | "night"
    reloads_session: bool


STREAM_TRANSITIONS: tuple[TransitionSpec, ...] = (
    TransitionSpec("preset_14_city", 20, 14, "day", True),
    TransitionSpec("preset_3_approach", 40, 3, "day", True),
    TransitionSpec("preset_1_sea", 60, 1, "day", True),
    TransitionSpec("period_dusk", 80, 1, "dusk", False),
    TransitionSpec("period_night", 100, 1, "night", False),
)


@dataclass(frozen=True)
class CaseSpec:
    name: str
    label: str
    preset: int
    seek: int
    camera: int | None
    flags: tuple[str, ...] = ()
    real_clock: bool = False
    transitions: tuple[TransitionSpec, ...] = ()
    default_enabled: bool = True


CASES: dict[str, CaseSpec] = {
    "high_speed": CaseSpec(
        name="high_speed",
        label="高速飞行 (Preset 12 TRANSONIC, seek 160)",
        preset=12,
        seek=160,
        camera=1,
    ),
    "sharp_turn": CaseSpec(
        name="sharp_turn",
        label="急转机动 (Preset 13 VORTEX, seek 90, 高过载大坡度急转)",
        preset=13,
        seek=90,
        camera=1,
    ),
    "takeoff": CaseSpec(
        name="takeoff",
        label="起飞爬升 (Preset 2 DEPARTURE, seek 908, --outside)",
        preset=2,
        seek=908,
        camera=1,
        flags=("--outside",),
    ),
    "approach": CaseSpec(
        name="approach",
        label="进近着陆 (Preset 3 APPROACH, seek 40, --outside)",
        preset=3,
        seek=40,
        camera=1,
        flags=("--outside",),
    ),
    "transitions": CaseSpec(
        name="transitions",
        label="连续切换 (Preset 1 -> 14 -> 3 -> 1 -> 黄昏 -> 夜晚)",
        preset=1,
        seek=488,
        camera=None,
        flags=("--stream-transitions",),
        transitions=STREAM_TRANSITIONS,
    ),
    "real_clock": CaseSpec(
        name="real_clock",
        label="真实时钟 (Preset 14 WATERFRONT, seek 120, --stream-real-clock)",
        preset=14,
        seek=120,
        camera=1,
        flags=("--stream-real-clock",),
        real_clock=True,
    ),
    "transitions_real_clock": CaseSpec(
        name="transitions_real_clock",
        label="真实时钟+连续切换 (--stream-transitions --stream-real-clock)",
        preset=1,
        seek=488,
        camera=None,
        flags=("--stream-transitions", "--stream-real-clock"),
        real_clock=True,
        transitions=STREAM_TRANSITIONS,
        default_enabled=False,
    ),
}

DEFAULT_CASE_NAMES: tuple[str, ...] = tuple(
    name for name, spec in CASES.items() if spec.default_enabled
)


def decode_period(flags: int) -> str:
    bits = flags & PERIOD_MASK
    if bits == 4:
        return "day"
    if bits == 0:
        return "dusk"
    if bits == 4096:
        return "night"
    return f"unknown({bits})"


def percentile(values: list[int] | list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(p * len(ordered)) - 1))
    return float(ordered[index])


def sim(*args: str, timeout: int = 90) -> str:
    return subprocess.check_output(
        ["xcrun", "simctl", *args], text=True, timeout=timeout
    ).strip()


def runtime(device: str | None) -> dict[str, str]:
    if not device:
        raise SystemExit(
            "Set IOS_SIM (or pass --device) to the UDID of a booted iPhone simulator."
        )
    devices = json.loads(sim("list", "devices", "booted", "-j"))["devices"]
    for sdk, entries in devices.items():
        for info in entries:
            model = info.get("deviceTypeIdentifier", "").split(".")[-1]
            if info["udid"] == device and ".iOS-" in sdk and model.startswith("iPhone"):
                return {
                    "runtime": sdk.split(".")[-1],
                    "simulator": model,
                    "udid": device,
                }
    raise SystemExit(
        f"Simulator {device!r} is not a booted iPhone simulator. "
        "Set IOS_SIM (or pass --device) to a booted iPhone simulator UDID."
    )


def build_launch_flags(
    case: CaseSpec,
    *,
    hz: int,
    visibility: int,
    no_edge_aa: bool,
    force_real_clock: bool,
) -> list[str]:
    flags = list(case.flags)
    if force_real_clock and "--stream-real-clock" not in flags:
        flags.append("--stream-real-clock")
    if hz == 60 and "--hz60" not in flags:
        flags.append("--hz60")
    flags.extend(["--visibility", str(visibility)])
    if no_edge_aa:
        flags.append("--no-edge-aa")
    return flags


def run_case(
    device: str,
    data_dir: Path,
    case: CaseSpec,
    launch_flags: list[str],
    *,
    timeout: int,
) -> str:
    token = str(secrets.randbits(60))
    report = data_dir / f"flight-check-{token}.txt"
    cmd = [
        "launch",
        "--terminate-running-process",
        device,
        BUNDLE,
        "--profile-simulator",
        "--id",
        token,
        "--preset",
        str(case.preset),
        "--seek",
        str(case.seek),
        *launch_flags,
    ]
    sim(*cmd)
    try:
        deadline = time.monotonic() + timeout
        while not report.is_file():
            if time.monotonic() > deadline:
                raise TimeoutError(
                    f"{case.name}: timed out after {timeout}s waiting for {report.name}. "
                    "Check simulator visibility and Build 128 app arguments."
                )
            time.sleep(0.15)
        return report.read_text(encoding="utf-8")
    finally:
        subprocess.run(
            ["xcrun", "simctl", "terminate", device, BUNDLE],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )
        report.unlink(missing_ok=True)


def parse_csv(raw: str) -> tuple[list[str], list[dict[str, int]]]:
    reader = csv.DictReader(io.StringIO(raw))
    headers = list(reader.fieldnames or [])
    rows: list[dict[str, int]] = []
    for line_no, raw_row in enumerate(reader, start=2):
        parsed: dict[str, int] = {}
        for key, value in raw_row.items():
            if key is None:
                continue
            if value is None or value == "":
                raise ValueError(f"Empty value for column {key!r} at CSV line {line_no}")
            parsed[key] = int(value)
        rows.append(parsed)
    return headers, rows


def latency_stats(rows: list[dict[str, int]]) -> dict[str, Any]:
    if not rows:
        return {"samples": 0}
    intervals = [r["interval_us"] for r in rows]
    draws = [r["draw_us"] for r in rows]
    positive_intervals = [v for v in intervals if v > 0]
    total_interval_us = sum(positive_intervals)
    over_33 = sum(v > 33_333 for v in positive_intervals)
    over_50 = sum(v > 50_000 for v in positive_intervals)
    over_100 = sum(v > 100_000 for v in positive_intervals)
    n_int = len(positive_intervals)
    stats: dict[str, Any] = {
        "samples": len(rows),
        "interval_samples": n_int,
        "callback_hz": round(n_int * 1e6 / total_interval_us, 2) if total_interval_us > 0 else 0.0,
        "interval_p50_ms": round(percentile(positive_intervals, 0.50) / 1000.0, 3) if n_int else 0.0,
        "interval_p95_ms": round(percentile(positive_intervals, 0.95) / 1000.0, 3) if n_int else 0.0,
        "interval_p99_ms": round(percentile(positive_intervals, 0.99) / 1000.0, 3) if n_int else 0.0,
        "interval_max_ms": round(max(positive_intervals) / 1000.0, 3) if n_int else 0.0,
        "interval_mean_ms": round(mean(positive_intervals) / 1000.0, 3) if n_int else 0.0,
        "over_33ms": over_33,
        "over_50ms": over_50,
        "over_100ms": over_100,
        "slow_pct": round(100.0 * over_50 / n_int, 3) if n_int else 0.0,
        "draw_p50_ms": round(percentile(draws, 0.50) / 1000.0, 3),
        "draw_p95_ms": round(percentile(draws, 0.95) / 1000.0, 3),
        "draw_p99_ms": round(percentile(draws, 0.99) / 1000.0, 3),
        "draw_max_ms": round(max(draws) / 1000.0, 3),
        "draw_mean_ms": round(mean(draws) / 1000.0, 3),
        "retries": sum(r["retries"] for r in rows),
    }
    return stats


def frame_snapshot(row: dict[str, int]) -> dict[str, Any]:
    snap: dict[str, Any] = {
        "frame": row["frame"],
        "preset": row["preset"],
        "period": decode_period(row["flags"]),
        "camera": row["camera"],
        "tick": row["tick"],
        "interval_ms": round(row["interval_us"] / 1000.0, 3),
        "draw_ms": round(row["draw_us"] / 1000.0, 3),
        "retries": row["retries"],
    }
    if CRITICAL_COLUMN in row:
        snap[CRITICAL_COLUMN] = row[CRITICAL_COLUMN]
    return snap


def locate_transitions(
    rows: list[dict[str, int]],
    specs: tuple[TransitionSpec, ...],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Find actual transition frames matching the expected schedule.

    Each transition is expected at `spec.expected_frame` (tolerating +1 if
    triggered after frame recording).
    """
    found: list[dict[str, Any]] = []
    errors: list[str] = []
    n = len(rows)
    prev_end = 0
    for spec in specs:
        candidates = [f for f in (spec.expected_frame, spec.expected_frame + 1) if prev_end < f < n]
        matched_frame: int | None = None
        for idx in candidates:
            row = rows[idx]
            prev = rows[idx - 1]
            cur_period = decode_period(row["flags"])
            prev_period = decode_period(prev["flags"])
            if row["preset"] != spec.preset or cur_period != spec.period:
                continue
            changed = (
                row["preset"] != prev["preset"]
                or cur_period != prev_period
                or (spec.reloads_session and row["tick"] < prev["tick"])
            )
            if changed:
                matched_frame = idx
                break
        if matched_frame is None:
            # Diagnostic fallback: look anywhere after prev_end to help debug frame offset.
            seen = None
            for idx in range(prev_end + 1, n):
                row = rows[idx]
                prev = rows[idx - 1]
                cur_period = decode_period(row["flags"])
                prev_period = decode_period(prev["flags"])
                if row["preset"] == spec.preset and cur_period == spec.period and (
                    row["preset"] != prev["preset"] or cur_period != prev_period
                ):
                    seen = idx
                    break
            hint = f" (first observed at frame {seen})" if seen is not None else " (never observed)"
            errors.append(
                f"transition {spec.name!r} expected preset={spec.preset} period={spec.period} "
                f"at frame {spec.expected_frame} (+0/+1){hint}"
            )
            found.append(
                {
                    "name": spec.name,
                    "expected_frame": spec.expected_frame,
                    "actual_frame": None,
                    "expected_preset": spec.preset,
                    "expected_period": spec.period,
                    "reloads_session": spec.reloads_session,
                    "matched": False,
                }
            )
            continue

        row = rows[matched_frame]
        prev = rows[matched_frame - 1]
        dtick = row["tick"] - prev["tick"]
        dt_zeroed = (row["tick"] == 1) if spec.reloads_session else (dtick == 0)
        found.append(
            {
                "name": spec.name,
                "expected_frame": spec.expected_frame,
                "actual_frame": matched_frame,
                "frame_offset": matched_frame - spec.expected_frame,
                "from_preset": prev["preset"],
                "to_preset": row["preset"],
                "from_period": decode_period(prev["flags"]),
                "to_period": decode_period(row["flags"]),
                "reloads_session": spec.reloads_session,
                "tick_before": prev["tick"],
                "tick_after": row["tick"],
                "dtick": dtick,
                "post_load_dt_zeroed": dt_zeroed,
                "transition_interval_ms": round(row["interval_us"] / 1000.0, 3),
                "transition_draw_ms": round(row["draw_us"] / 1000.0, 3),
                "transition_retries": row["retries"],
                "critical_missing": row.get(CRITICAL_COLUMN),
                "matched": True,
            }
        )
        prev_end = matched_frame
    return found, errors


def check_segment_ticks(
    rows: list[dict[str, int]],
    *,
    real_clock: bool,
    expected_step: int,
    segment_name: str,
) -> tuple[dict[str, Any], list[str], list[str]]:
    """Validate tick continuity within a single continuous segment (no reloads inside)."""
    failures: list[str] = []
    warnings: list[str] = []
    if len(rows) < 2:
        return (
            {
                "frames": len(rows),
                "first_tick": rows[0]["tick"] if rows else None,
                "last_tick": rows[-1]["tick"] if rows else None,
                "ok": len(rows) > 0,
            },
            failures,
            warnings,
        )

    dticks: list[int] = []
    anomalies: list[dict[str, Any]] = []
    negative_frames: list[int] = []
    over_limit_frames: list[dict[str, Any]] = []
    dropped_over_350ms_frames: list[int] = []
    unexpected_zero_frames: list[dict[str, Any]] = []

    if real_clock and rows[1]["tick"] - rows[0]["tick"] > expected_step + 1:
        failures.append(f"{segment_name}: first post-load frame caught up stale simulation time")

    for prev, cur in zip(rows, rows[1:]):
        dt = cur["tick"] - prev["tick"]
        dticks.append(dt)
        if not real_clock:
            if dt != expected_step:
                anomalies.append(
                    {
                        "frame": cur["frame"],
                        "prev_tick": prev["tick"],
                        "tick": cur["tick"],
                        "dtick": dt,
                        "expected_dtick": expected_step,
                    }
                )
        else:
            if dt < 0:
                negative_frames.append(cur["frame"])
            if dt > REAL_CLOCK_MAX_DTICK:
                over_limit_frames.append(
                    {
                        "frame": cur["frame"],
                        "dtick": dt,
                        "interval_ms": round(cur["interval_us"] / 1000.0, 3),
                    }
                )
            if dt == 0:
                if cur["interval_us"] > REAL_CLOCK_SKIP_US:
                    dropped_over_350ms_frames.append(cur["frame"])
                elif cur["retries"] == 0 and 12_000 <= cur["interval_us"] <= 340_000:
                    unexpected_zero_frames.append(
                        {
                            "frame": cur["frame"],
                            "interval_ms": round(cur["interval_us"] / 1000.0, 3),
                        }
                    )

    total_ticks = rows[-1]["tick"] - rows[0]["tick"]
    total_wall_s = sum(r["interval_us"] for r in rows[1:]) / 1e6
    active_wall_s = (
        sum(
            r["interval_us"]
            for r in rows[1:]
            if r["retries"] == 0 and r["interval_us"] <= REAL_CLOCK_SKIP_US
        )
        / 1e6
    )
    sim_elapsed_s = total_ticks / PHYSICS_HZ
    clock_ratio = round(sim_elapsed_s / active_wall_s, 3) if active_wall_s > 0 else 0.0

    if not real_clock:
        if anomalies:
            first = anomalies[0]
            failures.append(
                f"{segment_name}: fixed-clock tick mismatch on {len(anomalies)} frame(s) "
                f"(first at frame {first['frame']}: dtick={first['dtick']} != {expected_step})"
            )
    else:
        if negative_frames:
            failures.append(
                f"{segment_name}: tick moved backwards at frame(s) {negative_frames[:5]}"
            )
        if over_limit_frames:
            first = over_limit_frames[0]
            failures.append(
                f"{segment_name}: tick jump > {REAL_CLOCK_MAX_DTICK} on {len(over_limit_frames)} frame(s) "
                f"(first at frame {first['frame']}: dtick={first['dtick']}, interval={first['interval_ms']}ms)"
            )
        if total_ticks <= 0:
            failures.append(
                f"{segment_name}: real-clock tick failed to advance (first={rows[0]['tick']}, last={rows[-1]['tick']})"
            )
        if unexpected_zero_frames:
            warnings.append(
                f"{segment_name}: {len(unexpected_zero_frames)} frame(s) had dtick=0 within normal wall interval"
            )
        if dropped_over_350ms_frames:
            warnings.append(
                f"{segment_name}: {len(dropped_over_350ms_frames)} frame(s) exceeded 350ms Session::update guard (dtick=0)"
            )
        if active_wall_s >= 0.5 and not (0.55 <= clock_ratio <= 1.45):
            failures.append(
                f"{segment_name}: real-clock sim/wall ratio {clock_ratio} out of expected range [0.55, 1.45] "
                f"(sim={sim_elapsed_s:.3f}s, active_wall={active_wall_s:.3f}s)"
            )

    summary: dict[str, Any] = {
        "frames": len(rows),
        "first_tick": rows[0]["tick"],
        "last_tick": rows[-1]["tick"],
        "total_ticks": total_ticks,
        "min_dtick": min(dticks),
        "p50_dtick": percentile(dticks, 0.50),
        "max_dtick": max(dticks),
        "zero_dtick_frames": sum(d == 0 for d in dticks),
        "sim_elapsed_s": round(sim_elapsed_s, 3),
        "wall_elapsed_s": round(total_wall_s, 3),
        "active_wall_s": round(active_wall_s, 3),
        "sim_to_wall_ratio": clock_ratio,
        "ok": len(failures) == 0,
    }
    if not real_clock:
        summary["expected_dtick"] = expected_step
        summary["anomalies"] = anomalies[:10]
        summary["anomaly_count"] = len(anomalies)
    else:
        summary["negative_dtick_frames"] = negative_frames[:10]
        summary["over_limit_frames"] = over_limit_frames[:10]
        summary["dropped_over_350ms_frames"] = dropped_over_350ms_frames[:10]
        summary["unexpected_zero_frames"] = unexpected_zero_frames[:10]
    return summary, failures, warnings


def analyze_run(
    rows: list[dict[str, int]],
    headers: list[str],
    case: CaseSpec,
    *,
    hz: int,
    expected_frames: int,
    warmup: int,
    legacy_loading: bool = False,
) -> dict[str, Any]:
    failures: list[str] = []
    warnings: list[str] = []
    expected_step = PHYSICS_HZ // hz

    missing_base = [c for c in REQUIRED_BASE_COLUMNS if c not in headers]
    if missing_base:
        failures.append(f"CSV missing required base column(s): {', '.join(missing_base)}")
    has_critical_col = CRITICAL_COLUMN in headers
    if not has_critical_col and not legacy_loading:
        failures.append(
            f"CSV missing Build 128 column '{CRITICAL_COLUMN}'. "
            "Verify Display.swift exports critical_missing."
        )

    if len(rows) != expected_frames:
        failures.append(f"incomplete profile: got {len(rows)} frames, expected {expected_frames}")
    if not rows:
        return {
            "passed": False,
            "failures": failures,
            "warnings": warnings,
            "schema_ok": False,
        }

    # Basic frame sequence, surface geometry, and counter integrity.
    width, height = rows[0]["width"], rows[0]["height"]
    if width != 1536 or height < 400 or height >= width or height % 2 != 0:
        failures.append(
            f"unexpected surface resolution {width}x{height} "
            "(expected landscape balanced iPhone surface with width=1536 and even height)"
        )

    for i, row in enumerate(rows):
        if row["frame"] != i:
            failures.append(f"frame index discontinuity at row {i}: got frame={row['frame']}")
            break
        if (row["width"], row["height"]) != (width, height):
            failures.append(
                f"surface resolution changed at frame {i}: "
                f"{row['width']}x{row['height']} != {width}x{height}"
            )
            break
        if row["draw_us"] <= 0 or row["peak_rss_bytes"] <= 0 or row["retries"] < 0:
            failures.append(
                f"invalid timing or memory counters at frame {i}: "
                f"draw_us={row['draw_us']}, peak_rss_bytes={row['peak_rss_bytes']}, retries={row['retries']}"
            )
            break
        if (i > 0) != (row["interval_us"] > 0) or (i == 0) != (row["startup_us"] > 0):
            failures.append(
                f"invalid startup/interval markers at frame {i}: "
                f"startup_us={row['startup_us']}, interval_us={row['interval_us']}"
            )
            break
        if has_critical_col and row[CRITICAL_COLUMN] < 0:
            failures.append(
                f"negative {CRITICAL_COLUMN}={row[CRITICAL_COLUMN]} at frame {i}"
            )
            break

    schema_ok = len(failures) == 0

    # Initial frame check (first frame dt == 0 -> tick == seek or 1).
    expected_initial_tick = case.seek if case.seek > 0 else 1
    if rows[0]["preset"] != case.preset:
        failures.append(
            f"frame 0 preset mismatch: got {rows[0]['preset']}, expected {case.preset}"
        )
    if rows[0]["tick"] != expected_initial_tick:
        failures.append(
            f"frame 0 tick mismatch: got {rows[0]['tick']}, expected {expected_initial_tick} "
            "(first frame dt should be 0)"
        )
    if case.camera is not None and rows[0]["camera"] != case.camera:
        failures.append(
            f"frame 0 camera mismatch: got {rows[0]['camera']}, expected {case.camera}"
        )

    # Transitions & tick continuity checks.
    transition_reports: list[dict[str, Any]] = []
    segment_reports: list[dict[str, Any]] = []
    transition_frames: set[int] = set()

    if case.transitions:
        transition_reports, trans_errors = locate_transitions(rows, case.transitions)
        failures.extend(trans_errors)
        matched_transitions = [t for t in transition_reports if t["matched"]]
        transition_frames = {int(t["actual_frame"]) for t in matched_transitions}

        # Check tick behavior right across each transition boundary.
        for t in matched_transitions:
            idx = int(t["actual_frame"])
            prev_tick = int(t["tick_before"])
            cur_tick = int(t["tick_after"])
            if t["reloads_session"]:
                if case.real_clock:
                    if t["transition_retries"] > 0 and cur_tick != 1:
                        failures.append(
                            f"transition {t['name']} (frame {idx}): post-load dt not zeroed "
                            f"(tick={cur_tick}, expected 1)"
                        )
                    elif not (1 <= cur_tick <= 1 + REAL_CLOCK_MAX_DTICK):
                        failures.append(
                            f"transition {t['name']} (frame {idx}): unexpected reset tick={cur_tick}"
                        )
                    elif cur_tick != 1:
                        warnings.append(
                            f"transition {t['name']} (frame {idx}): tick={cur_tick} (>1, dt not zeroed on sync preset switch)"
                        )
                else:
                    if cur_tick not in (1, 1 + expected_step):
                        failures.append(
                            f"transition {t['name']} (frame {idx}): preset reload tick={cur_tick}, "
                            f"expected 1 or {1 + expected_step}"
                        )
            else:
                # Time-of-day switch retains Session: tick must not reset or jump.
                dt = cur_tick - prev_tick
                if case.real_clock:
                    if t["transition_retries"] > 0 and dt != 0:
                        failures.append(
                            f"transition {t['name']} (frame {idx}): post-load dt not zeroed on period switch "
                            f"(dtick={dt}, expected 0)"
                        )
                    elif not (0 <= dt <= REAL_CLOCK_MAX_DTICK):
                        failures.append(
                            f"transition {t['name']} (frame {idx}): invalid period-switch dtick={dt}"
                        )
                else:
                    if dt not in (0, expected_step):
                        failures.append(
                            f"transition {t['name']} (frame {idx}): period-switch dtick={dt}, "
                            f"expected 0 or {expected_step}"
                        )

        # Build continuous segments between matched transition boundaries.
        boundaries: list[tuple[str, int, int, int, str]] = []
        seg_start = 0
        seg_name = "initial"
        seg_preset = case.preset
        seg_period = "day"
        for t in matched_transitions:
            t_frame = int(t["actual_frame"])
            boundaries.append((seg_name, seg_start, t_frame, seg_preset, seg_period))
            seg_start = t_frame
            seg_name = str(t["name"])
            seg_preset = int(t["to_preset"])
            seg_period = str(t["to_period"])
        boundaries.append((seg_name, seg_start, len(rows), seg_preset, seg_period))

        all_segments_ok = True
        for s_name, start, end, exp_preset, exp_period in boundaries:
            seg_rows = rows[start:end]
            # Verify preset, period, and camera stay stable inside segment.
            seg_cameras = {r["camera"] for r in seg_rows}
            bad_preset = [r["frame"] for r in seg_rows if r["preset"] != exp_preset]
            bad_period = [r["frame"] for r in seg_rows if decode_period(r["flags"]) != exp_period]
            if bad_preset:
                failures.append(
                    f"segment {s_name}: preset drifted from {exp_preset} at frame(s) {bad_preset[:5]}"
                )
            if bad_period:
                failures.append(
                    f"segment {s_name}: period drifted from {exp_period} at frame(s) {bad_period[:5]}"
                )
            if len(seg_cameras) > 1:
                failures.append(
                    f"segment {s_name}: camera changed mid-segment ({sorted(seg_cameras)})"
                )
            tick_info, seg_fail, seg_warn = check_segment_ticks(
                seg_rows,
                real_clock=case.real_clock,
                expected_step=expected_step,
                segment_name=f"segment:{s_name}",
            )
            failures.extend(seg_fail)
            warnings.extend(seg_warn)
            if seg_fail or bad_preset or bad_period:
                all_segments_ok = False
            seg_lat = latency_stats(seg_rows[1:] if len(seg_rows) > 1 else seg_rows)
            seg_entry: dict[str, Any] = {
                "name": s_name,
                "frame_start": start,
                "frame_end": end - 1,
                "preset": exp_preset,
                "period": exp_period,
                "camera": seg_rows[0]["camera"] if seg_rows else None,
                "tick_continuity": tick_info,
                "latency": seg_lat,
            }
            if has_critical_col:
                seg_entry["critical_missing_start"] = seg_rows[0][CRITICAL_COLUMN]
                seg_entry["critical_missing_max"] = max(r[CRITICAL_COLUMN] for r in seg_rows)
            segment_reports.append(seg_entry)

        tick_continuity: dict[str, Any] = {
            "mode": "transitions_real_clock" if case.real_clock else "transitions_fixed",
            "expected_transitions": len(case.transitions),
            "matched_transitions": len(matched_transitions),
            "all_segments_ok": all_segments_ok and len(matched_transitions) == len(case.transitions),
            "first_tick": rows[0]["tick"],
            "last_tick": rows[-1]["tick"],
        }
    else:
        # Single-scene run: preset and camera (and period) must remain constant.
        initial_period = decode_period(rows[0]["flags"])
        bad_presets = [r["frame"] for r in rows if r["preset"] != case.preset]
        if bad_presets:
            failures.append(
                f"preset changed from {case.preset} at frame(s) {bad_presets[:5]}"
            )
        if case.camera is not None:
            bad_cameras = [r["frame"] for r in rows if r["camera"] != case.camera]
            if bad_cameras:
                failures.append(
                    f"camera changed from {case.camera} at frame(s) {bad_cameras[:5]}"
                )
        bad_periods = [r["frame"] for r in rows if decode_period(r["flags"]) != initial_period]
        if bad_periods:
            failures.append(
                f"time-of-day changed from {initial_period} at frame(s) {bad_periods[:5]}"
            )
        tick_info, seg_fail, seg_warn = check_segment_ticks(
            rows,
            real_clock=case.real_clock,
            expected_step=expected_step,
            segment_name=case.name,
        )
        failures.extend(seg_fail)
        warnings.extend(seg_warn)
        tick_continuity = {
            "mode": "real_clock" if case.real_clock else "fixed",
            **tick_info,
        }

    # Critical terrain block verification (`critical_missing`).
    if has_critical_col:
        nonzero = [
            {
                "frame": r["frame"],
                "preset": r["preset"],
                "period": decode_period(r["flags"]),
                "tick": r["tick"],
                CRITICAL_COLUMN: r[CRITICAL_COLUMN],
            }
            for r in rows
            if r[CRITICAL_COLUMN] != 0
        ]
        initial_missing = rows[0][CRITICAL_COLUMN]
        max_missing = max(r[CRITICAL_COLUMN] for r in rows)
        at_transitions = [
            {
                "name": t["name"],
                "frame": t["actual_frame"],
                CRITICAL_COLUMN: t.get(CRITICAL_COLUMN),
            }
            for t in transition_reports
            if t.get("matched")
        ]
        if initial_missing != 0:
            failures.append(
                f"initial load {CRITICAL_COLUMN}={initial_missing} (expected 0 at frame 0)"
            )
        for entry in at_transitions:
            val = entry[CRITICAL_COLUMN]
            if val is not None and val != 0:
                failures.append(
                    f"transition {entry['name']} (frame {entry['frame']}): "
                    f"{CRITICAL_COLUMN}={val} (expected 0)"
                )
        if max_missing != 0 and initial_missing == 0 and all(
            (e[CRITICAL_COLUMN] or 0) == 0 for e in at_transitions
        ):
            failures.append(
                f"{CRITICAL_COLUMN} nonzero on {len(nonzero)} frame(s), max={max_missing} "
                f"(first at frame {nonzero[0]['frame']})"
            )
        critical_blocks: dict[str, Any] = {
            "column_present": True,
            "initial_missing": initial_missing,
            "max_missing": max_missing,
            "nonzero_frame_count": len(nonzero),
            "nonzero_frames": nonzero[:15],
            "at_transitions": at_transitions,
            "ok": max_missing == 0,
        }
    else:
        critical_blocks = {
            "column_present": False,
            "ok": False,
        }

    # Startup and latency analysis.
    warmup_rows = rows[:warmup]
    steady_rows = rows[warmup:]
    steady_non_trans = [r for r in steady_rows if r["frame"] not in transition_frames]

    startup_info = {
        "open_to_first_submit_ms": round(rows[0]["startup_us"] / 1000.0, 3),
        "frame0_draw_ms": round(rows[0]["draw_us"] / 1000.0, 3),
        "frame0_retries": rows[0]["retries"],
        "warmup_frames": len(warmup_rows),
        "warmup_interval_max_ms": round(
            max((r["interval_us"] for r in warmup_rows[1:]), default=0) / 1000.0, 3
        ),
        "warmup_draw_max_ms": round(max(r["draw_us"] for r in warmup_rows) / 1000.0, 3),
        "warmup_retries": sum(r["retries"] for r in warmup_rows),
    }

    # Resources (memory, CPU, triangles).
    resources: dict[str, Any] = {
        "width": width,
        "height": height,
        "peak_rss_mib": round(max(r["peak_rss_bytes"] for r in rows) / 2**20, 2),
        "total_retries": sum(r["retries"] for r in rows),
    }
    if "rss_bytes" in rows[0] and steady_rows:
        resources["rss_mean_mib"] = round(mean(r["rss_bytes"] for r in steady_rows) / 2**20, 2)
    if "footprint_bytes" in rows[0]:
        resources["footprint_max_mib"] = round(
            max(r["footprint_bytes"] for r in rows) / 2**20, 2
        )
    if "cpu_us" in rows[0] and len(steady_rows) > 1:
        cpu_delta = rows[-1]["cpu_us"] - rows[warmup]["cpu_us"]
        wall_delta = sum(r["interval_us"] for r in rows[warmup + 1 :])
        if wall_delta > 0 and cpu_delta >= 0:
            resources["cpu_core_pct"] = round(100.0 * cpu_delta / wall_delta, 2)
    if "world_triangles" in rows[0] and steady_rows:
        resources["world_triangles_mean"] = round(mean(r["world_triangles"] for r in steady_rows))
        resources["world_triangles_max"] = max(r["world_triangles"] for r in steady_rows)
    if rows[0].get("submit_wait_ns", 0) and steady_rows:
        resources["submit_wait_p50_ms"] = round(
            median(r["submit_wait_ns"] for r in steady_rows) / 1e6, 3
        )

    # Top worst spikes for quick triage.
    worst_interval = [
        frame_snapshot(r)
        for r in sorted(rows[1:], key=lambda r: r["interval_us"], reverse=True)[:5]
    ]
    worst_draw = [
        frame_snapshot(r)
        for r in sorted(rows, key=lambda r: r["draw_us"], reverse=True)[:5]
    ]

    result: dict[str, Any] = {
        "passed": len(failures) == 0,
        "schema_ok": schema_ok,
        "failures": failures,
        "warnings": warnings,
        "frames": len(rows),
        "startup": startup_info,
        "steady_latency": latency_stats(steady_rows),
        "tick_continuity": tick_continuity,
        "critical_blocks": critical_blocks,
        "resources": resources,
        "worst_interval_frames": worst_interval,
        "worst_draw_frames": worst_draw,
    }
    if case.transitions:
        result["steady_non_transition_latency"] = latency_stats(steady_non_trans)
        result["transitions"] = transition_reports
        result["segments"] = segment_reports
    return result


def aggregate_case(
    case: CaseSpec,
    launch_flags: list[str],
    raw_runs: list[list[dict[str, int]]],
    analyses: list[dict[str, Any]],
    *,
    warmup: int,
) -> dict[str, Any]:
    all_passed = all(a["passed"] for a in analyses)
    open_ms = [a["startup"]["open_to_first_submit_ms"] for a in analyses if "startup" in a]
    steady_all = [row for rows in raw_runs for row in rows[warmup:]]
    steady_summary = latency_stats(steady_all)

    # For transition cases, also aggregate steady frames excluding transition frames.
    non_trans_summary: dict[str, Any] | None = None
    if case.transitions:
        non_trans_rows: list[dict[str, int]] = []
        for rows, ana in zip(raw_runs, analyses):
            t_frames = {
                int(t["actual_frame"])
                for t in ana.get("transitions", [])
                if t.get("matched") and t.get("actual_frame") is not None
            }
            non_trans_rows.extend(r for r in rows[warmup:] if r["frame"] not in t_frames)
        non_trans_summary = latency_stats(non_trans_rows)

    crit_present = all(a.get("critical_blocks", {}).get("column_present", False) for a in analyses)
    crit_max = (
        max(a["critical_blocks"]["max_missing"] for a in analyses) if crit_present else None
    )
    crit_nonzero = (
        sum(a["critical_blocks"]["nonzero_frame_count"] for a in analyses)
        if crit_present
        else None
    )
    crit_ok = crit_present and crit_max == 0

    all_failures = [
        f"run {idx}: {msg}"
        for idx, ana in enumerate(analyses, start=1)
        for msg in ana["failures"]
    ]
    all_warnings = [
        f"run {idx}: {msg}"
        for idx, ana in enumerate(analyses, start=1)
        for msg in ana["warnings"]
    ]

    first_valid = next((a for a in analyses if "resources" in a), None)
    summary: dict[str, Any] = {
        "name": case.name,
        "label": case.label,
        "config": {
            "preset": case.preset,
            "seek": case.seek,
            "camera": case.camera,
            "real_clock": case.real_clock,
            "has_transitions": bool(case.transitions),
            "launch_flags": launch_flags,
        },
        "repeats": len(analyses),
        "passed": all_passed,
        "failures": all_failures,
        "warnings": all_warnings,
        "startup": {
            "open_to_first_submit_ms": open_ms,
            "open_p50_ms": round(percentile(open_ms, 0.50), 3) if open_ms else 0.0,
            "open_max_ms": round(max(open_ms), 3) if open_ms else 0.0,
        },
        "steady_latency": steady_summary,
        "tick_continuity_ok": all(
            a.get("tick_continuity", {}).get("ok", a.get("tick_continuity", {}).get("all_segments_ok", False))
            for a in analyses
        ),
        "critical_blocks": {
            "column_present": crit_present,
            "max_missing": crit_max,
            "nonzero_frame_count": crit_nonzero,
            "ok": crit_ok,
        },
        "peak_rss_mib": max(
            (a["resources"]["peak_rss_mib"] for a in analyses if "resources" in a),
            default=0.0,
        ),
        "total_retries": sum(
            a["resources"]["total_retries"] for a in analyses if "resources" in a
        ),
        "width": first_valid["resources"]["width"] if first_valid else None,
        "height": first_valid["resources"]["height"] if first_valid else None,
        "runs": analyses,
    }
    if non_trans_summary is not None:
        summary["steady_non_transition_latency"] = non_trans_summary
    return summary


def compare_baseline(baseline: dict[str, Any], current: dict[str, Any], output: Path) -> None:
    for key in ("requested_hz", "warmup_frames", "expected_frames"):
        if baseline.get(key) != current.get(key):
            raise ValueError(
                f"Baseline mismatch for {key}: {baseline.get(key)} != {current.get(key)}"
            )
    rows: list[tuple[Any, ...]] = []
    for name, before in baseline.get("cases", {}).items():
        if name not in current.get("cases", {}):
            continue
        after = current["cases"][name]
        b_lat = before.get("steady_non_transition_latency") or before.get("steady_latency", {})
        a_lat = after.get("steady_non_transition_latency") or after.get("steady_latency", {})
        pairs = [
            ("open_p50_ms", before["startup"]["open_p50_ms"], after["startup"]["open_p50_ms"]),
            ("interval_p50_ms", b_lat.get("interval_p50_ms", 0), a_lat.get("interval_p50_ms", 0)),
            ("interval_p95_ms", b_lat.get("interval_p95_ms", 0), a_lat.get("interval_p95_ms", 0)),
            ("interval_max_ms", b_lat.get("interval_max_ms", 0), a_lat.get("interval_max_ms", 0)),
            ("slow_pct", b_lat.get("slow_pct", 0), a_lat.get("slow_pct", 0)),
            ("draw_p50_ms", b_lat.get("draw_p50_ms", 0), a_lat.get("draw_p50_ms", 0)),
            ("draw_p95_ms", b_lat.get("draw_p95_ms", 0), a_lat.get("draw_p95_ms", 0)),
            ("peak_rss_mib", before.get("peak_rss_mib", 0), after.get("peak_rss_mib", 0)),
        ]
        for metric, b_val, a_val in pairs:
            rows.append(
                (
                    name,
                    metric,
                    b_val,
                    a_val,
                    round(a_val - b_val, 3),
                    b_lat.get("samples", 0),
                    a_lat.get("samples", 0),
                )
            )
    if not rows:
        raise ValueError("No common cases found between baseline and current run")
    with (output / "delta.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            ("case", "metric", "before", "after", "delta", "samples_before", "samples_after")
        )
        writer.writerows(rows)


def render_markdown(summary: dict[str, Any]) -> str:
    lines: list[str] = []
    status_badge = "PASS" if summary["overall_pass"] else "FAIL"
    lines.append(f"# SkyArc Streaming Verification Report ({status_badge})")
    lines.append("")
    lines.append(f"- Mode: `{summary['mode']}`")
    if summary.get("simulator"):
        lines.append(f"- Simulator: `{summary['simulator']}` (`{summary.get('runtime', '')}`)")
    if summary.get("app_version"):
        lines.append(
            f"- App: `v{summary['app_version']}` (build `{summary.get('app_build', '—')}`)"
        )
    lines.append(
        f"- Settings: `{summary['requested_hz']} Hz`, `repeat={summary['repeat']}`, "
        f"`warmup={summary['warmup_frames']}`, `expected_frames={summary['expected_frames']}`, "
        f"`visibility={summary['visibility']}`"
    )
    lines.append("")
    lines.append("## Case Summary")
    lines.append("")
    lines.append(
        "| Case | Status | Open p50 (ms) | Interval p50 / p95 / max (ms) | Draw p50 / p95 (ms) | "
        "Slow >50ms | Retries | Tick | Critical Missing | Peak RSS (MiB) |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---:|---|---:|---:|")
    for name, c in summary["cases"].items():
        lat = c.get("steady_non_transition_latency") or c["steady_latency"]
        crit = c["critical_blocks"]
        crit_str = (
            f"OK (0)"
            if crit["ok"]
            else (
                "N/A" if str(summary.get("app_build")) in ("130", "131", "132", "133", "134", "135", "136", "137", "138", "139", "140") else "MISSING COL"
                if not crit["column_present"]
                else f"FAIL (max={crit['max_missing']}, n={crit['nonzero_frame_count']})"
            )
        )
        tick_str = "OK" if c["tick_continuity_ok"] else "FAIL"
        lines.append(
            f"| `{name}` | **{'PASS' if c['passed'] else 'FAIL'}** | "
            f"{c['startup']['open_p50_ms']:.1f} | "
            f"{lat.get('interval_p50_ms', 0):.1f} / {lat.get('interval_p95_ms', 0):.1f} / "
            f"{lat.get('interval_max_ms', 0):.1f} | "
            f"{lat.get('draw_p50_ms', 0):.2f} / {lat.get('draw_p95_ms', 0):.2f} | "
            f"{lat.get('slow_pct', 0):.2f}% | "
            f"{c['total_retries']} | {tick_str} | {crit_str} | {c['peak_rss_mib']:.1f} |"
        )

    # Transition breakdown tables if any transition cases were run.
    for name, c in summary["cases"].items():
        if not c["config"]["has_transitions"] or not c["runs"]:
            continue
        lines.append("")
        lines.append(f"## Transition Breakdown: `{name}` (Run 1)")
        lines.append("")
        lines.append(
            "| Transition | Frame (Exp->Act) | Preset | Period | Tick (Before->After) | "
            "dt Zeroed | Interval (ms) | Draw (ms) | Retries | critical_missing |"
        )
        lines.append("|---|---|---|---|---|---|---:|---:|---:|---:|")
        for t in c["runs"][0].get("transitions", []):
            if not t.get("matched"):
                lines.append(
                    f"| `{t['name']}` | {t['expected_frame']}->MISSING | "
                    f"->{t['expected_preset']} | ->{t['expected_period']} | — | — | — | — | — | — |"
                )
            else:
                lines.append(
                    f"| `{t['name']}` | {t['expected_frame']}->{t['actual_frame']} | "
                    f"{t['from_preset']}->{t['to_preset']} | {t['from_period']}->{t['to_period']} | "
                    f"{t['tick_before']}->{t['tick_after']} | "
                    f"{'yes' if t['post_load_dt_zeroed'] else 'no'} | "
                    f"{t['transition_interval_ms']:.1f} | {t['transition_draw_ms']:.2f} | "
                    f"{t['transition_retries']} | {t.get(CRITICAL_COLUMN, '—')} |"
                )

    if summary["failures"]:
        lines.append("")
        lines.append("## Failures")
        lines.append("")
        for item in summary["failures"]:
            lines.append(f"- {item}")

    warnings = [
        f"{name}: {w}"
        for name, c in summary["cases"].items()
        for w in c.get("warnings", [])
    ]
    if warnings:
        lines.append("")
        lines.append("## Warnings")
        lines.append("")
        for item in warnings:
            lines.append(f"- {item}")

    lines.append("")
    return "\n".join(lines)


def print_console_summary(summary: dict[str, Any]) -> None:
    print("")
    print(f"=== Streaming Verification: {'PASS' if summary['overall_pass'] else 'FAIL'} ===")
    for name, c in summary["cases"].items():
        lat = c.get("steady_non_transition_latency") or c["steady_latency"]
        crit = c["critical_blocks"]
        crit_label = (
            "0"
            if crit["ok"]
            else ("MISSING_COL" if not crit["column_present"] else f"max={crit['max_missing']}")
        )
        print(
            f"  [{'PASS' if c['passed'] else 'FAIL'}] {name:22s} "
            f"open={c['startup']['open_p50_ms']:6.1f}ms  "
            f"int(p50/p95/max)={lat.get('interval_p50_ms', 0):5.1f}/"
            f"{lat.get('interval_p95_ms', 0):5.1f}/{lat.get('interval_max_ms', 0):6.1f}ms  "
            f"draw(p50/p95)={lat.get('draw_p50_ms', 0):4.2f}/{lat.get('draw_p95_ms', 0):4.2f}ms  "
            f"tick={'OK' if c['tick_continuity_ok'] else 'FAIL':4s}  "
            f"crit={crit_label}"
        )
        for err in c["failures"]:
            print(f"         ERROR: {err}")
        for warn in c["warnings"]:
            print(f"         WARN:  {warn}")


def resolve_cases(raw_choices: list[str] | None, *, force_real_clock: bool) -> list[CaseSpec]:
    if not raw_choices:
        names = list(DEFAULT_CASE_NAMES)
    else:
        tokens: list[str] = []
        for entry in raw_choices:
            tokens.extend(t.strip() for t in entry.split(",") if t.strip())
        names = []
        for tok in tokens:
            if tok == "default":
                for d in DEFAULT_CASE_NAMES:
                    if d not in names:
                        names.append(d)
            elif tok == "all":
                for k in CASES:
                    if k not in names:
                        names.append(k)
            elif tok in CASES:
                if tok not in names:
                    names.append(tok)
            else:
                valid = ", ".join(["default", "all", *CASES.keys()])
                raise SystemExit(f"Unknown case {tok!r}. Valid choices: {valid}")
    selected: list[CaseSpec] = []
    for name in names:
        spec = CASES[name]
        if force_real_clock and not spec.real_clock:
            flags = tuple(
                [*spec.flags, "--stream-real-clock"]
                if "--stream-real-clock" not in spec.flags
                else list(spec.flags)
            )
            spec = replace(spec, flags=flags, real_clock=True)
        selected.append(spec)
    return selected


def discover_csv_files(output_dir: Path, case_name: str) -> list[Path]:
    pattern = re.compile(rf"^{re.escape(case_name)}-(\d+)\.csv$")
    matched: list[tuple[int, Path]] = []
    if output_dir.is_dir():
        for entry in output_dir.iterdir():
            m = pattern.match(entry.name)
            if m and entry.is_file():
                matched.append((int(m.group(1)), entry))
    matched.sort(key=lambda pair: pair[0])
    return [p for _, p in matched]


def print_case_list() -> None:
    print("Available streaming verification cases:")
    for name, spec in CASES.items():
        tag = "default" if spec.default_enabled else "extra"
        flags_str = " ".join(spec.flags) if spec.flags else "(none)"
        print(
            f"  {name:22s} [{tag:7s}] preset={spec.preset:<2d} seek={spec.seek:<4d} "
            f"flags={flags_str}"
        )
        print(f"    {spec.label}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="SkyArc iPhone simulator streaming verification tool.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "output_pos",
        nargs="?",
        type=Path,
        help=f"Optional output directory (overrides --output; default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Output directory for raw CSVs and reports (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--app",
        type=Path,
        help="Path to native SkyArc iPhone simulator .app bundle (required unless --analyze-only)",
    )
    parser.add_argument(
        "--device",
        type=str,
        default=None,
        help="Booted iPhone simulator UDID (defaults to IOS_SIM env var)",
    )
    parser.add_argument(
        "-c",
        "--cases",
        action="append",
        help=(
            "Comma-separated or repeated case names to run "
            "(default: 6 core cases; use 'all' to include transitions_real_clock; "
            "see --list-cases)"
        ),
    )
    parser.add_argument(
        "--list-cases",
        action="store_true",
        help="Print all available verification cases and exit",
    )
    parser.add_argument(
        "--repeat",
        type=int,
        default=1,
        help="Iterations per case (1..20, default: 1)",
    )
    parser.add_argument(
        "--hz",
        type=int,
        choices=(30, 60),
        default=30,
        help="Simulator CADisplayLink target rate (default: 30)",
    )
    parser.add_argument(
        "--visibility",
        type=int,
        choices=range(4),
        default=0,
        help="Visibility preset: 0 weather, 1 16km, 2 8km, 3 3.5km (default: 0)",
    )
    parser.add_argument(
        "--no-edge-aa",
        action="store_true",
        help="Pass --no-edge-aa to the simulator app",
    )
    parser.add_argument(
        "--real-clock",
        action="store_true",
        help="Force --stream-real-clock on all selected cases",
    )
    parser.add_argument(
        "--skip-install",
        action="store_true",
        help="Skip `xcrun simctl install` and reuse currently installed simulator app",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=120,
        help="Seconds to wait per run for diagnostic CSV output (default: 120)",
    )
    parser.add_argument(
        "--expected-frames",
        type=int,
        default=DEFAULT_EXPECTED_FRAMES,
        help=f"Expected row count per CSV (default: {DEFAULT_EXPECTED_FRAMES})",
    )
    parser.add_argument(
        "--baseline",
        type=Path,
        help="Baseline report directory containing summary.json to emit delta.csv",
    )
    parser.add_argument(
        "--analyze-only",
        action="store_true",
        help="Analyze existing `<case>-<n>.csv` files in the output directory without touching any simulator",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="Abort immediately after the first failing case instead of completing the suite",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_cases:
        print_case_list()
        return 0

    output_dir: Path = args.output_pos if args.output_pos is not None else args.output
    if not 1 <= args.repeat <= 20:
        parser.error("--repeat must be in 1..20")
    if args.expected_frames <= WARMUP:
        parser.error(f"--expected-frames must be > {WARMUP}")

    baseline: dict[str, Any] | None = None
    if args.baseline:
        if output_dir.resolve() == args.baseline.resolve():
            parser.error("Output directory would overwrite --baseline")
        baseline = json.loads((args.baseline / "summary.json").read_text(encoding="utf-8"))

    if args.analyze_only:
        if not output_dir.is_dir():
            raise SystemExit(f"--analyze-only directory does not exist: {output_dir}")
        if args.cases:
            selected_cases = resolve_cases(args.cases, force_real_clock=args.real_clock)
        else:
            discovered = [
                name for name in CASES if discover_csv_files(output_dir, name)
            ]
            if not discovered:
                raise SystemExit(
                    f"No `<case>-<n>.csv` files found in {output_dir}. "
                    "Pass --cases or check the directory."
                )
            selected_cases = resolve_cases(discovered, force_real_clock=args.real_clock)

        metadata: dict[str, Any] = {
            "mode": "analyze-only",
            "requested_hz": args.hz,
            "repeat": args.repeat,
            "warmup_frames": WARMUP,
            "expected_frames": args.expected_frames,
            "visibility": args.visibility,
            "no_edge_aa": args.no_edge_aa,
            "force_real_clock": args.real_clock,
        }
        prior_summary = output_dir / "summary.json"
        if prior_summary.is_file():
            try:
                old = json.loads(prior_summary.read_text(encoding="utf-8"))
                for key in ("runtime", "simulator", "udid", "app_version", "app_build"):
                    if key in old:
                        metadata[key] = old[key]
            except Exception:
                pass

        case_summaries: dict[str, Any] = {}
        dims: set[tuple[int, int]] = set()
        for case in selected_cases:
            files = discover_csv_files(output_dir, case.name)
            if not files:
                raise SystemExit(f"Missing CSV files for case {case.name!r} in {output_dir}")
            launch_flags = build_launch_flags(
                case,
                hz=args.hz,
                visibility=args.visibility,
                no_edge_aa=args.no_edge_aa,
                force_real_clock=args.real_clock,
            )
            raw_runs: list[list[dict[str, int]]] = []
            analyses: list[dict[str, Any]] = []
            for path in files:
                headers, rows = parse_csv(path.read_text(encoding="utf-8"))
                analysis = analyze_run(
                    rows,
                    headers,
                    case,
                    hz=args.hz,
                    expected_frames=args.expected_frames,
                    warmup=WARMUP,
                    legacy_loading=str(metadata.get("app_build")) in ("130", "131", "132", "133", "134", "135", "136", "137", "138", "139", "140"),
                )
                if rows:
                    dims.add((rows[0]["width"], rows[0]["height"]))
                raw_runs.append(rows)
                analyses.append(analysis)
            case_summaries[case.name] = aggregate_case(
                case, launch_flags, raw_runs, analyses, warmup=WARMUP
            )
        metadata["repeat"] = max((c["repeats"] for c in case_summaries.values()), default=0)
    else:
        if not args.app:
            parser.error("--app is required unless --analyze-only is set")
        selected_cases = resolve_cases(args.cases, force_real_clock=args.real_clock)
        device = args.device or os.environ.get("IOS_SIM")
        metadata = runtime(device)
        plist_path = args.app / "Info.plist"
        if not plist_path.is_file():
            parser.error(f"Missing Info.plist in --app bundle: {args.app}")
        plist = plistlib.loads(plist_path.read_bytes())
        if (
            plist.get("CFBundleIdentifier") != BUNDLE
            or "iPhoneSimulator" not in plist.get("CFBundleSupportedPlatforms", ())
        ):
            parser.error("--app must be the native SkyArc iPhone simulator build")

        output_dir.mkdir(parents=True, exist_ok=True)
        if not args.skip_install:
            print(f"Installing {args.app} onto {metadata['simulator']} ({device})...", flush=True)
            sim("install", device, str(args.app.resolve()))
        data_dir = Path(sim("get_app_container", device, BUNDLE, "data")) / "Documents"

        metadata.update(
            {
                "mode": "simulator",
                "app_version": plist.get("CFBundleShortVersionString", ""),
                "app_build": plist.get("CFBundleVersion", ""),
                "requested_hz": args.hz,
                "repeat": args.repeat,
                "warmup_frames": WARMUP,
                "expected_frames": args.expected_frames,
                "visibility": args.visibility,
                "no_edge_aa": args.no_edge_aa,
                "force_real_clock": args.real_clock,
            }
        )

        raw_batches: dict[str, list[list[dict[str, int]]]] = {c.name: [] for c in selected_cases}
        analysis_batches: dict[str, list[dict[str, Any]]] = {c.name: [] for c in selected_cases}
        flags_by_case: dict[str, list[str]] = {}
        dims = set()

        aborted = False
        for iteration in range(1, args.repeat + 1):
            for case in selected_cases:
                launch_flags = build_launch_flags(
                    case,
                    hz=args.hz,
                    visibility=args.visibility,
                    no_edge_aa=args.no_edge_aa,
                    force_real_clock=args.real_clock,
                )
                flags_by_case[case.name] = launch_flags
                print(
                    f"[{iteration}/{args.repeat}] Running {case.name} "
                    f"(preset={case.preset}, seek={case.seek}, flags={' '.join(launch_flags)})...",
                    flush=True,
                )
                raw = run_case(device, data_dir, case, launch_flags, timeout=args.timeout)
                csv_path = output_dir / f"{case.name}-{iteration}.csv"
                csv_path.write_text(raw, encoding="utf-8")
                headers, rows = parse_csv(raw)
                analysis = analyze_run(
                    rows,
                    headers,
                    case,
                    hz=args.hz,
                    expected_frames=args.expected_frames,
                    warmup=WARMUP,
                    legacy_loading=str(metadata.get("app_build")) in ("130", "131", "132", "133", "134", "135", "136", "137", "138", "139", "140"),
                )
                if rows:
                    dims.add((rows[0]["width"], rows[0]["height"]))
                raw_batches[case.name].append(rows)
                analysis_batches[case.name].append(analysis)
                lat = analysis.get("steady_non_transition_latency") or analysis["steady_latency"]
                crit = analysis["critical_blocks"]
                print(
                    f"  -> {'PASS' if analysis['passed'] else 'FAIL'} "
                    f"open={analysis['startup']['open_to_first_submit_ms']:.1f}ms "
                    f"int_p95={lat.get('interval_p95_ms', 0):.1f}ms "
                    f"draw_p95={lat.get('draw_p95_ms', 0):.2f}ms "
                    f"crit_ok={crit['ok'] if crit['column_present'] else 'N/A'}",
                    flush=True,
                )
                if not analysis["passed"] and args.fail_fast:
                    aborted = True
                    break
            if aborted:
                break

        case_summaries = {
            case.name: aggregate_case(
                case,
                flags_by_case[case.name],
                raw_batches[case.name],
                analysis_batches[case.name],
                warmup=WARMUP,
            )
            for case in selected_cases
            if analysis_batches[case.name]
        }

    suite_failures: list[str] = []
    if len(dims) > 1:
        suite_failures.append(
            f"Simulator surface resolution changed across cases: {sorted(dims)}"
        )
    for name, c in case_summaries.items():
        for err in c["failures"]:
            suite_failures.append(f"{name}: {err}")

    metadata.update(
        {
            "cases_selected": list(case_summaries.keys()),
            "overall_pass": len(suite_failures) == 0,
            "failures": suite_failures,
            "notes": (
                "SkyArc simulator streaming verification. Interval is wall time between "
                "successful draw starts; draw is host time in arcgame_draw. critical_missing "
                "records missing critical terrain tiles at each load completion."
            ),
            "cases": case_summaries,
        }
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "summary.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (output_dir / "report.md").write_text(render_markdown(metadata), encoding="utf-8")
    if baseline is not None:
        compare_baseline(baseline, metadata, output_dir)

    print_console_summary(metadata)
    print(f"\nSaved raw CSVs, summary.json and report.md in: {output_dir}")
    return 0 if metadata["overall_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
