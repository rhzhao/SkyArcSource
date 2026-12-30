"""Optional Apple ticket, controller and native trial receipts. Preserve core clocks even when extra evidence fails."""
from collections import namedtuple
import math
import re
from statistics import median


AL7 = namedtuple("AL7", """town_eligible town_library town_twin town_mixed town_owners town_masked
    town_pure ls_arm ls_valid ls_primary ls_mirror ls_crowns ls_pre ls_shaded ls_mask_tiles
    ls_shade_tiles ls_same ls_mixed_draw ls_epoch ls_publication ls_cx ls_cy ls_cz ls_pages
    ls_added ls_removed ls_reloaded ls_raw ls_light ls_event ls_path ls_ready ls_private
    ls_restore ls_clear_only ls_invalidated ls_dropped""")
AS1 = namedtuple("AS1", "slot_mode slot_tick_ms slot_callbacks slot_skipped slot_hold_ms replaced stale")
HOLD_MS = 1000./60. - .5
Policy = namedtuple("Policy", "pref_hz changes reason")
TICKETS = AS1._fields[:5]
AUTO = tuple("slot_"+k for k in Policy._fields)
FLIGHT = tuple(k.replace("slot_", "flight_", 1) for k in TICKETS+AUTO)
# PLAN markers. Count each retained stage independently, including the paused/resumed pair.
REFLIGHT = {2:0, 5:0, 7:0, 9:0, 10:0, 12:0, 14:0, 17:3, 19:3, 22:1, 24:1}
Layout = namedtuple("Layout", "family leaf slot policy")
Sample = namedtuple("Sample", "family name leaf slot policy issue")
REASONS = {0: "初始或恢复监测", 1: "呈现与 GPU 完成节奏满足试升档条件", 2: "已回到较快稳定带",
           3: "短呈现间隔反复出现", 4: "持续高负载带", 5: "票据跨度异常或未持续取得细拍",
           6: "热档或低电量限制", 7: "反馈、代次或重置保护", 8: "高档预算或有效提交超时保护"}


def layout(index, version):
    """Match whole groups, never a build number, guessed mode or raw column count."""
    if version != "skyarc_v2":
        return None
    leaf = any(k in index for k in AL7._fields if k.startswith("ls_"))
    adaptive = any(k in index for k in AUTO)
    slot = adaptive or any(k in index for k in TICKETS)
    flight = any(k in index for k in FLIGHT)
    if not (leaf or slot or flight):
        return None
    if flight:
        family = "flight-v2"
    else:
        group = ("AS3" if adaptive else "AS1") if slot else ""
        family = "+".join(k for k in ("AL7" if leaf else "", group) if k)
    unknown = Layout(family, None, None, None)
    if "use_rate" not in index or "aq_mode" in index:
        return unknown
    if flight and any(k.startswith(("slot_", "town_", "ls_", "aq_")) for k in index):
        return unknown
    if slot and not leaf and any(k.startswith("town_") for k in index):
        return unknown
    ticket = FLIGHT[:5] if flight else TICKETS
    prefs = FLIGHT[5:] if flight else AUTO if adaptive else ()
    try:
        # Require the complete emitted order for new extensions. Later, unrelated
        # columns may be appended without invalidating this known prefix.
        if flight or adaptive or (leaf and slot):
            tail = (AL7._fields if leaf else ()) + ticket + prefs + ("use_rate",)
            if any(index[k] != index[tail[0]] + i for i, k in enumerate(tail)):
                return unknown
        return Layout(family, [index[k] for k in AL7._fields] if leaf else None,
                      [index[k] for k in ticket+("replaced","stale")] if slot or flight else None,
                      [index[k] for k in prefs] if prefs else None)
    except KeyError:
        return unknown


def check_reflight(r):
    """CSV only describes recorded stages. Establish completion with independent native logs."""
    if r.marker not in REFLIGHT:
        return "reflight_marker"
    if r.submission and (r.live, r.aircraft, r.route, r.view, r.quality, r.rt, r.t2, r.weather,
                         r.clock, r.camera_fix, r.period) != (1, 7, 0, 0, 1, 1, 1, 0, 4, 1, REFLIGHT[r.marker]):
        return "reflight_profile"
    return ""


def parse(field, text):
    if field.endswith("_ms"):
        if len(text) > 32 or not re.fullmatch(r"[0-9]+(?:[.][0-9]+)?", text):
            raise ValueError
        value = float(text)
        if not math.isfinite(value):
            raise ValueError
        return value
    coord = field in ("ls_cx", "ls_cy", "ls_cz")
    if len(text) > 20 or not re.fullmatch(r"-?[0-9]+" if coord else r"[0-9]+", text):
        raise ValueError
    n = int(text)
    if n >= 2**64 or (coord and (abs(n) > 65536 or n % 12)):
        raise ValueError
    return n


def decode(columns, row, cells, flag, source, lab=False, *, dusk=False):
    family = columns.family if columns else "CA11"

    def bad(reason):
        return Sample(family, family+"/unknown", None, None, None, reason)

    def read(record, positions):
        if positions is not None:
            return record(*(parse(k, cells[i]) for k, i in zip(record._fields, positions)))

    if row.input_source == 5:
        if lab:
            return bad("reflight_columns")
        issue = check_reflight(row)
        if source != "5" or issue:
            return bad(issue or "source")
        if flag not in ("0","1"):
            return bad("use_rate")
        if not columns:
            return None
    if not columns.leaf and not columns.slot:
        return bad("columns")
    if flag not in ("0", "1"):
        return bad("use_rate")
    if (row.submission or columns.slot) and source != str(row.input_source):
        return bad("source")
    flight = family == "flight-v2"
    if row.submission and not flight:
        profile = (row.live, row.aircraft, row.view, row.quality, row.period, row.weather,
                   row.rt, row.t2, row.clear_pair)
        if profile != (1, 7, 0, 1, 0, 0, 1, 1, 1):
            return bad("profile")
    if columns.leaf and columns.slot and not any(cells[i] for i in columns.leaf+columns.slot):
        return bad("columns")
    try:
        leaf = read(AL7,columns.leaf)
        slot = read(AS1,columns.slot)
        policy = read(Policy,columns.policy)
    except ValueError:
        return bad("value")
    names = []
    if leaf:
        if slot and row.submission and leaf.ls_arm not in (1, 2):
            return bad("ls_slot_arm")
        name, issue = check_al7(row, leaf)
        if issue:
            return bad(issue)
        names.append("AL7/"+name)
    if slot:
        name, issue = check_slot(row, slot, policy, leaf is not None, flight, dusk=dusk)
        if issue:
            return bad(issue)
        group = family if flight else "AS3" if policy else "AS1"
        names.append(group+"/"+name)
    return Sample(family, "+".join(names), leaf, slot, policy, "")


def valid_policy(p, flight):
    # AS3 recordings span both the original persistent-reason scheme and its
    # recoverable version. An identical header cannot identify the controller.
    if p.changes >= 2**32:
        return False
    if p.changes % 2:
        return p.pref_hz == 120 and p.reason == 1
    if p.pref_hz != 60:
        return False
    return p.reason in (0,5,6,7) or (p.changes and 2 <= p.reason <= (8 if flight else 7))


def check_slot(r, d, policy, joint, flight, *, dusk=False):
    timer = r.target_s == r.callback_s == 0
    if flight:
        # The ordinary recorder never emits this schema for a named Tour or lab run.
        if r.input_source not in (0,5) or (r.input_source == 0 and r.marker != 0):
            return "", "flight_source"
        if not d.slot_mode:
            if (timer and (d.replaced or d.stale)) or (not timer and (
                    (r.callback_s or 0) <= 0 or (r.target_s or 0) <= r.callback_s
                    or not r.begin_s or r.callback_s > r.begin_s + 2.e-8)):
                return "", "flight_link"
            # Unrelated link counters (replaced, stale) need not be zero on an inactive link.
            return "timer" if timer else "inactive", "flight_inactive" if any(d[:5]) or any(policy) else ""
        # Only an explicitly bound ordinary recording can extend the day policy.
        periods = (0, 1) if dusk else (0,)
        if r.input_source == 5 and REFLIGHT[r.marker] not in periods:
            return "", "flight_source"
        if r.submission and (r.period not in periods or
                (r.live, r.aircraft, r.route, r.view, r.quality, r.weather,
                 r.rt, r.t2, r.clock, r.camera_fix) != (1,7,0,0,1,0,1,1,4,1)):
            return "", "flight_profile"
    else:
        sources = (3,) if policy or joint else (2, 3)
        if r.input_source not in sources or (r.submission and (r.route, r.clock, r.camera_fix) != (0, 4, 1)):
            return "", "slot_source"
        if timer:
            return "timer", "slot_timer" if any(d) or (policy and any(policy)) else ""
    m = d.slot_mode
    allowed = (5,) if flight else (4,5) if policy else (1,2,3)
    if joint and policy and not flight:
        # AutoLoad belongs only to the joint AL7 A/L laboratory protocol.
        allowed = (4,5,6)
    if (m not in allowed or (r.callback_s or 0) <= 0 or (r.target_s or 0) <= 0
            or not r.begin_s or r.callback_s > r.begin_s+2.e-8 or r.target_s <= r.callback_s):
        return "", "slot_link"
    accepted = d.slot_callbacks - d.slot_skipped - d.replaced - d.stale
    if accepted < 1 or (m == 2 and d.slot_skipped):
        return "", "slot_counts"
    if policy and (not valid_policy(policy, flight) or policy.changes >= accepted
                   or (accepted == 1 and policy.reason != 0)):
        return "", "slot_policy"
    # Auto gates on the CURRENT ticket duration and requested mode. The OS
    # may grant a different rate. AutoLink and AutoLoad never request a hold.
    auto_hold = m == 4 and policy.pref_hz == 120 and 7. < d.slot_tick_ms < 10.
    hold = HOLD_MS if r.submission and (m in (2,3) or auto_hold) else 0.
    if not 7. <= d.slot_tick_ms < 100. or abs(d.slot_hold_ms - hold) > (1.e-5 if hold else 0.):
        return "", "slot_ms"
    return ("", "link", "min", "both", "auto", "auto-link", "auto-load")[m], ""


def check_al7(r, d):
    if not r.submission:
        return "attempt", "ls_unsubmitted" if any(d) else ""
    if (r.input_source, r.route, r.clock, r.camera_fix) not in ((1,10,0,0), (3,0,0,0), (3,0,4,1)):
        return "", "ls_source"
    if (r.completed, r.status, r.gpu_errors, r.dropped) != (1,4,0,0):
        return "", "ls_completion"
    arm, path = d.ls_arm, d.ls_path
    leaf, strips = arm in (2,4), arm in (3,4)
    if (arm not in (1,2,3,4) or (d.town_eligible,d.town_library,d.town_owners,d.town_masked) != (1,2,3,0)
            or (d.ls_valid,d.ls_primary,d.ls_same,d.ls_restore) != (1,1,1,0)
            or (d.town_twin,d.ls_crowns,d.ls_ready) != (leaf,leaf,strips)
            or r.planar not in (0,1) or d.ls_mirror != r.planar):
        return "", "ls_selection"
    if (d.town_mixed > 1 or d.town_pure >= 2**32 or not d.ls_shaded
            or (leaf and not d.town_mixed)
            or (d.ls_pre,d.ls_mask_tiles,d.ls_mixed_draw) != (
                (d.ls_shaded,d.ls_shade_tiles,int(d.town_pure>0)) if leaf else (0,0,0))):
        return "", "ls_draw"
    if (not d.ls_publication or not d.ls_added+d.ls_reloaded <= d.ls_pages <= 2304
            or d.ls_removed > 2304 or d.ls_event not in (0,1,4) or (d.ls_event==0) != (path==1)
            or path not in ((1,3,4,5) if strips else (1,2))
            or d.ls_light or max(d.ls_raw,d.ls_private,d.ls_clear_only) > 1
            or (d.ls_clear_only and path not in (3,4))
            or (not strips and (d.ls_private or d.ls_invalidated or d.ls_dropped))
            or (strips and path!=1 and not d.ls_private)
            or (d.ls_raw and path==1) or (d.ls_added+d.ls_removed and not d.ls_raw)
            or (d.ls_reloaded and d.ls_event != 4)):
        return "", "ls_path"
    return ("", "A", "L", "S", "LS")[arm], ""


def reflight_audit(rows, flight):
    """Report observed stage coverage, never infer native PASS or package identity."""
    submitted = dict.fromkeys(REFLIGHT, 0)
    active = dict.fromkeys(REFLIGHT, 0)
    for r in rows:
        if not r.submission or (r.experiment and r.experiment.issue):
            continue
        submitted[r.marker] += 1
        if flight and r.experiment.slot.slot_mode == 5:
            active[r.marker] += 1
    return dict(submitted_by_stage=submitted, active_by_stage=active if flight else None,
                missing_stages=[k for k in REFLIGHT if not submitted[k]],
                day_without_active=[k for k,v in REFLIGHT.items()
                                    if v == 0 and submitted[k] and not active[k]] if flight else None)


def flight_audit(rows):
    """All retained attempts, before the live/vehicle filter. Never reconstruct the reason for mode 0."""
    source = rows[0].input_source
    consistent = source in (0,5) and all(r.input_source == source for r in rows)
    counts = dict(input_source=source if consistent else None,
                  timer_n=0, inactive_link_n=0, active_n=0, unknown_n=0,
                  active_submitted_n=0, first_active_attempt=None, first_active_event=None,
                  first_active_submission=None, first_active_submission_attempt=None,
                  first_active_pref_hz=None, first_active_reason=None, first_active_callbacks=None,
                  first_mode=None, zero_prefix_n=0, reason_attempts={})
    for i, r in enumerate(rows):
        x = r.experiment
        if not x.issue and x.slot.slot_mode and i:
            # A segment boundary alone can preserve an active link. An observed
            # inactive -> active pair, however, requires a fresh controller even
            # across a boundary. Link callback counts can already be nonzero.
            prev = rows[i-1]
            y = prev.experiment
            if (not y.issue and not y.slot.slot_mode and r.input_source == prev.input_source
                    and r.attempt == prev.attempt+1 and r.dropped == prev.dropped
                    and x.policy != Policy(60, 0, 0)):
                x = Sample(x.family, x.family+"/unknown", None, None, None, "flight_attach")
                rows[i] = r._replace(experiment=x)
        if x.issue:
            counts["unknown_n"] += 1
            continue
        mode = x.slot.slot_mode
        if not i:
            counts["first_mode"] = mode
        if not mode:
            counts["timer_n" if x.name.endswith("/timer") else "inactive_link_n"] += 1
            if counts["zero_prefix_n"] == i and r.attempt == rows[0].attempt+i:
                counts["zero_prefix_n"] += 1
            continue
        if not counts["active_n"]:
            counts.update(first_active_attempt=r.attempt, first_active_event=r.event,
                          first_active_pref_hz=x.policy.pref_hz,
                          first_active_reason=x.policy.reason, first_active_callbacks=x.slot.slot_callbacks)
        counts["active_n"] += 1
        reasons = counts["reason_attempts"]
        reasons[x.policy.reason] = reasons.get(x.policy.reason, 0) + 1
        if r.submission:
            counts["active_submitted_n"] += 1
            if counts["first_active_submission"] is None:
                counts.update(first_active_submission=r.submission, first_active_submission_attempt=r.attempt)
    return counts


def transition(a, b):
    """Check every direct ticket, even on a retry. Leaves require two submissions."""
    x, y = a.experiment, b.experiment
    if not x or not y or x.family != y.family or x.issue or y.issue:
        return "experiment" if x != y else ""
    if x.slot:
        u, v = x.slot, y.slot
        if u.slot_mode != v.slot_mode:
            return "experiment"
        if v.slot_mode:
            delta = [v.slot_skipped-u.slot_skipped, v.replaced-u.replaced, v.stale-u.stale]
            if min(delta) < 0 or v.slot_callbacks-u.slot_callbacks != 1+sum(delta):
                return "slot_accounting"
    if x.policy and x.policy != y.policy:
        p, q = x.policy, y.policy
        switched = p.pref_hz != q.pref_hz
        # Only the ordinary link can exhaust its high-rate budget or time out
        # without a submission. Other action changes follow submitted feedback.
        if not a.submission and not (y.family == "flight-v2" and switched and q.reason == 8):
            return "slot_transition"
        if q.changes != p.changes + int(switched):
            return "slot_transition"
        if (switched and q.reason == 0) or (not switched and q.reason not in (0,5,6,7)):
            return "slot_transition"
    if not x.leaf or not (a.submission and b.submission):
        return ""
    u, v = x.leaf, y.leaf
    old = (u.ls_epoch, u.ls_invalidated, u.ls_dropped)
    new = (v.ls_epoch, v.ls_invalidated, v.ls_dropped)
    if any(j < i for i,j in zip(old,new)) or v.ls_shaded != u.ls_shaded:
        return "ls_continuity"
    if old != new:
        if (v.ls_path != (3 if v.ls_ready else 2) or v.ls_event != 4
                or v.ls_publication <= u.ls_publication):
            return "ls_rebuild"
    elif (v.ls_publication != u.ls_publication + int(v.ls_path != 1)
          or v.ls_pages != u.ls_pages + v.ls_added - v.ls_removed
          or (v.ls_path in (4,5) and not u.ls_private)
          or (v.ls_path == 1 and (v.ls_cx,v.ls_cy,v.ls_cz,v.ls_private)
              != (u.ls_cx,u.ls_cy,u.ls_cz,u.ls_private))):
        return "ls_publication"
    return ""


def ticket_info(r):
    x = r.experiment
    if not x or not x.policy or not x.policy.pref_hz:
        return {}
    p = x.policy
    return dict(slot_pref_hz=p.pref_hz, slot_changes=p.changes, slot_reason=p.reason,
                slot_reason_label=REASONS[p.reason], slot_tick_ms=x.slot.slot_tick_ms)


def policy_event(a, b, leg):
    """Locate a state change on the next accepted ticket, even if that ticket is rejected later."""
    x, y = a.experiment, b.experiment
    if not y.policy or x.policy == y.policy:
        return None
    p = y.policy
    switched = x.policy.pref_hz != p.pref_hz
    return dict(session=leg.session, run=leg.name, build=b.build, segment=b.segment,
                experiment=leg.rows[-1].experiment.name, kind="slot_switch" if switched else "slot_state",
                label="首次观察到新偏好" if switched else "同档控制状态变化",
                attempt=b.attempt, previous_attempt=a.attempt, attempt_event=b.event,
                right=b.submission or None, session_s=b.elapsed_ms/1000.,
                t_s=round(b.begin_s-leg.rows[0].begin_s, 8), sim_s=b.sim_s if b.submission else None,
                previous_pref_hz=x.policy.pref_hz, previous_reason=x.policy.reason,
                previous_tick_ms=x.slot.slot_tick_ms, **ticket_info(b))


def policy_changes(rows, changes):
    flight = rows[0].experiment.family == "flight-v2"
    out = dict(slot_switch_n=0, slot_state_n=0)
    out.update({f"slot_reason_{k}_n": 0 for k in range(1, 9 if flight else 8)})
    out.update({f"slot_state_reason_{k}_n": 0 for k in (0,5,6,7)})
    for e in changes.values():
        out[e["kind"]+"_n"] += 1
        prefix = "slot_reason_" if e["kind"] == "slot_switch" else "slot_state_reason_"
        out[prefix+str(e["slot_reason"])+"_n"] += 1
    return out


def policy_counts(rows):
    """Denominators are submissions, including zero or unknown presentation receipts."""
    if not rows or not rows[0].experiment or not rows[0].experiment.policy:
        return {}
    exp = [r.experiment for r in rows]
    if not exp[0].policy.pref_hz:
        return {}
    c = {f"slot_pref_{hz}_n": sum(s.policy.pref_hz == hz for s in exp) for hz in (60,120)}
    c.update(slot_pref_first_hz=exp[0].policy.pref_hz, slot_pref_last_hz=exp[-1].policy.pref_hz,
             slot_changes_first=exp[0].policy.changes, slot_changes_last=exp[-1].policy.changes,
             slot_reason_first=exp[0].policy.reason, slot_reason_last=exp[-1].policy.reason)
    if exp[0].slot:
        c.update(slot_fine_tick_n=sum(7. < s.slot.slot_tick_ms < 10. for s in exp),
                 slot_middle_tick_n=sum(10. <= s.slot.slot_tick_ms < 14.667 for s in exp),
                 slot_fine_at_120_n=sum(s.policy.pref_hz==120 and 7. < s.slot.slot_tick_ms < 10. for s in exp))
    return c


def summary(rows, changes):
    """Row counters report encoded choices. Delta counters require adjacent attempts."""
    x = rows[0].experiment
    if not x:
        return {}
    result = dict(experiment=x.name)
    if x.issue or (not x.leaf and x.slot and not x.slot.slot_mode):
        return result
    pairs = [(a.experiment, b.experiment) for a,b in zip(rows,rows[1:]) if b.attempt == a.attempt+1]
    result["experiment_pairs_n"] = len(pairs)
    if x.slot and x.slot.slot_mode:
        data = [r.experiment.slot for r in rows]
        result.update(slot_tick_p50_ms=median(d.slot_tick_ms for d in data),
                      slot_hold_request_n=sum(d.slot_hold_ms > 0 for d in data),
                      slot_callback_delta=sum(v.slot.slot_callbacks-u.slot.slot_callbacks for u,v in pairs) if pairs else None,
                      slot_skipped_delta=sum(v.slot.slot_skipped-u.slot.slot_skipped for u,v in pairs) if pairs else None)
    if x.leaf:
        data = [r.experiment.leaf for r in rows]
        for path, label in enumerate(("hit","original","full","partial","resolve"), 1):
            result["ls_"+label+"_n"] = sum(d.ls_path == path for d in data)
        result.update(ls_reload_frames=sum(d.ls_reloaded > 0 for d in data),
                      ls_invalidation_delta=sum(v.leaf.ls_invalidated-u.leaf.ls_invalidated for u,v in pairs) if pairs else None,
                      ls_drop_delta=sum(v.leaf.ls_dropped-u.leaf.ls_dropped for u,v in pairs) if pairs else None)
    if x.policy and x.policy.pref_hz:
        result.update(policy_counts(rows))
        result.update(policy_changes(rows, changes))
    return result
