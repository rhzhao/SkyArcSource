"""Compare complete paired GP219v1+F3CITYv1 captures. Diagnostic evidence only."""
from hashlib import sha256
from pathlib import Path
import re
import struct
import zlib

import numpy as np

import probe
from hit_guard import EFFECTS, SITES, require

SIZES = ((1536, 1081), (2853, 2007))
LIBS = ("hardware", "daylight", "clear_dusk", "nocturnal")
TICKS = (150, 264, 429, 504, 549)


def _plane(path, header, w, h, digest):
    with path.open("rb") as f:
        require(f.readline(1024) == header, f"{path}: header mismatch")
        payload = f.read(w*h*8)
        trailer = f.read(5)
        require(len(payload) == w*h*8 and trailer == struct.pack("<I", zlib.crc32(payload)),
                f"{path}: CRC or byte count")
    sha = sha256(header)
    sha.update(payload)
    sha.update(trailer)
    require(sha.hexdigest() == digest, f"{path}: capture fingerprint mismatch")
    return np.frombuffer(payload, dtype="<u4").reshape(h, w, 2)


def validate_planes(gp, city, reach):
    require(gp.shape == city.shape and gp.ndim == 3 and gp.shape[2] == 2
            and gp.size > 0 and gp.dtype == city.dtype == np.dtype("<u4"), "bad capture layout")
    code, dist = gp[..., 0], gp[..., 1].view("<f4")
    route, d = city[..., 0], city[..., 1].view("<f4")
    winner = (code >> 24) & 7
    site = (route >> 24) & 7
    water = (code & 0x08000000) != 0
    primitive, candidate = code & 0xffffff, route & 0xffffff
    # Every internal pixel is present, including no-ray. View bit must be zero
    # for the opaque main-view replay. A C-plane zero ID with d>0 is valid.
    def guard(ok, message):
        if not ok.all():
            y, x = np.argwhere(~ok)[0]
            raise ValueError(f"{message} at {x},{y}")
    guard(((code >> 28) == 14) & (winner != 7) & ((route >> 27) == 24)
          & (site < len(SITES)), "unwritten, mirror, overflow or ambiguous")
    guard(((winner == 0) == (site == 0)) & (water == (site >= 3)), "receiver/water")
    guard(np.isfinite(dist) & np.isfinite(d) & (dist <= 12600), "bad distance")
    guard(np.where(winner < 2, (primitive == 0) & (gp[..., 1] == 0), dist > 0), "ID on empty ray")
    require(isinstance(reach, np.ndarray) and reach.shape == site.shape and reach.dtype == np.dtype("<f4"),
            "missing registered per-pixel reach")
    guard(np.where(site == 0, reach.view("<u4") == 0,
                   np.where(site == 6, reach == 850, (reach >= 500) & (reach <= 1100))), "invalid reach")
    guard(~((d >= np.float32(.11 - 1e-6)) & (d < np.float32(.11))),
          "hardware 0.11 undershoot requires review")
    guard(np.where(d == 0, (candidate == 0) & (city[..., 1] == 0),
                   (d >= np.float32(.11)) & (d < reach)), "bad city payload")
    guard((site != 6) | (winner == 1) | (winner == 5), "night water winner")
    guard((winner < 2) | (winner > 4) | (dist >= np.float32(.035)), "air distance")
    guard((winner >= 5) | (d == 0), "city candidate lost")
    guard((winner != 5) | ((candidate == primitive) & (city[..., 1] == gp[..., 1])), "city winner")
    overshoot = ((winner == 6) & (d > 6) & (d < np.float32(6.001)) &
                 (dist > d) & (dist <= np.float32(6.001)))
    guard(~overshoot, "hardware 6.001 overshoot requires review")
    guard((winner != 6) | ((dist >= 6) & ((d == 0) | ((d > 6) & (dist <= d)))), "terrain bound")
    return np.bincount(winner.ravel(), minlength=7).tolist()


def expected_lib(common):
    """Registered full-flight survey/Nora routes only, not map or mixed PSOs."""
    _required(common, ("quality", "period", "weather"), "route")
    q, period, weather = (common[k] for k in ("quality", "period", "weather"))
    require(type(q) is int and q in (1, 2) and type(period) is int and 0 <= period <= 3
            and type(weather) is int and weather >= 0, "invalid quality/period/weather")
    clear = weather == 0
    if "climate" in common or "atmosphere" in common:
        uniforms = (common.get("climate"), common.get("atmosphere"))
        require(all(type(v) in (int, float) and 0 <= v <= np.finfo(np.float32).max for v in uniforms),
                "incomplete weather uniforms")
        clear = uniforms == (0, 0)
        require(clear == (weather == 0), "inconsistent weather uniforms")
    return 1 if q == 2 else (2, 3 if clear else 2, 1, 4)[period]


def _required(data, keys, context):
    require(type(data) is dict and all(k in data for k in keys), "missing " + context)


def _metadata(record, shot, *, loads=False):
    """Check each arm independently, even when both carry the same bad fields."""
    _required(record, ("common", "frames", "run", "arm", "requested", "payload", "target_arm",
                       "lib", "files", "library_sha256"), "GP record field")
    _required(record["frames"], (shot,), "shot")
    frame, common = record["frames"][shot], record["common"]
    suffixes = (".f3load", ".f3read") if loads else (".gp219", ".f3city")
    _required(record["files"], tuple(shot+s for s in suffixes), "plane fingerprint")
    _required(frame, ("frame", "camera", "published", "snapshot", "reach"), "frame field")
    _required(frame["published"], EFFECTS, "publication")
    _required(common, ("quality", "period", "weather", "rt", "fx", "input", "output", "package",
                       "build", "resources", "device", "os", "scene", "aircraft", "replay"), "common field")
    require(type(record["lib"]) is int and type(record["run"]) is str and record["run"].strip(),
            "invalid GP identity")
    require(type(common["package"]) is str and re.fullmatch("[0-9a-f]{64}", common["package"])
            and type(common["build"]) is int and common["build"] > 0, "missing diagnostic package identity")
    for key in ("device", "os", "scene", "aircraft", "replay"):
        require(type(common[key]) is str and common[key].strip(), "empty " + key)
    tick = frame["frame"]
    require((type(tick) is int and tick >= 0) or (type(tick) is str and tick.strip()), "invalid frame")
    cam = frame["camera"]
    require((type(cam) is str and cam.strip()) or (type(cam) in (dict, list) and cam), "invalid camera")
    lib = expected_lib(common)
    q = common["quality"]
    for key, expected in (("rt", 1), ("fx", int(q == 1))):
        require(type(common[key]) in (bool, int) and common[key] == expected, "wrong " + key)
    for key, size in (("input", SIZES[q-1]), ("output", SIZES[1])):
        values = common[key]
        require(type(values) is list and values == list(size) and all(type(x) is int for x in values),
                "wrong " + key + " dimensions")
    return lib


def load_pair(path, shot, record, arm, snapshot, *, loads=False):
    """Positive records only. The expected snapshot is external."""
    return _read_pair(path,shot,record,arm,snapshot,loads=loads,fault=None)


def _read_pair(path, shot, record, arm, snapshot, *, loads, fault):
    """Private parser. A negative may only be inspected by binding.verify_fault."""
    registered_lib = _metadata(record, shot, loads=loads)
    ext, side, first, second = ((".f3load", ".f3read", "F3LOADv1", "F3READv1") if loads else
                                (".gp219", ".f3city", "GP219v1", "F3CITYv1"))
    path = Path(path)
    require(path.suffix == ext and (path.parent / (shot.split("/")[-1]+ext)) == path,
            "wrong shot filename")
    with path.open("rb") as f:
        header = f.readline(1024)
    tag, w, h, serial, sid, period, t, lib, sha, res, nora, cold, run = header.decode("ascii").split()
    w, h, serial, sid, period, lib, nora = map(int, (w, h, serial, sid, period, lib, nora))
    require(header.endswith(b"\n") and tag == first and cold == "0" and nora in (0, 1)
            and (w,h) in SIZES and 1 <= lib <= 4 and 0 <= period <= 3 and serial > 0
            and re.fullmatch("[A-Za-z0-9-]{1,48}", run) and re.fullmatch("[0-9a-f]{16}", res)
            and np.isfinite(float(t)), "wrong capture header")
    require(record["common"]["quality"] == SIZES.index((w,h)) + 1, "quality/size mismatch")
    require(lib == registered_lib, "wrong library for quality/period/weather")
    if nora:
        east = shot.startswith("GP-East/")
        require(period < 2 and 1 <= sid <= 5, "bad Nora header")
        if east:
            require(550 <= serial < 580 and serial != 565 and sid == 4 and
                    shot == f"GP-East/frame-{serial:04d}", "east window mismatch")
        else:
            require(shot == f"Nora-{sid:02d}" and serial == TICKS[sid-1]+61, "Nora ID mismatch")
        require(abs(float(t) - (serial-61)/30) < .00001, "Nora time mismatch")
    else:
        require(shot == f"{sid:02d}" and (sid-1)//14 == period, "survey mismatch")
    libname = LIBS[lib-1]
    original = (probe.D / "baseline/A1" / (libname+".metal")).read_text()
    import payload
    if fault is not None:
        require(loads and fault in payload.FAULTS.get(arm,()) and record.get("fault") == fault,
                "unregistered fault")
    else:
        require("fault" not in record,"control cannot be positive evidence")
    text = payload.source(original, arm, fault) if loads else probe.diagnostic(original, arm)
    expected = sha256(text.encode()).hexdigest()
    common = record["common"]
    frame = record["frames"][shot]
    require(record["requested"] == record["arm"] == "GP" and run == record["run"]
            and sha == record["library_sha256"] == expected and res == common["resources"]
            and common["period"] == period and common["input"] == [w,h] and common["rt"] in (1, True)
            and record["target_arm"] == arm and record["payload"] == ("F3-LOAD" if loads else "M5-ID") and record["lib"] == lib,
            "unregistered or wrong F3 diagnostic arm")
    require((type(snapshot) is int and snapshot >= 0 or type(snapshot) is str and snapshot.strip())
            and frame.get("camera") not in (None, "", {}) and frame.get("frame") is not None
            and frame["snapshot"] == snapshot and type(frame["snapshot"]) is type(snapshot)
            and all(frame["published"].get(k) == snapshot and
                    type(frame["published"].get(k)) is type(snapshot) for k in EFFECTS),
            "missing or mixed frame publication")
    gp = _plane(path, header, w, h, record["files"][shot+ext])
    city = _plane(path.with_suffix(side), header.replace((first+" ").encode(), (second+" ").encode(), 1), w, h,
                  record["files"][shot+side])
    counts = None if loads else validate_planes(gp, city, frame["reach"])
    if nora:
        require(frame["frame"] == serial - 61, "wrong recorded frame")
    return (serial, sid, period, float(t), lib, nora), gp, city, counts


def _compare_raw(shot, snapshot, a, b, candidate):
    """a,b are (path, M5 record). Require an explicit A vs one candidate."""
    require(candidate in probe._F["GP_MODES"][1:], "expected a candidate")
    left, right = a[1], b[1]
    for record in (left, right):
        _metadata(record, shot)
    require(left["run"] != right["run"], "repeated run")
    require(left["common"]["package"] != right["common"]["package"], "duplicate GP package")
    for k in ("climate", "atmosphere"):
        require(left["common"].get(k) == right["common"].get(k), "capture mismatch: " + k)
    for k in ("build", "device", "os", "quality", "scene", "weather", "rt", "fx", "aircraft", "replay",
              "resources", "input", "output", "period"):
        require(left["common"][k] == right["common"][k], "capture mismatch: " + k)
    for k in ("frame", "camera"):
        require(left["frames"][shot][k] == right["frames"][shot][k], "frame mismatch: " + k)
    meta, gp, city, counts = load_pair(a[0], shot, left, "off", snapshot)
    other, gp_b, city_b, _ = load_pair(b[0], shot, right, candidate, snapshot)
    require(meta == other, "shot metadata mismatch")
    for name, x, y in (("M5-ID", gp, gp_b), ("F3CITY", city, city_b)):
        delta = (x != y).any(axis=2)
        if delta.any():
            row, col = np.argwhere(delta)[0]
            raise ValueError(f"{shot} {name} mismatch at {col},{row}: {x[row,col]} vs {y[row,col]}")
    require(np.array_equal(left["frames"][shot]["reach"], right["frames"][shot]["reach"]),
            "registered reach mismatch")
    return {"diagnostic_only": True, "release_approved": False, "shot": shot, "winners": counts,
            "scope": "hardware winners only", "material_identity_proven": False}


def compare_pair(shot, snapshot, a, b, candidate, *, split=None):
    """Require the actual off/split pair first. Never issue a material verdict."""
    if candidate != "split":
        require(split is not None, "off/split baseline required")
        _compare_raw(shot, snapshot, a, split, "split")
        require(split[1]["run"] != b[1].get("run") and
                split[1]["common"]["package"] != b[1].get("common", {}).get("package"),
                "split and candidate not independent")
    return _compare_raw(shot, snapshot, a, b, candidate)
