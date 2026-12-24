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


from math import sqrt
from boundary import f, mul, add, div

FROZEN = {"apple.metal": "37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd",
          "post.metal": "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9"}
SCENE = ("main", "shadow", "mirror", "tlas", "blas", "instances", "material", "hits", "lights", "terrain")
SUN = ((.63,.92,.42),(-.46,.162,-1.),(-.285,-.038128457,-1.),(-.46,.162,-1.))


def expected_lib_id(platform, period, quality, *, clear_weather, flight, rt,
                    map_view=False, preview=False, mirror=False, hardware=True):
    """218 selection for canonical preset uniforms. A mirror encoder inherits its main frame."""
    if (platform not in ("ios","macos") or type(period) is not int or period not in range(4)
            or type(quality) is not int or quality not in (0,1,2)
            or any(type(b) is not bool for b in (clear_weather,flight,rt,map_view,preview,mirror,hardware))):
        raise ValueError("invalid preset")
    if not hardware or not rt or quality==0 or preview:
        return 0
    if not flight or map_view or quality!=1:
        return 1
    if period==0:
        return 2
    if period==1:
        return 3 if clear_weather else 2
    return 4 if period==3 and platform=="ios" else 1


def preset(platform, period, quality, weather, visibility):
    """Independent, frozen flight plan. No observed value is an input."""
    if (type(weather) is not int or weather not in range(3) or type(visibility) is not int
            or visibility not in (0,16000,8000,3500)):
        raise ValueError("invalid weather")
    expected = expected_lib_id(platform,period,quality,clear_weather=weather==visibility==0,flight=True,rt=True)
    if not expected:
        raise ValueError("no RT sample")
    x,y,z = map(f,SUN[period])
    inv=div(1.,f(sqrt(add(add(mul(x,x),mul(y,y)),mul(z,z)))))
    sun=[mul(c,inv) for c in (x,y,z)] + [f((1.,.24,0.,0.)[period])]
    return expected, dict(period=period, quality=quality, weather=weather, visibility=visibility,
       flight=True, map_view=False, preview=False, mirror=False, hardware=True, rt=True,
       internal=[1536,1081] if quality==1 else [2853,2007], output=[2853,2007], spatial=quality==1,
       sun=sun, climate_x=float(weather), atmosphere_x=float(visibility), origin_w=0.,
       canopy_w=23. if period==2 else 0., optics=[1.,float(platform=="ios")])


def same(want, got):
    if type(want) is not type(got):
        return False
    if isinstance(want, dict):
        return want.keys()==got.keys() and all(same(val,got[k]) for k,val in want.items())
    if isinstance(want, list):
        return len(want)==len(got) and all(same(x,y) for x,y in zip(want,got))
    return want==got


def decide(requested, expected, observed, *, epoch, platform, variant, mode, expected_seal=None,
           source_failures=None, plan=None, scene_epoch=None, required_id=None):
    """Offline only. A failed verdict cannot attest that A is loaded."""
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
    if (variant not in ("probe", "strict", "power", "entry", "fog") or mode not in ("on", "split")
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
    try:
        target,frame=preset(platform,**plan)
        if not same(frame, observed.get("frame")):
            failures.append("frame")
        if required_id is not None and not same(target,required_id):
            failures.append("caller_id")
        required_id=target
    except (ValueError,TypeError,KeyError):
        required_id=None
        failures.append("plan")
    # Source receipts alone cannot establish that this frame ran to completion.
    if not same(dict(completed=True, foreground=True, cancelled=False, gpu_error=False),
                observed.get("execution")):
        failures.append("execution")
    if not same(FROZEN,observed.get("fixed_sha256")):
        failures.append("raster_post")
    if (type(scene_epoch) is not int or scene_epoch<=0
            or not same(scene_epoch,observed.get("scene_epoch"))
            or not same(dict.fromkeys(SCENE,scene_epoch),observed.get("snapshot"))
            or any(observed.get(k) is not True for k in ("atomic","late_rejected","retire_after_last_use"))):
        failures.append("snapshot")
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
