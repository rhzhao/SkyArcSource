"""Small analytical traces only. Tests do not use a device, external files or a test framework."""
import csv
import io
import math
from pathlib import Path
from unittest.mock import patch
import contextlib

import diagnose
from intake import INTS, FLOATS

PRIVATE = 1791109273746375027
BASE = 867530.9
FIELDS = ["skyarc_v2", "event", *INTS, *FLOATS, "future_value"]


def make(p, s=None, yaw=lambda t: 0., body=lambda t: 0., speed=200., session=PRIVATE, build=340):
    steps = p if s is None else s
    assert len(steps) == len(p)
    rows = []
    shown, sim = BASE, 0.
    for i, (dp, ds) in enumerate([(0., 0.), *zip(p, steps)], 1):
        shown += dp / 1000.
        sim += ds / 1000.
        angle = math.radians(yaw(sim))
        body_angle = math.radians(body(sim)) * .5
        tick = math.floor(sim * 120)
        start = shown - .050
        r = dict.fromkeys(FIELDS, 0)
        r.update(skyarc_v2="0.10.92", build=build, session_ns=session, attempt=i, submission=i,
                 segment=1, event="submitted", live=1, aircraft=7, quality=1, t2=1, rt=1,
                 w=1536, h=1081, out_w=2853, out_h=2007, target_s=start+.014, callback_s=start-.001,
                 begin_s=start, elapsed_ms=(shown-BASE)*1000., cpu_end_s=start+.006,
                 acquire_s=start+.001, acquired_s=start+.005, commit_s=start+.0055,
                 sim_end_s=start+.0003, gpu_start_s=shown-.019, gpu_end_s=shown-.002,
                 complete_cb_s=shown-.001, present_s=shown, present_cb_s=shown+.0005,
                 received=1, completed=1, status=4, wait_ms=4., work_ms=2., wall_ms=dp,
                 step_ms=ds, raw_ms=ds, sim_s=sim, tick=tick+1, prior_tick=tick, blend=sim*120-tick,
                 x=speed*sim, vx=speed, eye_y=3., eye_z=25., look_x=math.sin(angle), look_z=-math.cos(angle),
                 up_y=1., qy=math.sin(body_angle), qw=math.cos(body_angle), future_value="private_identity")
        rows.append(r)
    return rows


def csv_bytes(rows, fields=FIELDS, legacy=False, tail=b""):
    f = io.StringIO()
    if legacy:
        fields = ["skyarc_v1", *[k for k in fields if k not in
                  ("skyarc_v2", "session_ns", "history", "clock", "camera_fix", "input_source",
                   "received", "completed", "prior_tick", "raw_ms", "phase_ms")]]
        rows = [dict(r, skyarc_v1=r["skyarc_v2"]) for r in rows]
    out = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
    return f.getvalue().encode() + tail


def source(files):
    return patch("intake.open_input", side_effect=lambda path: io.BytesIO(files[str(path)]))


def analyze(*parts, arc07=False):
    files = {f"private_user/frames-v2-{i}.csv": part if isinstance(part, bytes) else csv_bytes(part)
             for i, part in enumerate(parts)}
    with source(files):
        return diagnose.analyze(list(files), arc07)


def command(part, *args):
    path = "private_user/frames-v2-1.csv"
    stdout, stderr = io.StringIO(), io.StringIO()
    with source({path: part}), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = diagnose.main([path, *args])
    return code, stdout.getvalue(), stderr.getvalue()
