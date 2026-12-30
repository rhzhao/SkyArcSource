"""Explicit, single-run A1 flight-v2 evidence. Never infer permissions from the CSV."""
from dataclasses import dataclass
from datetime import datetime
from itertools import groupby
import json
from pathlib import Path
import re
import stat

from experiments import FLIGHT, Policy, REFLIGHT
from intake import InputIssue, open_input, path_mode, receipt, signature

# Extend only after reviewing both native receipts and the emitted schema.
BUILDS = ("372", "373")
PLAN = """Aircraft(0) Start Pause Flyout(2) Reset Pause Reset Pause Reset Reset Pause Pause Home Start
          Home Period(3) Start Pause Reset Home Period(1) Start Pause Reset Home""".split()


def require(ok, message):
    if not ok:
        raise InputIssue("普通包策略核查未通过，" + message + "。")


def read(path, limit):
    with open_input(path) as fp:
        before = signature(fp)
        data = fp.read(limit+1)
        require(len(data) <= limit and before == signature(fp), "启动凭据过大或读取时发生变化")
    return data.decode("utf-8")


def unique(items):
    result = dict(items)
    require(len(result) == len(items), "运行清单字段重复")
    return result


def timestamp(text):
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    require(value.tzinfo is not None, "采集时间缺少时区")
    return value.timestamp()


def verify_log(log, build, named, run, sealed):
    lines = log.splitlines()
    auto = f"SkyArc A1 AutoLink build={build} key=1 mode=auto schema=flight-v2"
    policy = f"SkyArc A1 FlightPolicy build={build} periods=day,dusk schema=flight-v2"
    tokens = [s for s in lines if "SkyArc A1 FlightPolicy" in s or
              ("SkyArc A1 AutoLink" in s and not re.fullmatch(
                  r"SkyArc A1 AutoLink (?:(?:attached|started|running|stopped) arm=AutoLink "
                  r"preferred=(?:60|120) skipped=[0-9]+|(?:switch|state) preferred=(?:60|120) "
                  r"changes=[0-9]+ reason=[0-8] arm=AutoLink|recovery remaining=[0-9]+)", s))]
    require(tokens == [auto, policy], "缺少唯一且匹配的启动及策略回执")
    require(not any(s in log for s in (
        "SkyArc DuskLink", "SkyArc A1 DuskAudit", "SKYARC_DUSK_", "--reflight-dusk",
        "SkyArc j-live", "SkyArc j-slot", "Duo start",
        "SkyArc cadence unavailable", "SkyArc cadence flush incomplete", "Metal submission error",
        "Temporal submission failed", "full source fallback", "Disable facade history",
        "Facade history unavailable", "panicked at", "SkyArc reflight FAIL", "SkyArc reflight SKIP")),
        "发现试验、管线或采集异常")
    if not named:
        require("SkyArc reflight" not in log and "SkyArc cadence sealed" not in log,
                "普通飞行混入命名采集")
        return
    proof = [s for s in lines if any(t in s for t in (
        "SkyArc reflight PASS", "SkyArc reflight captured", "SkyArc cadence sealed"))]
    require(len(proof) == 3 and re.fullmatch(
        r"SkyArc reflight PASS aircraft=Arc07 stages=25 ms=[0-9]+ completed=[0-9]+ presented=[0-9]+ errors=0",
        proof[0]) and proof[1] == "SkyArc reflight captured run="+run
        and proof[2] == f"SkyArc cadence sealed attempts={sealed} dropped=0"
        and lines.index(policy) < lines.index(proof[0]), "重飞未通过、标签或封口不符")
    starts = [s for s in lines if "SkyArc reflight begin" in s]
    if starts:
        require(len(starts) == len(PLAN) and all(re.fullmatch(
            rf"SkyArc reflight begin stage={i} action={re.escape(a)} completed=[0-9]+ presented=[0-9]+", s)
            for i, (a, s) in enumerate(zip(PLAN, starts), 1)), "重飞动作顺序不符")


def bind(paths, arc07, root):
    require(arc07 and len(paths) == 1 and Path(paths[0]).absolute() == (root/"data/cadence.csv").absolute()
            and all(stat.S_ISDIR(path_mode(p)) for p in (root, root/"data"))
            and all(stat.S_ISREG(path_mode(p)) for p in (root/"run.json", root/"console.log", Path(paths[0]))),
            "请指定 --arc07 和同一目录下的单份 data/cadence.csv")
    try:
        m = json.loads(read(root/"run.json", 1 << 20), object_pairs_hook=unique)
        build, mode, period, run = m["build"], m["mode"], m["period"], m["run"]
        require(build in BUILDS and mode in ("normal", "refcap") and m["ring"] == "flight-v2"
                and run == root.name and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,47}", run)
                and not {"dusk_autolink", "overrides", "arm", "study", "SKYARC_DUSK_AUTOLINK"}.intersection(m),
                "运行清单、构建或来源不符")
        named = mode == "refcap"
        args = (["--quality", "1", "--scene-display-link", "--check-reflight", "--capture-reflight", run]
                if named else ["--fly", "--quality", "1", "--period", period])
        require(m["args"] == args and period in (("0",) if named else ("0", "1", "2", "3")),
                "启动参数或时段不符")
        version = m["before"]["version"]
        for check in (m["before"], m.get("after", m["before"])):
            require(check["version"] == version and check.get("installedBuild", build) == build,
                    "包版本或构建不一致")
        start, stop = timestamp(m["started"]), timestamp(m["completed"])
        require(start < stop, "采集起止时间不符")
        sealed = m["sealed"][0][0] if named else ""
        require((m["sealed"] == [[sealed, "0"]] and re.fullmatch(r"[1-9][0-9]*", sealed))
                if named else "sealed" not in m,
                "重飞封口缺失或重复")
        verify_log(read(root/"console.log", 8 << 20), build, named, run, sealed)
        return Evidence(int(build), mode, int(period), version, start, stop, sealed)
    except (AttributeError, IndexError, KeyError, OSError, OverflowError, RecursionError, TypeError, ValueError):
        raise InputIssue("无法核对普通包的运行清单或启动回执。") from None


@dataclass(frozen=True)
class Evidence:
    build: int
    mode: str
    period: int
    version: str
    start: float
    stop: float
    sealed: str

    header = """skyarc_v2 build segment attempt submission event dropped marker live aircraft route view period
        weather quality rt t2 reset phase w h out_w out_h thermal low_power target_s callback_s frame_s begin_s
        poll_end_s sim_end_s prepare_s acquire_s acquired_s commit_s cpu_end_s gpu_start_s gpu_end_s complete_cb_s
        present_s present_cb_s status elapsed_ms interval_ms jitter_ms step_error_ms wait_ms work_ms gpu_ms
        delivery_ms queued wall_ms step_ms tick blend sim_s x y z vx vy vz eye_x eye_y eye_z look_x look_y look_z
        up_x up_y up_z qx qy qz qw agl input_serial input_s pitch roll yaw lever hud hud_ms safe_area dirty
        stream uploads bytes planar clear_pair batches triangles replaced stale late allocated_bytes session_ns
        host_ms queue_pre poll_ms prior_tick gpu_errors late_current clock phase_ms camera_fix keys0 keys1 keys2
        brake airbrake throttle_rate raw_ms history received completed hud_pending input_source""".split() + [
            *FLIGHT, "use_rate"]

    def check_tokens(self, cells, index, r):
        # Preserve the capture protocol's exact integer spelling, including on inactive tickets.
        keys = ("build", "session_ns", "input_source", "marker", "attempt", "submission", "segment",
                "thermal", "low_power", "dropped", "gpu_errors", "received", "completed")
        if r.submission:
            keys += ("live", "aircraft", "route", "view", "quality", "period", "weather", "rt", "t2",
                     "clock", "camera_fix", "status", "w", "h", "out_w", "out_h")
        require(r.version == self.version and r.build == self.build
                and r.input_source == (5 if self.mode == "refcap" else 0)
                and cells[index["flight_mode"]] in ("0", "5")
                and all(re.fullmatch(r"0|[1-9][0-9]*", cells[index[k]]) for k in (
                    "flight_callbacks", "flight_skipped", "flight_pref_hz", "flight_changes", "flight_reason"))
                and all(cells[index[k]] == str(getattr(r, k)) for k in keys),
                "版本、来源、票据模式或序号不符")

    def check_rows(self, rows, count):
        named = self.mode == "refcap"
        require(rows and len(rows) == count and (not named or self.sealed == str(count))
                and all(r.attempt == i and r.session_ns == rows[0].session_ns and not r.experiment.issue
                        and r.dropped == r.gpu_errors == 0 and r.thermal in (0, 1, 2, 3) and r.low_power in (0, 1)
                        and (r.submission or (r.event in ("slot_before_step", "layout_drawable")
                                              and r.received == r.completed == 0))
                        for i, r in enumerate(rows, 1)), "记录不完整、尝试不连续或票据无效")
        origin = rows[0].session_ns / 1e9
        require(self.start-5 <= origin and origin+max(r.elapsed_ms for r in rows)/1000 <= self.stop+5,
                "会话与采集时间不符")
        require(all(a.segment <= b.segment for a, b in zip(rows, rows[1:]))
                and all(r.submission == i for i, r in enumerate((x for x in rows if x.submission), 1)),
                "分段回退或提交序号不连续")
        plan = REFLIGHT if named else {0: self.period}
        parts = [(k, list(g)) for k, g in groupby(rows, lambda r: r.marker)]
        require([m for m, _ in parts] == list(plan), "阶段不完整或顺序错误")
        prev = -1
        result = dict(build=self.build, mode=self.mode, dusk_active=0, dusk_fine_at_120=0,
                      thermal_or_power_hold=any(r.thermal >= 2 or r.low_power for r in rows))
        for m, part in parts:
            p = plan[m]
            sub = [r for r in part if r.submission]
            require(len(sub) >= (20 if named else 60) and sub[0].segment > prev
                    and all((r.live, r.aircraft, r.route, r.view, r.quality, r.period, r.weather, r.rt, r.t2,
                             r.clock, r.camera_fix, r.status, r.w, r.h, r.out_w, r.out_h, r.received, r.completed)
                            == (1,7,0,0,1,p,0,1,1,4,1,4,1536,1081,2853,2007,1,1) for r in sub),
                    "阶段、配置、提交或回执不符")
            prev = sub[-1].segment
            shown = [r.present_s for r in sub if receipt(r) == "shown"]
            require(len(shown) >= 20 and len(shown)*10 >= len(sub)*9
                    and all(a < b for a, b in zip(shown, shown[1:])), "阶段实显不足或乱序")
            active = [r for r in part if r.experiment.slot.slot_mode == 5]
            on = [r for r in active if r.submission]
            require((on and active[0].experiment.policy == Policy(60, 0, 0)) if p in (0, 1) else not active,
                    "策略与阶段不符或首张活动票未冷启")
            if p == 1:
                result["dusk_active"] += len(on)
                result["dusk_fine_at_120"] += sum(r.experiment.policy.pref_hz == 120
                                                  and 7 < r.experiment.slot.slot_tick_ms < 10 for r in on)
        return result
