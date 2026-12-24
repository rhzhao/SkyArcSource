"""Offline all-or-A verdict. Actual atomic pipeline publication belongs to C03."""
from hashlib import sha256
import json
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


def _inspect(requested, expected, observed, *, epoch, platform, variant, mode, expected_seal=None,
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
    # A1 fallback night alongside candidate hardware is never an eligible night run.
    if variant in ("entry","fog") and type(plan) is dict and plan.get("period")==3:
        failures.append("night_lock")
    if not same(FROZEN,observed.get("fixed_sha256")):
        failures.append("raster_post")
    if (type(scene_epoch) is not int or scene_epoch<=0
            or not same(scene_epoch,observed.get("scene_epoch"))
            or not same(dict.fromkeys(SCENE,scene_epoch),observed.get("snapshot_versions"))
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
    return failures


def _id(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}",value) is not None


def _schedule(registration):
    """One sealed run, in frame order. One command can cover multiple passes."""
    if type(registration) is not list or not registration:
        return False
    run_id=None
    previous=None
    previous_scene=0
    submissions=set()
    command_ids=set()
    for ticket in registration:
        if type(ticket) is not dict or set(ticket)!={"run_id","frame_index","submission_id","scene_epoch","commands"}:
            return False
        run,frame,sub,scene,commands=(ticket[k] for k in
            ("run_id","frame_index","submission_id","scene_epoch","commands"))
        if (not _id(run) or (run_id is not None and run!=run_id) or type(frame) is not int
                or frame<0 or (previous is not None and frame!=previous+1)
                or not _id(sub) or sub in submissions or type(scene) is not int
                or scene<=0 or scene<previous_scene or type(commands) is not list or not commands):
            return False
        submissions.add(sub)
        run_id,previous,previous_scene=run,frame,scene
        covered=set()
        for c in commands:
            if type(c) is not dict or set(c)!={"command_id","passes"}:
                return False
            uid,passes=c["command_id"],c["passes"]
            if (not _id(uid) or uid in command_ids or type(passes) is not list or not passes
                    or not all(_id(role) for role in passes) or len(set(passes))!=len(passes)):
                return False
            command_ids.add(uid)
            covered.update(passes)
        if not {"main","shadow","mirror"}<=covered:
            return False
    return True


def _sealed(registration, registration_sha256):
    # The expected digest is mandatory trusted input from the pre-run registrar.
    # Never accept a digest inside observed or derive the expected value here.
    if (type(registration_sha256) is not str
            or not re.fullmatch(r"[0-9a-f]{64}",registration_sha256)):
        return False
    try:
        wire=json.dumps(registration,sort_keys=True,separators=(",",":"),
                        ensure_ascii=True,allow_nan=False).encode("ascii")
    except (TypeError, ValueError, OverflowError):
        return False
    return sha256(wire).hexdigest()==registration_sha256


def _bindings(ticket, row, *, epoch, platform, variant, mode, expected_seal, plan, expected):
    # Derive the required route from the registered inputs, never the callback.
    try:
        lib,frame=preset(platform,**plan)
        digest=expected[LIBRARY[lib]]
    except (KeyError,TypeError,ValueError):
        return ["binding_plan"]
    key={k:ticket[k] for k in ("run_id","frame_index","submission_id","scene_epoch")}
    key.update(epoch=epoch,arm="F2",platform=platform,variant=variant,mode=mode,
               seal=expected_seal,lib_id=lib,active_sha256=digest,plan=plan)
    errors=[]
    if not same(dict(binding=key,frame=frame),row.get("route")):
        errors.append("route_binding")
    if not same(dict(binding=key,versions=dict.fromkeys(SCENE,ticket["scene_epoch"])),row.get("snapshot")):
        errors.append("snapshot_binding")
    required={cmd["command_id"]:cmd["passes"] for cmd in ticket["commands"]}
    callbacks=row.get("execution")
    if type(callbacks) is not list or len(callbacks)!=len(required):
        return errors+["completion_count"]
    for cb in callbacks:
        if type(cb) is not dict or not _id(cb.get("command_id")):
            return errors+["completion_record"]
        uid=cb["command_id"]
        if uid not in required:
            return errors+["duplicate_or_unknown_command"]
        wanted=dict(binding=key,command_id=uid,passes=required.pop(uid),
                    completed=True,foreground=True,cancelled=False,gpu_error=False,late=False)
        if not same(wanted,cb):
            errors.append("completion:"+uid)
    if required:
        errors.append("missing_command")
    return errors


def decide(requested, expected, observed, *, epoch, platform, variant, mode, expected_seal=None,
           source_failures=None, plan=None, scene_epoch=None, required_id=None, registration=None,
           registration_sha256=None):
    """Offline whole-run gate. C03 supplies the pre-run digest independently of the collector.
    A single unbound status or a partial run can never attest a valid frame.
    """
    errors=[]
    def verdict():
        return dict(requested=requested, reported="F2" if not errors else None,
                    publish="A" if errors else requested,group_failed=bool(errors),
                    invalidated_ids=list(LIBRARY) if errors else [],valid_sample=not errors,
                    accepted_frames=0 if errors else len(registration),reasons=errors)
    if not _schedule(registration):
        errors.append("registration")
        return verdict()
    if not _sealed(registration,registration_sha256):
        errors.append("registration_sha256")
        return verdict()
    if (type(observed) is not dict or set(observed)!={"run_id","closed","frames"}
            or observed["closed"] is not True or not same(registration[0]["run_id"],observed["run_id"])
            or type(observed["frames"]) is not list or len(observed["frames"])!=len(registration)):
        errors.append("run_incomplete")
        return verdict()
    if not isinstance(expected,dict):
        errors.append("reference")
        return verdict()
    for ticket,row in zip(registration,observed["frames"]):
        index=ticket["frame_index"]
        if type(row) is not dict or any(not same(ticket[k],row.get(k)) for k in
                                      ("run_id","frame_index","submission_id","scene_epoch")):
            errors.append(f"{index}:frame_identity")
            continue
        if scene_epoch is not None and not same(ticket["scene_epoch"],scene_epoch):
            errors.append(f"{index}:scene_epoch")
        reasons=_bindings(ticket,row,epoch=epoch,platform=platform,variant=variant,mode=mode,
                          expected_seal=expected_seal,plan=plan,expected=expected)
        versions=row.get("snapshot")
        row=dict(row,snapshot_versions=versions.get("versions") if type(versions) is dict else None)
        reasons+=_inspect(requested,expected,row,epoch=epoch,platform=platform,variant=variant,mode=mode,
                          expected_seal=expected_seal,source_failures=source_failures,plan=plan,
                          scene_epoch=ticket["scene_epoch"],required_id=required_id)
        errors.extend(f"{index}:{reason}" for reason in reasons)
    return verdict()
