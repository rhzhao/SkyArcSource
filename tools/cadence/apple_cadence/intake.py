"""Read native Apple frame logs. Raw rows and session identities stay in memory only."""
from collections import Counter, namedtuple
import csv
from contextlib import contextmanager
from dataclasses import dataclass, field
import math
import os
from pathlib import Path
import re
import stat

import experiments

# Recorder fields are unquoted single-line ASCII numbers except version and event.
# Ignore unrecognized appended columns. Do not echo file names, input strings or IDs.
INTS = """build segment attempt submission dropped marker live aircraft route view period weather
quality rt t2 reset phase w h out_w out_h thermal low_power status queued tick input_serial hud
stream uploads bytes planar clear_pair session_ns queue_pre prior_tick gpu_errors late_current
clock camera_fix history received completed hud_pending input_source""".split()
FLOATS = """target_s callback_s begin_s sim_end_s acquire_s acquired_s commit_s cpu_end_s
gpu_start_s gpu_end_s complete_cb_s present_s present_cb_s elapsed_ms wait_ms work_ms
wall_ms step_ms blend sim_s x y z vx vy vz eye_x eye_y eye_z look_x look_y look_z
up_x up_y up_z qx qy qz qw pitch roll yaw hud_ms poll_ms raw_ms phase_ms""".split()
Recording = namedtuple("Recording", "session build version origin protocol source")
Row = namedtuple("Row", ["version", "event", *INTS, *FLOATS, "use_rate", "experiment", "source_token"])
BASE = set("""build segment attempt submission event dropped live aircraft route view period
weather quality rt t2 reset thermal low_power w h out_w out_h target_s callback_s begin_s
present_s present_cb_s elapsed_ms sim_s""".split())
V2 = set("session_ns history received completed clock camera_fix input_source".split())
RETRY = {"slot_before_step", "tour_lead_early", "slot_after_step", "pre_acquire", "no_drawable"}
INTERRUPTED = {"nora_interrupted", "aq_changed_before_step", "trial_interrupted",
               "changed_flight", "app_exit", "gpu_failed", "live_fail", "revoked"}
EVENTS = RETRY | INTERRUPTED | {"submitted", "idle", "no_session", "live_end", "trial_end",
                                "trial_drain", "before_draw", "layout_drawable"}
CONFIG = "aircraft route view period weather quality rt t2 clock camera_fix input_source clear_pair planar".split()
MAX_ROW = 65536


@dataclass(frozen=True)
class Limits:
    files: int = 512
    mib: int = 256
    rows: int = 250000


class InputIssue(Exception):
    """Only trusted, localized messages may be passed to this exception."""


@dataclass
class Leg:
    """One timing domain. rows contains submissions only, including zero/unknown receipts."""
    name: str
    session: str
    condition: dict
    reason: str
    rows: list
    changes: dict = field(default_factory=dict)


def number(text, integer):
    if text in ("", "NaN", "nan", "NA"):
        return None
    # Rust Display can expand tiny finite values into long decimal fractions.
    if len(text) > (24 if integer else 512):
        raise ValueError
    if integer:
        n = int(text, 10)
        if not -(1 << 63) <= n < (1 << 64):
            raise ValueError
        return n
    n = float(text)
    if not math.isfinite(n) or abs(n) > 1e13:
        raise ValueError
    return n


def schema(fields, single):
    names = set(fields)
    if len(fields) != len(names) or not BASE.issubset(names):
        raise InputIssue("原生必需列缺失或列名重复。请使用 Apple 原生帧记录，wgpu 只支持单独的 CPU 工具。")
    versions = [name for name in fields if re.fullmatch(r"skyarc_v[0-9]+", name)]
    if versions == ["skyarc_v2"] and V2.issubset(names):
        return "skyarc_v2"
    if versions == ["skyarc_v1"] and single:
        return "skyarc_v1"
    raise InputIssue("需要完整的 skyarc_v2 表头。旧版 skyarc_v1 只能单文件读取。")


def cells(line):
    # Parse each line independently, so a torn final record cannot consume another file.
    return next(csv.reader([line.decode("utf-8-sig")], strict=True))


def read_stream(fp, single, local, remaining, ring="", policy=None):
    header = fp.readline(MAX_ROW + 1)
    if not header:
        local["empty_file"] += 1
        return
    if len(header) > MAX_ROW:
        raise InputIssue("帧记录表头异常。")
    try:
        fields = cells(header)
    except (UnicodeError, csv.Error, StopIteration):
        raise InputIssue("帧记录表头不可读。") from None
    version = schema(fields, single)
    if policy and fields != policy.header:
        raise InputIssue("普通包策略核查需要完整的原生 flight-v2 表头。")
    # An independent archived decoder can still consume the unmodified default interface.
    options = {"dusk": True} if policy else {}
    index = {v: i for i, v in enumerate(fields)}
    columns = experiments.layout(index, version)
    flight_tail = columns and columns.family == "flight-v2"
    if ring == "flight-v2" and not (flight_tail and columns.slot and columns.policy):
        raise InputIssue("flight-v2 滚动槽需要完整的八列 flight 调度字段和 use_rate。")
    lab = any(k.startswith(("aq_", "town_", "ls_", "slot_")) for k in fields)
    if ring == "rate-v2" and (flight_tail or lab or version != "skyarc_v2" or "use_rate" not in index):
        raise InputIssue("rate-v2 滚动槽需要带 use_rate 的原生 v2 常规格式。")
    if (ring == "trial" and flight_tail) or (ring == "reflight" and (lab or version != "skyarc_v2")):
        raise InputIssue("命名试验或重飞目录与记录格式不符。")
    # Distinct header families can have exactly the same number of fields.
    local["protocol"] = (columns.family if columns else "AQ" if "aq_request_s" in index
                         else "town" if "town_eligible" in index else "core")
    # Native v1 never carried provenance. An appended code may separate
    # timing domains but cannot establish a script, controller or reflight.
    source_index = index.get("input_source")
    if version == "skyarc_v1" and source_index is not None:
        del index["input_source"]
        local["legacy_source_column"] = 1
    # One extra cell holds the default for absent optional columns.
    positions = [(index.get(k, len(fields)), k in INTS) for k in INTS + FLOATS]
    rate_index = index.get("use_rate", len(fields)) if version == "skyarc_v2" else len(fields)
    local["legacy"] = int(version == "skyarc_v1")
    local["optional_missing"] = len((set(INTS + FLOATS) - set(fields)) - V2)
    while True:
        line = fp.readline(MAX_ROW + 1)
        if not line:
            break
        local["input_rows"] += 1
        if local["input_rows"] > remaining:
            raise InputIssue("输入行数过多，请分批处理或调整 --max-rows。")
        if len(line) > MAX_ROW:
            while line and not line.endswith(b"\n"):
                line = fp.readline(MAX_ROW + 1)
            local["malformed"] += 1
            continue
        if not line.endswith(b"\n"):
            # The native writer always terminates complete records with a newline.
            local["unterminated_tail"] += 1
            break
        try:
            values = cells(line)
            if values == fields:
                local["repeated_header"] += 1
                continue
            if "event" in values and "attempt" in values and ("skyarc_v2" in values or "skyarc_v1" in values):
                raise InputIssue("同一文件中表头发生变化，请将不同表头的快照分别传入。")
            if len(values) != len(fields):
                raise ValueError
            values.append("")
            label = values[index[version]]
            if len(label) > 128 or not re.fullmatch(
                    r"[0-9]+(?:[.][0-9]+)*(?:-[0-9a-zA-Z.-]+)?(?:[+][0-9a-zA-Z.-]+)?", label):
                raise ValueError
            event = values[index["event"]]
            # Optional iOS admission flag. Never infer it from clock, target or a step change.
            flag = values[rate_index]
            r = Row(label, event if event in EVENTS else "other",
                    *(number(values[i], integer) for i, integer in positions),
                    use_rate=int(flag) if flag in ("0", "1") and event=="submitted" else None,
                    experiment=None,
                    source_token=values[source_index] if source_index is not None else None)
            if ((ring == "rate-v2" and r.source_token != "0")
                    or (ring == "flight-v2" and r.input_source != 0)
                    or (ring == "reflight" and r.input_source != 5)
                    or (ring == "trial" and r.input_source == 5)):
                raise InputIssue("原生目录与记录的输入来源不符，请按来源分别核对快照。")
            if columns or r.input_source == 5:
                if policy:
                    policy.check_tokens(values, index, r)
                evidence = experiments.decode(columns, r, values, flag, values[index["input_source"]], lab, **options)
                r = r._replace(experiment=evidence)
            if (any(v is None or v < 0 for v in (r.segment, r.submission, r.dropped))
                    or (r.gpu_errors is not None and r.gpu_errors < 0)
                    or r.build is None or not 0 < r.build <= 2147483647
                    or not r.attempt or r.attempt < 1
                    or (version == "skyarc_v2" and (not r.session_ns or r.session_ns < 0))
                    or (version == "skyarc_v1" and r.session_ns is not None)
                    or (r.event == "submitted") != bool(r.submission)
                    or r.elapsed_ms is None or r.elapsed_ms < 0
                    or r.begin_s is None or r.begin_s < 1.e-12
                    or (r.sim_s is not None and 0. < r.sim_s < 1.e-12)):
                raise ValueError
        except (ValueError, UnicodeError, csv.Error, StopIteration):
            local["malformed"] += 1
            continue
        local["valid_rows"] += 1
        yield r


def signature(fp):
    """Detect in-place changes to an open slot. Copies from different moments remain possible."""
    try:
        info = os.fstat(fp.fileno())
    except (AttributeError, OSError):
        return None  # In-memory test inputs have no file descriptor.
    return info.st_size, info.st_mtime_ns


@contextmanager
def open_input(path):
    """Refuse pipes before opening and recheck the descriptor against a replacement."""
    if not stat.S_ISREG(path.stat().st_mode):
        raise InputIssue("只接受普通文件，请使用稳定的 CSV 快照。")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as fp:
        if not stat.S_ISREG(os.fstat(fp.fileno()).st_mode):
            raise InputIssue("读取时输入类型发生变化。")
        yield fp


def path_mode(path):
    """Never follow a directory input or an automatically selected slot symlink."""
    try:
        return path.lstat().st_mode
    except FileNotFoundError:
        return 0
    except OSError:
        raise InputIssue("无法检查原生快照。") from None


def slots(root):
    for i in range(8):
        path = root / f"frames-v2-{i}.csv"
        mode = path_mode(path)
        if mode:
            yield path, mode


def snapshots(paths, limit):
    """Read only the native slot names. Distinct iOS rings can coexist after a package change."""
    info = dict(directories=0, rate_v2_files=0, omitted_top_slots=0)
    files = []
    for raw in paths:
        path = Path(raw)
        mode = path_mode(path)
        if stat.S_ISLNK(mode):
            raise InputIssue("请直接指定快照，不能以符号链接作为输入。")
        if stat.S_ISDIR(mode):
            info["directories"] += 1
            roots = []
            for name in ("rate-v2", "flight-v2"):
                nested = path / name
                child = path_mode(nested)
                if child:
                    if not stat.S_ISDIR(child):
                        raise InputIssue(f"{name} 不是普通目录。")
                    roots.append(nested)
            if roots:
                info["omitted_top_slots"] += sum(1 for _ in slots(path))
            for root in roots or [path]:
                found = list(slots(root))
                if not found:
                    raise InputIssue("所选目录没有原生滚动槽。试验记录请直接指定 cadence.csv。")
                if not all(stat.S_ISREG(mode) for _, mode in found):
                    raise InputIssue("滚动槽须为普通文件。")
                files.extend(slot for slot, _ in found)
        else:
            files.append(path)
        if len(files) > limit:
            raise InputIssue("展开目录后输入文件太多，请分批处理或调整 --max-files。")
    return files, info


def recording_source(r):
    # Host can reject a drawable before tick sets the script source. Only
    # this unsubmitted, still-default layout record lacks a source witness.
    if (r.event == "layout_drawable" and not r.submission and r.input_source == 0 and r.source_token == "0"
            and (r.marker, r.live, r.aircraft, r.clock, r.camera_fix, r.received, r.completed) == (0,)*7
            and (r.target_s or 0.) > (r.callback_s or 0.) > 0.):
        return None
    # Preserve distinct future byte codes without assigning them a meaning.
    return r.input_source if r.input_source in range(256) else -1


def retain(group, n, row, audit):
    """Keep conflicts at None and return both claims so their numbers stay reserved."""
    if n not in group or row is None:
        group[n] = row
    elif group[n] == row:
        audit["duplicates"] += 1
    else:
        previous, group[n] = group[n], None
        return previous, row


def resolve_sources(merged, mixed, audit):
    """A process-local wall-clock ID alone cannot identify a detached snapshot."""
    for base, parts in mixed.items():
        # Native writers keep one source. A mixed snapshot cannot independently
        # claim every overlapping attempt or choose among two plausible writers.
        sources = set().union(*parts.values())
        candidates = (base._replace(source=s) for s in sources if s >= 0)
        clean = [k for k in candidates if k in merged]
        if len(clean) > 1:
            raise InputIssue("混合来源的快照可能属于多个录制来源，请分别核对原始记录。")
        keys = list(parts) + clean
        anchor = keys[-1]
        group = merged[anchor]
        # Each suspect file must match a retained row in the single clean source.
        # With no clean source, require a shared row across all suspect copies.
        common = group
        for key in keys[:-1]:
            same = {n for n, r in merged[key].items()
                    if r is not None and n in common and group[n] == r and recording_source(r) is not None}
            if not same:
                raise InputIssue("来源不一致，缺少完全相同的重叠尝试，请分别核对原始记录。")
            if not clean:
                common = same
        merged.pop(anchor)
        for key in keys[:-1]:
            for n, r in merged.pop(key).items():
                retain(group, n, r, audit)
        merged[base] = group
    if mixed:
        audit["mixed_source_sessions"] = len(mixed)


def unattributed(audit, pending, file, key, row):
    """Count raw observations without inferring or mutating a writer's timeline."""
    pending.setdefault(key._replace(source=-1), Counter())[row.attempt] += 1
    file["unattributed_rows"] = file.get("unattributed_rows", 0)+1
    counts = audit.setdefault("unattributed", dict(
        rows=0, submitted=0, default_layout=0, non_submission=Counter(), same_attempt_rows=0))
    counts["rows"] += 1
    counts["default_layout"] += recording_source(row) is None
    if row.submission:
        counts["submitted"] += 1
    else:
        counts["non_submission"][row.event] += 1


def timing_only(aliases, merged, blocked, audit, pending):
    """Admit only locally witnessed clocks after native claims are final."""
    for key, files in aliases.items():
        group = merged.get(key, {})
        reserved = blocked.get(key, ())
        copies = {}
        for i, witnesses, candidates in files:
            # Check this file's own native attempts before admitting any alias.
            if any(group.get(n) and group[n].submission not in reserved for n in witnesses):
                for r in candidates:
                    copies.setdefault(r, []).append(i)
            else:
                for r in candidates:
                    unattributed(audit, pending, audit["files"][i-1], key, r)
        if not copies:
            continue
        # Identical parsed rows constitute one claim. Different clocks or
        # source spellings at the same attempt or submission remain ambiguous.
        attempts = Counter(r.attempt for r in copies)
        submissions = Counter(r.submission for r in copies)
        submissions.update(r.submission for r in group.values() if r)
        for r, origins in copies.items():
            if (r.attempt not in group and attempts[r.attempt] == 1
                    and r.submission not in reserved and submissions[r.submission] == 1):
                group[r.attempt] = r  # Its experiment_issue remains visible.
                audit["duplicates"] += len(origins)-1
            else:
                for i in origins:
                    unattributed(audit, pending, audit["files"][i-1], key, r)


def load(paths, limits=Limits(), policy=None):
    """Merge identical overlaps once. Any conflicting attempt is permanently quarantined."""
    if not paths:
        raise InputIssue("至少需要一个原生 CSV 文件。")
    if min(limits.files, limits.mib, limits.rows) < 1:
        raise InputIssue("输入上限必须为正整数。")
    if len(paths) > limits.files:
        raise InputIssue("输入文件太多，请分批处理或调整 --max-files。")
    paths, rings = snapshots(paths, limits.files)
    audit = dict(rings=rings, empty_files=0, input_rows=0, files=[], sessions=[], non_submission=Counter(), excluded=Counter(),
                 boundaries=Counter(), duplicates=0, conflicts=0, reused_submissions=0, reversed_input=0,
                 missing_attempts=0, invalid_rows=0, unterminated_tails=0)
    audit["experiment_issues"] = Counter()
    merged, previous, mixed = {}, {}, {}
    unassigned, aliases, blocked = {}, {}, {}
    total_bytes = 0
    for i, path in enumerate(paths, 1):
        local = Counter()
        ring = ""
        if path.parent.name in ("rate-v2","flight-v2") and re.fullmatch(r"frames-v2-[0-7]\.csv", path.name):
            ring = path.parent.name
            if ring == "rate-v2":
                rings["rate_v2_files"] += 1
            else:
                rings["flight_v2_files"] = rings.get("flight_v2_files", 0)+1
        elif path.parent.parent.name == "SkyReflight" and path.name == "cadence.csv":
            ring = "reflight"
        elif path.parent.parent.name == "SkyTrials" and re.fullmatch(r"cadence(?:-\d+-\d+)?\.csv", path.name):
            ring = "trial"
        try:
            with open_input(Path(path)) as fp:
                before = signature(fp)
                if before is not None:
                    total_bytes += before[0]
                if total_bytes > limits.mib * (1 << 20):
                    raise InputIssue("输入体积过大，请分批处理或调整 --max-mib。")
                records = list(read_stream(fp, len(paths) == 1, local, limits.rows-audit["input_rows"], ring, policy))
                if policy:
                    audit["flight_policy"] = policy.check_rows(records, local["input_rows"])
                # A source is a file-level discriminator only for homogeneous recordings.
                # Check the full label set before removing rows without provenance.
                sources, witnessed = {}, {}
                for r in records:
                    identity = (r.session_ns or 0, r.build, r.version)
                    src = recording_source(r)
                    sources.setdefault(identity, set()).add(src)
                    # int() also accepts signs, whitespace and leading zeroes.
                    if src is not None and src >= 0 and r.source_token == str(src):
                        witnessed.setdefault(identity, {}).setdefault(src, []).append(r.attempt)
                for identity, labels in sources.items():
                    base = Recording(*identity, ring, local["protocol"], -1)
                    if not base.session:
                        sources[identity] = base
                        continue
                    if 5 in labels and len(labels) > 1:
                        raise InputIssue("同一文件的同会话混用了重飞和其他来源，请核对原始记录。")
                    # A detached file containing only default layout rows proves
                    # no source. Validated native rings already require source 0.
                    seen = set(witnessed.get(identity, ()))
                    if not seen and labels == {None} and ring in ("rate-v2", "flight-v2"):
                        seen.add(0)
                    if not seen and ring in ("flight-v2", "reflight"):
                        raise InputIssue("该文件的会话缺少与原生目录一致的规范来源，请核对快照。")
                    if len(seen) > 1:
                        # Keep each suspect file separate until overlap can be verified.
                        key = base._replace(source=-i-1)
                        mixed.setdefault(base, {})[key] = seen
                    else:
                        key = base._replace(source=next(iter(seen), -1))
                    sources[identity] = key
                local_aliases = {}
                for r in records:
                    key = sources[(r.session_ns or 0, r.build, r.version)]
                    if key.session and (key.source == -1 or r.input_source not in range(256)
                                        or r.source_token != str(r.input_source)):
                        if (r.submission and key.source >= 0 and key.source == r.input_source
                                and r.experiment and r.experiment.issue == "source"):
                            local_aliases.setdefault(key, []).append(r)
                        else:
                            unattributed(audit, unassigned, local, key, r)
                        continue
                    ordered = merged.setdefault(key, {})
                    if r.attempt < previous.get(key, 0):
                        audit["reversed_input"] += 1
                    previous[key] = r.attempt
                    conflict = retain(ordered, r.attempt, r, audit)
                    if conflict:
                        # A quarantined attempt still owns every claimed number.
                        blocked.setdefault(key, set()).update(x.submission for x in conflict if x and x.submission)
                for key, candidates in local_aliases.items():
                    proof = witnessed[(key.session, key.build, key.version)][key.source]
                    aliases.setdefault(key, []).append((i, proof, candidates))
                del records, sources, witnessed, local_aliases
                if before != signature(fp):
                    raise InputIssue(f"第 {i} 份输入在读取时发生变化。请提供一组稳定快照。")
        except OSError:
            raise InputIssue(f"无法读取第 {i} 份输入。") from None
        if not local["input_rows"]:
            local["empty_file"] = 1
        audit["empty_files"] += local["empty_file"]
        audit["input_rows"] += local["input_rows"]
        audit["invalid_rows"] += local["malformed"]
        audit["unterminated_tails"] += local["unterminated_tail"]
        if local["legacy_source_column"]:
            audit["legacy_source_column"] = True
        local.pop("protocol", None)
        audit["files"].append(dict(file=i, **local))
    resolve_sources(merged, mixed, audit)
    # A numeric submission can belong to only one attempt per recording.
    for key, group in merged.items():
        audit["conflicts"] += sum(r is None for r in group.values())
        counts = Counter(r.submission for r in group.values() if r and r.submission)
        for n, r in group.items():
            if r and counts[r.submission] > 1:
                group[n] = None
                blocked.setdefault(key, set()).add(r.submission)
                audit["reused_submissions"] += 1
    timing_only(aliases, merged, blocked, audit, unassigned)
    if unassigned:
        for key, group in merged.items():
            # Count each unassigned input row once even when several sources
            # have the same numbers. This does not establish row identity.
            pending = unassigned.get(key._replace(source=-1))
            if pending:
                audit["unattributed"]["same_attempt_rows"] += sum(
                    pending.pop(n, 0) for n, r in group.items() if r is not None)
    return merged, audit


def receipt(r):
    """A zero is conclusive only when a presented handler actually fired."""
    if (r.session_ns is not None and r.received != 1) or not r.present_cb_s or r.present_cb_s < r.begin_s:
        return "unknown"
    if r.present_s is None or r.present_s < 0 or (r.present_s and r.present_s < r.begin_s):
        return "unknown"
    return "shown" if r.present_s else "zero"


def link(r):
    if (r.target_s or 0) > 0 and (r.callback_s or 0) > 0:
        return "link"
    if r.target_s == r.callback_s == 0:
        return "timer"
    return "unknown"


def exclusion(r, arc07):
    if r.live != 1:
        return "not_live" if r.live == 0 else "unknown_config"
    required = (r.aircraft, r.view, r.weather, r.period, r.route, r.quality)
    if (any(v is None or not 0 <= v < 65536 for v in required)
            or r.period > 3 or r.quality > 2 or r.rt not in (0, 1) or r.t2 not in (0, 1)
            or r.reset not in (0, 1)
            or r.planar not in (0, 1, None) or r.clear_pair not in (0, 1, None)
            or any(v is None or not 0 < v <= 131072 for v in (r.w, r.h, r.out_w, r.out_h))
            or (r.session_ns is not None and
                (r.history not in (0, 1) or any(v is None or not 0 <= v <= 255
                 for v in (r.input_source, r.camera_fix, r.clock))))):
        return "unknown_config"
    if arc07 and (r.aircraft, r.quality, r.rt, r.t2, r.view) != (7, 1, 1, 1, 0):
        return "filter"
    if r.sim_s is None or r.sim_s < 0 or link(r) == "unknown":
        return "invalid_clock"
    return ""


def attempt_cut(a, b):
    if b.attempt != a.attempt + 1:
        return "attempt_gap"
    if b.dropped != a.dropped:
        return "dropped"
    if b.gpu_errors != a.gpu_errors:
        return "gpu_state"
    if b.segment != a.segment:
        return "segment"
    begin = (b.begin_s - a.begin_s) * 1000
    elapsed = b.elapsed_ms - a.elapsed_ms
    if min(begin, elapsed) <= 0 or abs(begin - elapsed) > 1.:
        return "host_clock"
    # A retry can carry a region switch without ever creating a submission.
    if not b.submission and (b.history or b.reset or (b.marker or 0) & 128):
        return "history"
    if a.session_ns is None and a.source_token != b.source_token:
        return "legacy_source_change"
    if a.input_source != b.input_source:
        return "source"
    if b.input_source == 5 and a.marker != b.marker:
        return "reflight_stage"
    # Thermal and link samples are available before even an unsuccessful attempt.
    # A change confined to a retry is still a change of timing domain.
    if b.thermal != a.thermal or b.low_power != a.low_power:
        return "power"
    if link(a) != link(b) or link(b) == "unknown":
        return "link_change"
    if link(b) == "link" and (b.target_s <= a.target_s or b.callback_s <= a.callback_s):
        return "link_clock"
    return ""


def submission_cut(a, b, last_shown):
    if b.submission != a.submission + 1:
        return "submission_gap"
    if (receipt(a) == "unknown") != (receipt(b) == "unknown"):
        return "receipt_domain"
    if b.history or b.reset or ((b.marker or 0) | (a.marker or 0)) & 128:
        return "history"
    if any(getattr(a, k) != getattr(b, k) for k in CONFIG + ["w", "h", "out_w", "out_h"]):
        return "configuration"
    if (a.experiment.name if a.experiment else None) != (b.experiment.name if b.experiment else None):
        return "experiment"
    if b.sim_s < a.sim_s or (a.tick is not None and b.tick is not None and b.tick < a.tick):
        return "sim_clock"
    if last_shown is not None and receipt(b) == "shown" and b.present_s <= last_shown:
        return "presentation_clock"
    return ""


def legs(merged, audit, arc07=False):
    """Never join distinct attempts across slots by filename, mtime, or presentation time."""
    surfaces = {}
    serial = 0
    for i, key in enumerate(sorted(merged), 1):
        tag = f"S{i:03d}"
        data = merged.pop(key)
        rows = [data[n] for n in sorted(data) if data[n] is not None]
        del data
        if not rows:
            continue
        start = rows[0].attempt
        missing = sum(b.attempt - a.attempt - 1 for a, b in zip(rows, rows[1:]))
        flight = key.protocol == "flight-v2"
        entry = dict(session=tag, build=key.build, legacy=not key.session, rate_ring=key.origin=="rate-v2",
                     retained=len(rows),
                     first_attempt=start, last_attempt=rows[-1].attempt,
                     prefix_unknown=start > 1, missing_attempts=missing,
                     dropped_max=max(r.dropped for r in rows), last_event=rows[-1].event,
                     non_submission=Counter(), excluded=Counter(), boundaries=Counter(),
                     eligible=0, submitted=0)
        if key.session and key.source == -1:
            entry["mixed_source"] = True
        if flight:
            entry["flight_ring"] = key.origin == "flight-v2"
            entry["flight"] = experiments.flight_audit(rows)
        if all(r.input_source == 5 for r in rows):
            entry["reflight"] = experiments.reflight_audit(rows, flight)
        # Cumulative errors can predate the retained prefix. Never sum repeated totals.
        gpu_max = max((r.gpu_errors for r in rows if r.gpu_errors is not None), default=None)
        statuses = [r.status for r in rows if r.submission and r.status is not None]
        failures = statuses.count(5) if statuses else None
        entry.update(gpu_errors_max=gpu_max, gpu_failed_submissions=failures)
        if gpu_max or failures:
            audit["gpu_fault_sessions"] = audit.get("gpu_fault_sessions", 0)+1
        audit["sessions"].append(entry)
        audit["missing_attempts"] += missing
        reason = "retained_prefix" if start > 1 else "first"
        current = prev = last_shown = None
        prev_issue = ""
        for r in rows:
            # Outside samples do not participate in the selected timing domain.
            # Count one transition for each excluded block, not every menu frame.
            skip = exclusion(r, arc07) if r.submission else ""
            cut = attempt_cut(prev, r) if current and not skip else ""
            # Only a Tour258 link ticket just after the first submission can
            # be an early lead rejection. It is not a general in-flight retry.
            if (r.event == "tour_lead_early" and current and not cut
                    and (r.input_source != 4 or link(r) != "link" or current.rows[-1].submission != 1)):
                cut = "tour_origin"
            adjacent = prev and r.attempt == prev.attempt+1
            gpu_changed = (adjacent and None not in (prev.gpu_errors, r.gpu_errors)
                           and r.gpu_errors != prev.gpu_errors)
            if (r.submission and r.status == 5) or gpu_changed or (adjacent and r.dropped != prev.dropped):
                entry.setdefault("attempts", []).append(dict(
                    session=tag, run=None, build=r.build, segment=r.segment, kind="recorder_fault",
                    label="GPU 状态失败或错误、掉页计数变化", attempt=r.attempt,
                    right=r.submission or None, session_s=r.elapsed_ms / 1000.,
                    gpu_failed=bool(r.submission and r.status == 5),
                    gpu_errors=r.gpu_errors, previous_gpu_errors=prev.gpu_errors if adjacent else None,
                    dropped=r.dropped, previous_dropped=prev.dropped if adjacent else None))
            if not r.submission:
                audit["non_submission"][r.event] += 1
                entry["non_submission"][r.event] += 1
                active = current if not cut else None
                entry.setdefault("attempts", []).append(dict(
                    session=tag, run=active.name if active else None, build=r.build,
                    segment=r.segment, kind="attempt", label="未提交 · " + r.event,
                    attempt=r.attempt, attempt_event=r.event, right=None,
                    session_s=r.elapsed_ms / 1000., sim_s=None,
                    t_s=round(r.begin_s - active.rows[0].begin_s, 8) if active else None,
                    **experiments.ticket_info(r)))
                if r.event not in RETRY:
                    cut = "lifecycle" if current else ""
            else:
                entry["submitted"] += 1
                if skip:
                    audit["excluded"][skip] += 1
                    entry["excluded"][skip] += 1
                    cut = "outside" if current or reason != "outside" else ""
                elif current and not cut:
                    cut = submission_cut(current.rows[-1], r, last_shown)
            # An impossible ordinary/reflight ticket must remain visible even when
            # its mismatched profile also excludes the submission from timing.
            check = not skip or flight or r.input_source == 5
            issue = r.experiment.issue if r.experiment and check else ""
            if cut == "tour_origin":
                issue = cut
            # A leading retry can expose a broken ticket even before a timing
            # leg exists. Validate the pair without inventing a leg or switch.
            leading = (not current and prev and not prev_issue and prev.event in RETRY and not skip
                       and not r.history and not r.reset and not attempt_cut(prev, r))
            if (current or leading) and not cut and (prev.experiment or r.experiment):
                transition = experiments.transition(prev, r)
                if current:
                    cut = transition
                if transition and transition != "experiment":
                    issue = transition
                elif current and not cut:
                    change = experiments.policy_event(prev, r, current)
                    if change:
                        current.changes[r.attempt] = change
            if issue:
                audit["experiment_issues"][issue] += 1
                entry.setdefault("attempts", []).append(dict(
                    session=tag, run=None, build=r.build, segment=r.segment, kind="experiment_issue",
                    label="实验回执待核", issue=issue, attempt=r.attempt, right=r.submission or None,
                    session_s=r.elapsed_ms/1000.))
            prev, prev_issue = r, issue
            if cut:
                if current:
                    yield current
                current = last_shown = None
                reason = cut
                audit["boundaries"][cut] += 1
                entry["boundaries"][cut] += 1
            if not r.submission or skip:
                continue
            entry["eligible"] += 1
            if current is None:
                serial += 1
                surface = r.w, r.h, r.out_w, r.out_h
                conditions = {k: getattr(r, k) for k in CONFIG}
                conditions.update(build=r.build, segment=r.segment, timing=link(r),
                                  surface=surfaces.setdefault(surface, f"D{len(surfaces) + 1:02d}"),
                                  thermal=r.thermal if r.thermal in (0, 1, 2, 3) else None,
                                  low_power=r.low_power if r.low_power in (0, 1) else None)
                if r.input_source == 5:
                    conditions["reflight_stage"] = r.marker if r.marker in experiments.REFLIGHT else None
                current = Leg(f"R{serial:04d}", tag, conditions, reason, [])
            current.rows.append(r)
            if receipt(r) == "shown":
                last_shown = r.present_s
            elif receipt(r) == "unknown":
                last_shown = None
        if current:
            yield current
