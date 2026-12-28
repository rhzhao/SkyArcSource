"""Optional native trial receipts. Preserve core clocks even when extra evidence fails."""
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
Sample = namedtuple("Sample", "family name data issue")


def layout(index, version):
    """Older town-only and AQ headers are independent of these two extensions."""
    if version != "skyarc_v2":
        return None
    town = any(k in index for k in AL7._fields if k.startswith("ls_"))
    slot = any(k in index for k in AS1._fields if k.startswith("slot_"))
    if not town and not slot:
        return None
    if "aq_mode" in index or (slot and (town or "town_eligible" in index)):
        return None, None
    record = AL7 if town else AS1
    if "use_rate" not in index or not set(record._fields).issubset(index):
        return record, None
    return record, [index[k] for k in record._fields]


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


def decode(columns, row, cells, flag, source):
    record, indices = columns
    family = record.__name__ if record else "mixed"
    bad = family + "/unknown"
    if indices is None:
        return Sample(family, bad, None, "columns")
    try:
        d = record(*(parse(k, cells[i]) for k, i in zip(record._fields, indices)))
    except ValueError:
        return Sample(family, bad, None, "value")
    if flag not in ("0", "1"):
        return Sample(family, bad, None, "use_rate")
    if row.submission and source != str(row.input_source):
        return Sample(family, bad, None, "source")
    if row.submission:
        profile = (row.live, row.aircraft, row.view, row.quality, row.period, row.weather,
                   row.rt, row.t2, row.clear_pair)
        if profile != (1, 7, 0, 1, 0, 0, 1, 1, 1):
            return Sample(family, bad, None, "profile")
    check = check_al7 if record is AL7 else check_as1
    name, issue = check(row, d)
    return Sample(family, bad if issue else family+"/"+name, None if issue else d, issue)


def check_as1(r, d):
    if r.input_source not in (2, 3) or (r.submission and (r.route, r.clock, r.camera_fix) != (0, 4, 1)):
        return "", "slot_source"
    if r.target_s == r.callback_s == 0:
        return "timer", "slot_timer" if any(d) else ""
    m = d.slot_mode
    if (m not in (1, 2, 3) or (r.callback_s or 0) <= 0 or (r.target_s or 0) <= 0
            or r.callback_s > r.begin_s+2.e-8 or r.target_s <= r.callback_s):
        return "", "slot_link"
    # The selector takes seconds. The recorder converts the request to ms.
    hold = HOLD_MS if r.submission and m & 2 else 0.
    if not 7. <= d.slot_tick_ms < 100. or abs(d.slot_hold_ms - hold) > 1.e-5:
        return "", "slot_ms"
    if (d.slot_skipped + d.replaced + d.stale >= d.slot_callbacks
            or (not m & 1 and d.slot_skipped)):
        return "", "slot_counts"
    return ("", "link", "min", "both")[m], ""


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


def transition(a, b):
    """Only called inside an otherwise continuous domain. Never infer over a hole."""
    x, y = a.experiment, b.experiment
    if not x or not y or x.family != y.family or x.issue or y.issue:
        return "experiment" if x != y else ""
    if x.family == "AL7" and not (a.submission and b.submission):
        return ""  # No publication evidence on a rejected attempt.
    if x.name != y.name:
        return "experiment"
    u, v = x.data, y.data
    if x.family == "AS1":
        if v.slot_mode:
            delta = [v.slot_skipped-u.slot_skipped, v.replaced-u.replaced, v.stale-u.stale]
            if min(delta) < 0 or v.slot_callbacks-u.slot_callbacks != 1+sum(delta):
                return "slot_accounting"
        return ""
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


def summary(rows):
    """Row counters report encoded choices. Delta counters require adjacent attempts."""
    x = rows[0].experiment
    if not x:
        return {}
    result = dict(experiment=x.name)
    if x.issue or x.name == "AS1/timer":
        return result
    data = [r.experiment.data for r in rows]
    pairs = [(a.experiment.data,b.experiment.data) for a,b in zip(rows,rows[1:])
             if b.attempt == a.attempt+1]
    result["experiment_pairs_n"] = len(pairs)
    if x.family == "AS1":
        result.update(slot_tick_p50_ms=median(d.slot_tick_ms for d in data),
                      slot_hold_request_n=sum(d.slot_hold_ms > 0 for d in data),
                      slot_callback_delta=sum(v.slot_callbacks-u.slot_callbacks for u,v in pairs) if pairs else None,
                      slot_skipped_delta=sum(v.slot_skipped-u.slot_skipped for u,v in pairs) if pairs else None)
    else:
        for path, label in enumerate(("hit","original","full","partial","resolve"), 1):
            result["ls_"+label+"_n"] = sum(d.ls_path == path for d in data)
        result.update(ls_reload_frames=sum(d.ls_reloaded > 0 for d in data),
                      ls_invalidation_delta=sum(v.ls_invalidated-u.ls_invalidated for u,v in pairs) if pairs else None,
                      ls_drop_delta=sum(v.ls_dropped-u.ls_dropped for u,v in pairs) if pairs else None)
    return result
