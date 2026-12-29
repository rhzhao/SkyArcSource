#!/usr/bin/env python3
"""离线核查 Apple 原生飞行时间记录。仅使用 Python 3.9+ 标准库。"""
import argparse
from bisect import bisect_left
from collections import Counter
import csv
import json
import os
import secrets
from pathlib import Path
import sys

if __name__ == "__main__":
    # Isolated Python (-I) intentionally omits the script directory.
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from experiments import summary as experiment_summary, ticket_info
from findings import (FOUR_COUNTS, LABEL, SHORT_COUNTS, associations, findings,
                      four_beats, short_presentations)
from intake import INTERRUPTED, InputIssue, Limits, legs, load, receipt
from metrics import (CLOCK_TOL_S, edges, frame, policy_timings, rate_counts, submitted_phase,
                     summarize, windows)

SCHEMA = "apple_cadence/2"
BACKEND = "apple_native"
SOURCES = {0: "常规", 1: "诊断航线", 2: "手飞脚本", 3: "扩展手飞脚本", 4: "Tour258 固定复飞", 5: "重飞记录"}
NOTE = ("P 为实际呈现间隔，S 为仿真推进。P 与 S 的差按毫秒计。"
        "档位重复、同时出现的耗时或上传都不能单独证明原因。"
        "原生 GPU 时间窗可能重叠。wgpu 仅有独立的 CPU 口径，本工具不解析。")


def assess(leg, verified=False):
    """Create public records by explicit selection. Never serialize a source Row."""
    es = edges(leg)
    events = findings(leg, es)
    timings = policy_timings(leg, es)
    short, observations = short_presentations(leg, es, events)
    events.extend(observations)
    four, beats = four_beats(leg, es)
    events.extend(beats)
    starts = {}
    for e in events:
        if e["kind"] in ("bands","repeat"):
            starts.setdefault(e["right"], []).append(e)
    keys = dict(session=leg.session, run=leg.name)
    rows = leg.rows
    first, last = rows[0], rows[-1]
    source = SOURCES.get(first.input_source, "未知")
    if first.input_source == 5:
        stage = leg.condition.get("reflight_stage")
        source += f"阶段 {stage}" if stage else "阶段待核"
    if first.experiment and first.experiment.issue:
        source += "（回执待核）"
    if first.experiment and first.experiment.policy:
        # Only identify the exact anchor ticket. Multi-frame events may span a switch.
        for e in events:
            idx = (e.get("right") or 0) - first.submission
            if 0 <= idx < len(rows) and rows[idx].attempt == e["attempt"]:
                e.update(ticket_info(rows[idx]))
    states = Counter(receipt(r) for r in rows)
    start = frame(first)
    first_display = next((r for r in rows if receipt(r) == "shown"), None)
    result = dict(**keys, **leg.condition, reason=leg.reason,
                  input_label=source,
                  first_attempt=first.attempt, last_attempt=last.attempt,
                  first_submission=first.submission, last_submission=last.submission,
                  start_sim_s=first.sim_s, end_sim_s=last.sim_s,
                  run_span_s=last.begin_s-first.begin_s, submitted=len(rows), shown=states["shown"],
                  zero=states["zero"], missing=states["unknown"],
                  first_cpu_ms=start["cpu_ms"], first_wait_ms=start["wait_ms"],
                  first_gpu_ms=start["gpu_ms"], first_receipt=receipt(first),
                  first_shown_submission=first_display.submission if first_display else None,
                  first_display_ms=((first_display.present_s-first.begin_s)*1000.
                                    if first_display and first_display.present_s >= first.begin_s else None),
                  status_errors=sum(r.status == 5 for r in rows),
                  resets=sum(bool(r.reset) for r in rows),
                  history=sum(bool(r.history) for r in rows) if first.session_ns else None,
                  gpu_unavailable=sum(e["kind"] == "gpu_unknown" for e in events),
                  invalid_wait=sum(e["kind"] == "wait_invalid" for e in events),
                  phase_n=sum(submitted_phase(a, b) is not None for a, b in zip(rows, rows[1:])),
                  phase_flags=sum(e["kind"] == "phase" for e in events),
                  **experiment_summary(rows, leg.changes), **timings,
                  **rate_counts(rows), **summarize(es, starts))
    events.extend(leg.changes.values())
    tail = next((e for e in events if e["kind"] == "tail"), {})
    result.update(tail_zeros=tail.get("zeros", int(receipt(last)=="zero")),
                  tail_observed_ms=tail.get("tail_observed_ms"),
                  rate_flag=any(e["kind"] == "rate" for e in events))
    limitations = []
    if tail:
        limitations.append("段尾零回执缺少后续呈现锚点")
    elif result["tail_zeros"] and result["shown"]:
        limitations.append("单个尾零，上一呈现仍在途，未算停顿")
    if result["planar"] is None or result["clear_pair"] is None:
        limitations.append("晴空管线或平面倒影标记缺失")
    if not es:
        limitations.append("没有完整呈现间隔")
    else:
        for key, note in (("baseline_n", "局部基线不足"), ("movement_n", "无可靠位移时长"),
                          ("look_tested_n", "视向或机体参考不足"), ("up_tested_n", "相机上向参考不足"),
                          ("eye_tested_n", "相机位置参考不足"), ("gpu_n", "无直接 GPU 计时"),
                          ("g_n", "无连续 GPU 结束时刻"), ("cpu_n", "无 CPU 工作时长"),
                          ("wait_n", "无取帧等待时长"), ("hud_n", "无 HUD 计时"),
                          ("uploads_n", "无上传计数"), ("stream_n", "无流送标记"),
                          ("target_n", "无可用目标间隔"), ("callback_lag_n", "回调滞后不可判")):
            if not result[key]:
                limitations.append(note)
        if not result["fixed_n"]:
            limitations.append("插值依据不足")
        if not result["phase_n"]:
            limitations.append("无可核对的相位记录")
    if result["missing"]:
        limitations.append("缺回执处已切断")
    if first.session_ns is None:
        limitations.append("旧表无来源和历史标记")
    if first.experiment and first.experiment.issue:
        limitations.append("实验回执不全或不符")
    if first.input_source == 5 and not verified:
        limitations.append("重飞完整性需另核同次原生日志")
    if first.input_source not in SOURCES:
        limitations.append("输入来源未核实")
    if result["thermal"] is None or result["low_power"] is None:
        limitations.append("热档或低电量状态未知")
    if result["timing"] == "timer":
        limitations.append("无显示链接目标，定时驱动或启动阶段")
    result["limits"] = "、".join(limitations)
    result.update(short)
    result.update(four)
    return (result, [dict(**keys, **w) for w in windows(leg, es, starts)], events,
            [dict(**keys, **row) for row in associations(es)])


def analyze(paths, arc07=False, limits=Limits(), *, flight_run=None):
    policy = None
    if flight_run is not None:
        from flight_policy import bind
        policy = bind(paths, arc07, Path(flight_run))
    data, audit = load(paths, limits, policy)
    runs, spans, events, links = [], [], [], []
    for leg in legs(data, audit, arc07):
        row, bins, findings_rows, assoc = assess(leg, policy is not None)
        runs.append(row)
        spans.extend(bins)
        events.extend(findings_rows)
        links.extend(assoc)
    for session in audit["sessions"]:
        events.extend(session.pop("attempts", []))
    events.sort(key=lambda e: (int(e["session"][1:]), e["attempt"], e["kind"]))
    for key in ("submitted", "shown", "missing", "zero", "intervals", "bridges", "gpu_unavailable", "invalid_wait",
                "bands_n", "repeat_n", "recurrent_n", "bands_ge100_n", "repeat_ge100_n",
                "ge100_n", "ge100_direct_n", "ge100_bridge_n", "ge100_stall_n", *rate_counts([]), *SHORT_COUNTS, *FOUR_COUNTS):
        audit[key] = sum(r[key] for r in runs)
    audit["prefix_unknown"] = sum(s["prefix_unknown"] for s in audit["sessions"])
    audit["clock_breaks"] = sum(audit["boundaries"][key] for key in
                                 ("link_clock", "sim_clock", "host_clock", "presentation_clock", "submission_gap"))
    audit["filter"] = "arc07_balanced_rt_t2_view0" if arc07 else "all_live"
    audit["dropped_sessions"] = sum(s["dropped_max"] > 0 for s in audit["sessions"])
    audit["event_counts"] = Counter(e["kind"] for e in events)
    orders = Counter(e["clock_order"] for e in events if "clock_order" in e)
    if orders:
        audit["clock_order"] = orders
    if any("slot_switch_n" in r for r in runs):
        totals = ("slot_pref_60_n", "slot_pref_120_n", "slot_switch_n", "slot_state_n", "slot_cross_direct_n")
        controllers = {}
        for r in runs:
            if "slot_switch_n" not in r:
                continue
            key = (r["experiment"], r["input_source"])
            c = controllers.setdefault(key, dict(experiment=key[0], input_source=key[1],
                                                  **dict.fromkeys(totals, 0)))
            for k in totals:
                c[k] += r[k]
        audit["controllers"] = list(controllers.values())
        for k in totals:
            audit[k] = sum(c[k] for c in controllers.values())
    partial = any(audit[k] for k in ("empty_files", "invalid_rows", "unterminated_tails", "missing_attempts",
                                     "conflicts", "reused_submissions", "missing", "prefix_unknown", "dropped_sessions",
                                     "gpu_unavailable", "invalid_wait", "clock_breaks", "experiment_issues"))
    if audit.get("mixed_source_sessions") or audit.get("unattributed") or audit.get("legacy_source_column"):
        partial = True
    if audit.get("gpu_fault_sessions") or any(audit["non_submission"].get(k) for k in INTERRUPTED):
        partial = True
    if any(audit["excluded"][k] for k in ("unknown_config", "invalid_clock")):
        partial = True
    status = ("partial" if partial else "ok") if audit["intervals"] else "insufficient"
    if policy and (status != "ok" or len(audit["sessions"]) != 1 or audit["excluded"]
                   or audit["sessions"][0]["retained"] != audit["input_rows"]):
        raise InputIssue("普通包策略核查发现计时缺口、无效票据或混合会话。")
    return dict(schema=SCHEMA, backend=BACKEND, status=status, note=NOTE,
                audit=audit, runs=runs, windows=spans, events=events, associations=links)


def fmt(x, digits=2):
    if x is None or x == "":
        return "—"
    if isinstance(x, float):
        return f"{round(x, digits) or 0.:.{digits}f}"
    return str(x)


def intro(report):
    a = report["audit"]
    result = [f"Apple 原生飞行记录 · {len(a['sessions'])} 个会话，{len(report['runs'])} 个连续段",
              f"合规提交 {a['submitted']}，正值呈现 {a['shown']}，零回执 {a['zero']}，"
              f"缺回执 {a['missing']}，可测间隔 {a['intervals']}，其中桥接 {a['bridges']}。"]
    result.append(f"目标间隔进入时钟处理（use_rate）{a['use_rate_1_n']} 次，未进入 {a['use_rate_0_n']} 次，"
                  f"未知 {a['use_rate_unknown_n']} 次。已进入且步长可对照 {a['use_rate_checked_n']} 次，"
                  f"其中 step 与 raw 不同 {a['use_rate_changed_n']} 次。")
    result.append(f"重复档位样本 {a['recurrent_n']}，持续档位序列 {a['bands_n']} 组，"
                  f"其他周期候选 {a['repeat_n']} 组。间距中位数至少 100 ms 的分别为 "
                  f"{a['bands_ge100_n']} 和 {a['repeat_ge100_n']} 组。")
    result.append(f"单次呈现间隔至少 100 ms 共 {a['ge100_n']} 次，含桥接 {a['ge100_bridge_n']} 次，"
                  f"其中按局部对照判为停顿候选 {a['ge100_stall_n']} 次。重复档位只描述节奏。")
    if a["use_rate_guard_compatible_n"]:
        result.append(f"其中 {a['use_rate_guard_compatible_n']} 次与 100 至 150 ms 的时钟旁路条件相符。"
                      "记录无法证明内部估计是否重置。")
    rings = a["rings"]
    if rings["directories"] or rings["rate_v2_files"]:
        result.append(f"输入目录 {rings['directories']} 个，rate-v2 文件 {rings['rate_v2_files']} 份，"
                      f"自动选新环时略过顶层槽 {rings['omitted_top_slots']} 份。")
    if rings.get("flight_v2_files"):
        result.append(f"flight-v2 文件 {rings['flight_v2_files']} 份，独立合并。")
    interruptions = [f"{k} {a['non_submission'][k]}" for k in sorted(INTERRUPTED) if a["non_submission"].get(k)]
    if interruptions:
        result.append("中断记录包括" + "、".join(interruptions) + "。已分段，不能据此确认完成。")
    flights = [s["flight"] for s in a["sessions"] if "flight" in s]
    if flights:
        result.append(f"flight-v2 全部保留尝试中，定时票 {sum(x['timer_n'] for x in flights)}，"
                      f"未启用链接票 {sum(x['inactive_link_n'] for x in flights)}，"
                      f"活动票 {sum(x['active_n'] for x in flights)}，其中提交 {sum(x['active_submitted_n'] for x in flights)}，"
                      f"待核 {sum(x['unknown_n'] for x in flights)}。"
                      f"首条保留记录为模式 0 的会话 {sum(x['first_mode']==0 for x in flights)} 个。"
                      "模式 0 无法区分冷启、未获许可或条件不适用。")
    if "flight_policy" in a:
        p = a["flight_policy"]
        result.append(f"已核对构建 {p['build']} 的 {p['mode']} 启动与普通包票据，黄昏活动提交 "
                      f"{p['dusk_active']} 次，其中请求 120 Hz 并收到细拍 {p['dusk_fine_at_120']} 次。"
                      "不代表实际呈现帧率。")
        if p["thermal_or_power_hold"]:
            result.append("此趟出现热档限制或低电量，整趟不参与同温收益比较。")
    reflights = [s["reflight"] for s in a["sessions"] if "reflight" in s]
    if reflights:
        result.append(f"重飞会话 {len(reflights)} 个，其中 {sum(bool(x['missing_stages']) for x in reflights)} 个"
                      "缺合规阶段提交。" + ("已核对同次 25 步通过、捕获与封口记录。"
                                          if "flight_policy" in a else "完整性仍需核对同次原生日志。"))
        unconfirmed = sum(len(x["day_without_active"] or []) for x in reflights)
        if unconfirmed:
            result.append(f"有 {unconfirmed} 个带普通票据的重飞日间阶段未见活动提交。")
    if a.get("legacy_source_column"):
        result.append("旧版 v1 带有非原生来源列。仅按其变化切段，不用它确认录制来源。")
    if a.get("mixed_source_sessions"):
        result.append(f"来源混用的会话 {a['mixed_source_sessions']} 个，已按来源切段。请核对原始快照。")
    if a.get("unattributed"):
        u = a["unattributed"]
        result.append(f"来源不明的输入 {u['rows']} 行，含提交 {u['submitted']} 行、"
                      f"未提交 {u['rows']-u['submitted']} 行，布局拒收且来源为默认值的有 {u['default_layout']} 行。"
                      f"其中 {u['same_attempt_rows']} 行与保留尝试同号。已单列，未据此合并、去重或认定冲突。")
    if a.get("gpu_fault_sessions"):
        failures = sum(s.get("gpu_failed_submissions") or 0 for s in a["sessions"])
        result.append(f"有 GPU 失败或累计错误的会话 {a['gpu_fault_sessions']} 个，"
                      f"保留记录中明确失败的提交 {failures} 次。累计值可能包含记录起点之前的错误。")
    for c in a.get("controllers", []):
        result.append(f"{SOURCES[c['input_source']]} {c['experiment']} 偏好 60 Hz 的提交 {c['slot_pref_60_n']}，"
                      f"120 Hz 的提交 {c['slot_pref_120_n']}，连续票据内观察到换档 {c['slot_switch_n']} 次，"
                      f"同档状态变化 {c['slot_state_n']} 次，跨档直接呈现间隔 {c['slot_cross_direct_n']} 个。"
                      "请求值无法证明系统实际刷新率。")
    if report["status"] == "insufficient":
        result.append("没有可判定的连续呈现间隔。请核对采集范围和回执。")
    result.append(f"未提交 {sum(a['non_submission'].values())}，其中 live_end {a['non_submission'].get('live_end', 0)}，"
                  f"条件排除 {sum(a['excluded'].values())}，"
                  f"乱序 {a['reversed_input']}，重复 {a['duplicates']}，冲突 {a['conflicts']}，"
                  f"重复提交号隔离 {a['reused_submissions']} 行，缺尝试号 {a['missing_attempts']}，坏行 {a['invalid_rows']}，截断尾行 {a['unterminated_tails']}。")
    if a["event_counts"].get("tail"):
        result.append(f"有 {a['event_counts']['tail']} 段以零回执结束，尾部无闭合间隔，不计入最长间隔和最慢一秒。")
    if a["invalid_wait"] or a["gpu_unavailable"]:
        result.append(f"无效取帧等待 {a['invalid_wait']}，GPU 计时不可用 {a['gpu_unavailable']}，相关计量已留空。")
    orders = a.get("clock_order", {})
    if orders.get("commit_before_begin"):
        result.append(f"提交时标早于本次开始 {orders['commit_before_begin']} 次，已排除相关耗时。")
    if orders.get("commit_after_present"):
        result.append(f"提交时标晚于呈现时标 {orders['commit_after_present']} 次，已排除相关耗时。")
    if orders.get("present_before_gpu_end"):
        note = ("GPU 失败或累计错误另计，时标顺序无法说明故障原因。" if a.get("gpu_fault_sessions")
                else "不能据此认定故障。")
        result.append(f"呈现时标早于 GPU 结束时标 {orders['present_before_gpu_end']} 次。"
                      "保留呈现间隔，GPU 时序待核。" + note)
    if a["event_counts"].get("callback_order"):
        result.append(f"回调顺序单列 {a['event_counts']['callback_order']} 条，不据此排除 GPU 计时。")
        for k, sign, label in (("present_cb_minus_present_ms", -1, "呈现回调最多提前"),
                               ("complete_cb_minus_present_ms", 1, "完成回调最多晚到")):
            samples = ((e[k]*sign, e) for e in report["events"] if e["kind"] == "callback_order"
                       and e.get(k) is not None)
            dt, row = max(samples, key=lambda item: item[0], default=(0., None))
            if dt > 1000.*CLOCK_TOL_S:
                result.append(f"相对呈现时标，{label} {fmt(dt, 5)} ms（{row['session']}，尝试 {row['attempt']}）。")
    if a["empty_files"]:
        result.append(f"空文件或仅有表头 {a['empty_files']} 份，未据此推算遗漏时长。")
    if a["excluded"]:
        reasons = (("not_live", "非飞行"), ("filter", "筛选"), ("unknown_config", "条件缺失或无效"),
                   ("invalid_clock", "时钟无效"))
        result.append("排除项为" + "、".join(f"{name} {a['excluded'][k]}" for k, name in reasons
                                        if a["excluded"].get(k)) + "。")
    if a["experiment_issues"]:
        result.append(f"实验回执待核 {sum(a['experiment_issues'].values())} 条。"
                      "请按 events.csv 的 experiment_issue 复查，不据此认定实验有效。")
    if a["clock_breaks"]:
        result.append(f"计时或提交序号不连续 {a['clock_breaks']} 处，已分段。")
    if a["prefix_unknown"] or a["dropped_sessions"]:
        result.append(f"缺开头的会话 {a['prefix_unknown']}，有丢记录计数的会话 {a['dropped_sessions']}。")
    return result


# Representative rows by type, then by size. Full event lists are always exported.
RANK = {"stall": "p_ms", "tail": "zeros", "rate": "accumulated_ms", "same_sim": "p_ms", "phase": "phase_residual_ms",
        "camera": "look_residual", "motion": "err_ms", "repeat": "cycles", "travel": "travel_minus_sim_ms",
        "bridge": "p_ms", "cadence": "excess_ms", "receipt_missing": "right",
        "roll": "up_residual", "eye": "eye_residual",
        "gpu_unknown": "right", "wait_invalid": "right", "receipt_zero": "right", "bands": "cycles",
        "callback_order": "right"}


def highlights(report, n):
    buckets = {k: [] for k in RANK}
    for e in report["events"]:
        if e["kind"] in buckets:
            buckets[e["kind"]].append(e)
    for k, rows in buckets.items():
        rows.sort(key=lambda e: abs(e.get(RANK[k]) or 0.))
    shown = 0
    while shown < n and any(buckets.values()):
        for bucket in buckets.values():
            if bucket and shown < n:
                yield bucket.pop()
                shown += 1


def detail(e):
    if e.get("clock_order") == "present_before_gpu_end":
        return f"GPU 结束时标晚于呈现 {fmt(e['gpu_end_minus_present_ms'], 5)} ms"
    if e.get("clock_order") == "commit_before_begin":
        return f"提交时标早于开始 {fmt(-e['commit_minus_begin_ms'], 5)} ms"
    if e.get("clock_order") == "commit_after_present":
        return f"提交时标晚于呈现 {fmt(e.get('commit_minus_present_ms'), 5)} ms"
    if e["kind"] == "callback_order":
        return (f"相对呈现时标，呈现回调 {fmt(e['present_cb_minus_present_ms'], 5)} ms，"
                f"完成回调 {fmt(e['complete_cb_minus_present_ms'], 5)} ms")
    if "period_ms" in e:
        phase = {"short":"短步", "long":"长步"}.get(e.get("anchor_phase"))
        anchor = f"（{phase}起算）" if "partner_right" in e else ""
        scope = "同向间距" if phase and not anchor else "重复间距"
        profile = f"{e['band_steps']} 拍中位 {e['band_pattern_ms']} ms，" if e.get("band_steps") else ""
        return (f"{e['series']}{anchor}至 #{e['end_right']}，{profile}"
                f"呈现 {fmt(e['display_s'], 3)} 至 {fmt(e['end_display_s'], 3)} 秒，"
                f"{e['cycles']} 个{scope}均值 {fmt(e['period_mean_ms'])} ms，"
                f"范围 {fmt(e['period_min_ms'])} 至 {fmt(e['period_max_ms'])} ms")
    if e["kind"] == "tail":
        return f"共 {e['zeros']} 条，末次呈现至末提交开始 {fmt(e['tail_observed_ms'])} ms，完整时长未知"
    if e["kind"] == "rate":
        return f"推进比 {fmt(e['advance_ratio'], 4)}，累计差 {fmt(e['accumulated_ms'])} ms"
    if e["kind"] == "phase":
        return f"残差 {fmt(e['phase_residual_ms'], 4)} ms"
    if e["kind"] == "camera":
        control = e.get("body_control_deg", e.get("body_residual"))
        return f"视向偏离 {fmt(e.get('look_residual'), 5)}°，机体对照 {fmt(control, 5)}°"
    if e["kind"] == "roll":
        return f"上向偏离 {fmt(e.get('up_residual'), 5)}°"
    if e["kind"] == "eye":
        return f"眼位偏离 {fmt(e.get('eye_residual'))} mm"
    if "p_ms" in e:
        base = {"before": "此前单侧", "after": "此后单侧", "both": "双侧", "flanks": "整组前后",
                "wait_flanks": "整组等待前后"}.get(e.get("basis"), "局部")
        return f"P {fmt(e['p_ms'])}，S {fmt(e['s_ms'])}，{base}参考 {fmt(e.get('baseline_ms'))} ms"
    return f"尝试号 {e['attempt']}"


def local_windows(report):
    """Rank only populated non-overlapping five-second bins, within their own timing domains."""
    data = [w for w in report["windows"] if w["window"].endswith("s") and w["window"] != "after1s"
            and w["window_span_s"] >= 4.5 and w["adj_p_n"] >= 20]
    return sorted(data, key=lambda w:-w["adj_p_rms_ms"])


def switch_context(e, selected):
    """Rank direct switches against displayed groups only, within one run."""
    spans = selected.get((e["session"], e["run"]), ())
    right = e["right"]
    i = bisect_left(spans, (right,))
    if i:
        left, end, order = spans[i-1]
        if right <= end:
            return 0, order, f"#{left+1}–#{end} 串内换档"
        # A suffix of old tickets can still present after a later callback.
        first = e["first_old_after_callback"]
        if first is not None and first <= end:
            return 1, order, f"回调后仍有 #{left+1}–#{end} 串中旧票呈现"
    if i < len(spans) and spans[i][0] == right:
        left, end, order = spans[i]
        return 2, order, f"#{left+1}–#{end} 左锚已用新偏好"
    return 3, 0, ""


def display_notes(report, top):
    """Keep these short observations separate from the original ranked findings."""
    groups = [e for e in report["events"] if e["kind"] == "short_alternation"]
    changes = [e for e in report["events"] if "switch_callback_s" in e]
    nested = sum(e.get("nested_alternations", 0) for e in report["events"])
    if not groups and not changes and not nested:
        return []
    crossed = sum(bool(e.get("alternation_switch_n")) for e in groups)
    unknown = sum("alternation_switch_n" not in e for e in groups)
    nested_unknown = sum(e.get("nested_alternations", 0) for e in report["events"] if "slot_pref_hz" not in e)
    overview = f"约 12.5 与 25 ms 交替至少三个直接间隔，单列 {len(groups)} 组。"
    if groups:
        overview += f"单列组从左锚算起，跨票据偏好 {crossed} 组，偏好不可核 {unknown} 组。"
    if nested:
        overview += f"已有稳定节奏另含 {nested} 组，其中偏好不可核 {nested_unknown} 组。"
    lines = [overview + "仅描述实际呈现，无法据此推断系统刷新率或用户手感。"]
    if changes:
        lines.append("换档对照以首张带新偏好的票据回调为零点。晚于回调超过 20 ns 才计入旧票数。"
                     "回调不能确定设置偏好或实际改频的时刻。")
    labels = {(r["session"], r["run"]): r["input_label"] for r in report["runs"]}

    def display_origin(e):
        source = labels[e["session"], e["run"]]
        return f"{e['session']} {e['run']} {source}" + (f" {e['experiment']}" if e.get("experiment") else "")

    groups.sort(key=lambda e: (not e.get("alternation_switch_n"), -e["alternation_n"]))
    selected = {}
    for order, e in enumerate(groups[:top]):
        selected.setdefault((e["session"], e["run"]), []).append((e["left"], e["end_right"], order))
        ticket = ""
        prefix = "前 9 拍" if e["alternation_n"] > 9 else ""
        if "alternation_switch_n" in e:
            ticket = f"，左锚偏好 {e['left_pref_hz']} Hz，右端{prefix}偏好 {e['alternation_pref_hz']} Hz"
        if "first_switch_attempt" in e:
            ticket += f"，全串换档 {e['alternation_switch_n']} 次，首个换档尝试 {e['first_switch_attempt']}"
        lines.append(f"{display_origin(e)} 左锚 #{e['left']}，右端 #{e['right']}–#{e['end_right']}，"
                     f"{e['alternation_n']} 个间隔共 {fmt(e['alternation_ms'], 3)} ms，"
                     f"P {prefix}示例 {e['alternation_example_ms']} ms{ticket}。")
    for spans in selected.values():
        spans.sort()
    changes.sort(key=lambda e: switch_context(e, selected)[:2])
    for e in changes[:top]:
        context = switch_context(e, selected)[2]
        relation = f"（{context}）" if context else ""
        count = ("至少 " if e["old_after_callback_truncated"] else "共 ") + str(e["old_after_callback_n"])
        match = (f"首个匹配跨度 #{e['first_matched_tick_right']} 为 {fmt(e['first_matched_tick_ms'], 3)} ms"
                 if "first_matched_tick_right" in e else "连续记录中未见匹配跨度")
        previous = f"P 为 {fmt(e['previous_p_ms'], 3)} ms" if e["previous_p_ms"] is not None else "P 无法核实"
        lines.append(f"{display_origin(e)}{relation} 尝试 {e['attempt']}，#{e['right']} 票据偏好 "
                     f"{e['previous_pref_hz']}→{e['slot_pref_hz']} Hz，跨度 {fmt(e['slot_tick_ms'], 3)} ms。"
                     f"回调后呈现的旧票{count} 张，前票 #{e['left']} 的 {previous}，呈现相对该回调 "
                     f"{fmt(e['previous_display_minus_callback_ms'], 5)} ms。{match}。")
    return lines


SHORT_LABEL = dict(isolated="孤立", alternating="短交替内", uniform="局部等间隔",
                   band="稳定节奏内", group="相邻短帧", edge="邻拍不足")
UP_LABEL = dict(first="首升", repeat="再升", start_high="段首已在高档",
                unobserved="未见连续升档", unknown="偏好不可核")


def short_notes(report, top):
    """Independent display budget. Never displace a switch, train or stall."""
    a = report["audit"]
    total = a["short_detail_n"]
    lines = [f"短帧按 P < 14.5 ms 计。直接 {a['short_direct_n']} 个，其中约 8.33 ms 有 {a['short_8_n']} 个，"
             f"约 12.50 ms 有 {a['short_12_n']} 个，其他 {a['short_other_n']} 个。另有桥接 {a['short_bridge_n']} 个。",
             f"孤立 {a['short_isolated_n']}，短交替内 {a['short_alternating_n']}，已有稳定节奏内 {a['short_band_n']}，"
             f"局部等间隔 {a['short_uniform_n']}，其余相邻短帧 {a['short_group_n']}，邻拍不足 {a['short_edge_n']}。"
             "稳定高帧可产生短间隔。这里不判定顿挫、系统刷新率或原因。"]

    def ratio(n, checked):
        return f"{n}/{checked}" if checked else "—"

    first = ratio(a["short_first_anchor_n"], a["short_first_anchor_checked_n"])
    repeat = ratio(a["short_repeat_anchor_n"], a["short_repeat_anchor_checked_n"])
    if a["short_old_n"] or a["short_first_anchor_checked_n"] or a["short_repeat_anchor_checked_n"]:
        lines.append(f"升档前末票 N 的短帧数与可测数，首升 {first}，再升 {repeat}。"
                     f"关联旧票短帧 {a['short_old_n']} 张，其中在途时序可核 {a['short_inflight_checked_n']} 张，"
                     f"确认首升在途 {a['short_first_inflight_n']} 张、再升在途 {a['short_repeat_inflight_n']} 张。"
                     "以首张偏好 120 Hz 的票据回调为参照。回调无法定位偏好设置时刻。")
    if not total:
        return lines
    squeeze = ratio(a["short_squeeze_n"], a["short_squeeze_checked_n"])
    lines.append(f"单列明细 {total} 条，前 P 可测 {a['short_previous_n']} 条，G 可测 {a['short_g_n']} 条，"
                 f"等待变化可测 {a['short_delta_delivery_n']} 条。两侧 P 都至少长 4 ms 的挤压形态 "
                 f"{squeeze}。分母为明细中两侧都可测的条数。"
                 "G 为相邻 GPU 完成间隔，D 为 GPU 完成到实际呈现的等待，ΔD 取本票减前票。")
    if not top:
        return lines
    labels = {r["run"]:r["input_label"] for r in report["runs"]}

    def priority(e):
        old = e.get("up_offset", 1) <= 0
        return (not old, old and e["up_context"] != "first", old and e["up_offset"] != 0,
                e["short_squeeze"] is not True, e["p_ms"])

    samples = [e for e in report["events"] if e["kind"] == "short_present"]
    for e in sorted(samples, key=priority)[:top]:
        up = UP_LABEL[e["up_context"]]
        if "up_offset" in e:
            offset = e["up_offset"]
            up += f"新票 #{e['up_right']}（尝试 {e['up_attempt']}），本票在 N" + (f"{offset:+d}" if offset else "")
            if offset <= 0:
                verdict = {True:"已在途", False:"未在途", None:"在途待核"}[e["up_inflight"]]
                up += (f"，相对新票回调，CPU 结束 {fmt(e.get('up_cpu_end_minus_callback_ms'), 5)} ms，"
                       f"呈现 {fmt(e['up_display_minus_callback_ms'], 5)} ms，{verdict}")
        hz = f"，偏好 {e['slot_pref_hz']} Hz" if "slot_pref_hz" in e else ""
        lines.append(f"{e['session']} {e['run']} {labels[e['run']]} #{e['right']}（尝试 {e['attempt']}）"
                     f"呈现 {fmt(e['display_s'], 5)} 秒，{SHORT_LABEL[e['short_context']]}{hz}。"
                     f"前 P {fmt(e['previous_p_ms'], 5)}，P {fmt(e['p_ms'], 5)}，后 P {fmt(e['next_p_ms'], 5)}，"
                     f"G {fmt(e['g_ms'], 5)}，S {fmt(e['s_ms'], 5)}，D {fmt(e['previous_delivery_ms'], 5)}"
                     f"→{fmt(e['delivery_ms'], 5)}，ΔD {fmt(e['delta_delivery_ms'], 5)} ms。{up}。")
    return lines


def four_notes(report, top):
    a = report["audit"]
    lines = [f"四拍 4/5/7/4 在 {a['four_windows_n']} 个连续窗口中出现 {a['four_n']} 次。"
             "每组约 16.67、20.84、29.17、16.67 ms。滑动窗口可重叠，不等于停顿次数。"]
    if a["four_n"]:
        lines.append(f"第三拍仪表标记可核 {a['four_peak_hud_known_n']} 次，有标记 {a['four_peak_hud_n']} 次。"
                     f"四拍标记齐全 {a['four_hud_known_n']} 次，全无标记 {a['four_hud_clear_n']} 次。"
                     "标记只能说明同帧活动。")
    if top:
        samples = (e for e in report["events"] if e["kind"] == "four_beat")
        for _, e in zip(range(top), samples):
            lines.append(f"{e['session']} {e['run']} 第三拍 #{e['right']}，"
                         f"模拟 {fmt(e['sim_s'], 3)} 秒，段内呈现 {fmt(e['display_s'], 3)} 秒。"
                         f"P {fmt(e['p_ms'])}，G {fmt(e['g_ms'])}，ΔD {fmt(e['delta_delivery_ms'])}，"
                         f"距同一连续段上次第三拍 {fmt(e['four_gap_ms'])} ms。")
    return lines


def text_report(report, top):
    lines = intro(report)
    lines.extend(display_notes(report, top))
    lines.extend(short_notes(report, top))
    lines.extend(four_notes(report, top))
    long_runs = sorted((r for r in report["runs"] if r["intervals"]),
                       key=lambda r: -r["observed_s"])
    local = {}
    for w in local_windows(report):
        local.setdefault(w["run"], w)
    for r in long_runs[:8]:
        variant = " " + r["experiment"] if r.get("experiment") else ""
        lines.append(f"{r['session']} {r['run']} 构建 {r['build']} {r['input_label']}{variant} "
                     f"机型 {r['aircraft']} 视角 {r['view']} 时段 {r['period']} 画质 {r['quality']} "
                     f"RT {r['rt']} T2 {r['t2']} 晴空管线 {fmt(r['clear_pair'])} 平面倒影 {fmt(r['planar'])} 热档 {fmt(r['thermal'])}，{fmt(r['fps'])} fps，"
                     f"P99 {fmt(r['p99_ms'])} ms，推进比 {fmt(r['advance_ratio'], 4)}，"
                     f"累计差 {fmt(r['accumulated_ms'])} ms，"
                     f"S−P 均方根 {fmt(r['err_rms_ms'])} ms，长停顿 {r['stall_n']}，"
                     f"视向阶跃 {r['camera_n']}，周期候选 {r['repeat_n']}。"
                     + (f" {r['limits']}。" if r["limits"] else ""))
        lines.append(f"  相邻直接间隔 |ΔP| 样本 {r['adj_p_n']}，RMS {fmt(r['adj_p_rms_ms'])} ms，"
                     f"P95 {fmt(r['adj_p_p95_ms'])} ms。重复档位 {r['recurrent_n']} 次，"
                     f"持续序列 {r['bands_n']} 组，P ≥ 100 ms 有 {r['ge100_n']} 次。"
                     f"位移样本 {r['movement_n']}，位移时长−P 与位移时长−S 的 RMS 分别为 "
                     f"{fmt(r['travel_err_rms_ms'])} 和 {fmt(r['travel_minus_sim_rms_ms'])} ms。")
        if r["run"] in local:
            w = local[r["run"]]
            lines.append(f"  合格五秒窗中变化最大的一窗为 {w['window']}，相邻直接间隔 |ΔP| RMS "
                         f"{fmt(w['adj_p_rms_ms'])} ms，共 {w['adj_p_n']} 对。")
    if len(long_runs) > 8:
        lines.append("还有其他连续段，完整分组见 JSON 或 Markdown。")
    for e in highlights(report, top):
        simultaneous = f" · 同现 {e['concurrent']}" if e.get("concurrent") else ""
        lines.append(f"{e['run']} #{e['right']} 提交开始 {fmt(e['t_s'], 3)} 秒 · "
                     f"{e['label']} · {detail(e)}{simultaneous}")
    lines.append(NOTE)
    return "\n".join(lines)


def table(lines, headers, records):
    lines.extend(["|" + "|".join(headers) + "|", "|" + "---|"*len(headers)])
    for row in records:
        lines.append("|" + "|".join(fmt(v) for v in row) + "|")
    lines.append("")


def markdown(report, top):
    a, runs = report["audit"], report["runs"]
    lines = ["# Apple 原生飞行诊断", "", *intro(report), "", NOTE, "",
             "时间单位为毫秒。事件定位使用段内秒数和提交号。热档、配置、计时域、历史切换与记录缺口分开计算。"
             "段首是保留下来的第一条合规提交，可能处于冷启动、飞行中段或切换之后。空项表示缺少依据。", "",
             "## 运行条件", ""]
    table(lines, ["会话", "段", "构建", "原段号", "机型", "视角", "时段", "天气", "画质",
                  "RT", "T2", "晴空管线", "平面倒影", "尺寸组", "时钟", "相机", "输入", "热档", "低电量", "计时来源"],
          [(r["session"], r["run"], r["build"], r["segment"], r["aircraft"], r["view"],
            r["period"], r["weather"], r["quality"], r["rt"], r["t2"], r["clear_pair"], r["planar"], r["surface"], r["clock"],
            r["camera_fix"], r["input_label"], r["thermal"], r["low_power"], r["timing"]) for r in runs])
    table(lines, ["段", "use_rate=1", "use_rate=0", "未知", "进入后可对照", "其中步长变化", "符合旁路条件"],
          [(r["run"], r["use_rate_1_n"], r["use_rate_0_n"], r["use_rate_unknown_n"],
            r["use_rate_checked_n"], r["use_rate_changed_n"], r["use_rate_guard_compatible_n"]) for r in runs])
    trials = [r for r in runs if r.get("experiment")]
    if trials:
        lines.extend(["## 调度与实验回执", "",
                      "跨度是已消费的显示链接票据时长，最短时长仅为请求。阴影路径为编码回执。"
                      "增量只取直接相邻尝试中的合规提交，无法证明画面、应用包、实际准入或复用正确。", ""])
        table(lines, ["段", "回执组", "连续提交对", "票据跨度中位", "最短时长请求", "跳拍增量",
                      "命中", "原图重绘", "全量", "局部", "只合成", "失效增量", "放弃增量"],
              [[r.get(k) for k in ("run","experiment","experiment_pairs_n","slot_tick_p50_ms",
                                   "slot_hold_request_n","slot_skipped_delta","ls_hit_n","ls_original_n",
                                   "ls_full_n","ls_partial_n","ls_resolve_n","ls_invalidation_delta",
                                   "ls_drop_delta")] for r in trials])
    flights = [s for s in a["sessions"] if "flight" in s]
    if flights:
        lines.extend(["## 普通包票据", "",
                      "按全部保留尝试计，含未提交和筛选外记录。起点是最早保留记录。"
                      "首次活动尝试与首次活动提交可能来自不同票据。前置零票从起点数到中断。"
                      "冷启可以沿用链接计数，首张活动票的回调数可以大于一。", ""])
        table(lines, ["会话","来源","首模式","前置零票","定时","链接未启用","活动","待核","活动提交数",
                      "首活动尝试","该票事件","该票请求 Hz","该票原因","该票回调累计","首活动提交的尝试号","提交号"],
              [[s["session"], *(s["flight"][k] for k in ("input_source","first_mode","zero_prefix_n","timer_n",
                  "inactive_link_n","active_n","unknown_n","active_submitted_n","first_active_attempt",
                  "first_active_event","first_active_pref_hz","first_active_reason","first_active_callbacks",
                  "first_active_submission_attempt","first_active_submission"))]
               for s in flights])
    reflights = [s for s in a["sessions"] if "reflight" in s]
    if reflights:
        lines.extend(["## 重飞覆盖", "",
                      "按来源、阶段、提交配置和票据核查，独立于飞行筛选与计时可用性。"
                      "活动列为空表示未记录普通票据组。"
                      "零表示本阶段没有观察到合规活动提交。此表不能证明命名采集正常结束。", ""])
        table(lines, ["会话","阶段","阶段记录提交","其中活动"],
              [[s["session"], k, n, (s["reflight"]["active_by_stage"] or {}).get(k)]
               for s in reflights for k,n in s["reflight"]["submitted_by_stage"].items()])
    adaptive = [r for r in runs if "slot_pref_first_hz" in r]
    if adaptive:
        lines.extend(["## 自动选档", "",
                      "按入场票据上的请求分组。仅统计两端同档的直接呈现间隔。跨档和桥接间隔保留在总表。"
                      "G 是连续 GPU 完成时刻之差。细拍为票据跨度大于 7 且小于 10 毫秒。"
                      "匹配子集要求两端的票据跨度均符合请求对应范围，120 取细拍，60 取 14.667 至 18.667 毫秒。", ""])
        table(lines, ["段", "偏好 Hz", "提交", "细拍", "直接间隔", "P50", "P95", "S50", "G 样本", "G50", "S−P RMS", "匹配子集", "子集 P50"],
              [[r["run"], hz, r[f"slot_pref_{hz}_n"],
                r["slot_fine_at_120_n"] if hz == 120 else r["slot_fine_tick_n"]-r["slot_fine_at_120_n"],
                *(r[f"slot_{hz}_{k}"] for k in ("direct_n","p50_ms","p95_ms","s50_ms","g_n","g50_ms","err_rms_ms",
                                                    "matched_tick_n","matched_tick_p50_ms"))]
               for r in adaptive for hz in (60,120) if r[f"slot_pref_{hz}_n"]])
        lines.extend(["同请求的相邻变化要求三条连续提交均为该档。"
                      "匹配子集也要求三张票据跨度均达标。未跨档、跨拒收或缺回执配对。", ""])
        table(lines, ["段","偏好 Hz","相邻对","ΔP RMS","绝对 ΔP P95","P ≥ 100 ms","位移样本",
                      "位移−P RMS","位移−S RMS","匹配相邻对","匹配 ΔP RMS","匹配 S−P RMS"],
              [[r["run"], hz, *(r[f"slot_{hz}_{k}"] for k in
                ("adj_p_n","adj_p_rms_ms","adj_p_p95_ms","ge100_n","movement_n","travel_err_rms_ms",
                 "travel_minus_sim_rms_ms","matched_tick_adj_p_n","matched_tick_adj_p_rms_ms","matched_tick_err_rms_ms"))]
               for r in adaptive for hz in (60,120) if r[f"slot_pref_{hz}_n"]])
        changes = [e for e in report["events"] if e["kind"] in ("slot_switch","slot_state")]
        if changes and top:
            lines.extend(["变更定位在首次观察新请求或同档状态的尝试。未提交时提交号留空。"
                          "仅在直接呈现间隔上附记 P、S 和 G。"
                          "原因码来自控制器，无法单独确定具体触发帧或性能影响。完整记录见 events.csv。", ""])
            table(lines, ["段", "段内秒", "尝试", "提交", "原 Hz", "新 Hz", "累计切换", "原码", "新码", "控制器记录", "P", "S", "G"],
                  [[e.get(k) for k in ("run","t_s","attempt","right","previous_pref_hz","slot_pref_hz",
                                        "slot_changes","previous_reason","slot_reason","slot_reason_label",
                                        "p_ms","s_ms","g_ms")] for e in changes[:top]])
    notes = display_notes(report, top)
    if notes:
        lines.extend(["## 短时交替与换档对照", "", *("- "+line for line in notes), ""])
    lines.extend(["## 直接短帧与升档前在途票", "", *("- "+s for s in short_notes(report, top)), "",
                  "各段独立计数。局部等间隔和稳定节奏只在升档旧票处另列明细。"
                  "桥接不作直接对照，缺测处截断。完整明细见 events.csv 的 short_present。", ""])
    table(lines, ["段", "直接 P", "短 P", "约 8.33", "约 12.50", "短桥接", "孤立", "短交替内", "稳定节奏内",
                  "局部等间隔", "相邻短帧", "邻拍不足", "明细", "挤压", "两侧可测"],
          [[r[k] for k in ("run", "direct_n", "short_direct_n", "short_8_n", "short_12_n", "short_bridge_n",
                            "short_isolated_n", "short_alternating_n", "short_band_n", "short_uniform_n",
                            "short_group_n", "short_edge_n", "short_detail_n", "short_squeeze_n", "short_squeeze_checked_n")]
           for r in runs])
    if adaptive:
        table(lines, ["段", "段首偏好 Hz", "首升 N 可测", "其中短帧", "再升 N 可测", "其中短帧",
                      "旧票短帧", "在途可核", "首升在途短", "再升在途短"],
              [[r[k] for k in ("run", "slot_pref_first_hz", "short_first_anchor_checked_n", "short_first_anchor_n",
                                "short_repeat_anchor_checked_n", "short_repeat_anchor_n", "short_old_n",
                                "short_inflight_checked_n", "short_first_inflight_n", "short_repeat_inflight_n")]
               for r in adaptive])
    lines.extend(["## 呈现与推进", "",
                  "长停顿需相对同段局部参考显著延长，常态低帧率和规律档位另计。"
                  "短段没有足够基线时，零个候选不能证明运行平稳。额外慢帧不含已归入长停顿的样本。"
                  "推进比是累计 S 除以累计 P。尾部时长从末次正呈现算到末提交开始，不推断之后何时恢复。", ""])
    table(lines, ["段", "提交", "呈现", "零", "缺", "间隔", "fps", "P50", "P95", "P99", "最长", "最慢一秒",
                  "尾零", "尾部时长", "推进比", "累计差",
                  "S−P RMS", "基线样本", "额外慢帧", "长停顿", "零步", "短周期"],
          [(r["run"], r["submitted"], r["shown"], r["zero"], r["missing"], r["intervals"],
            r["fps"], r["p50_ms"], r["p95_ms"], r["p99_ms"], r["longest_ms"], r["worst_1s"],
            r["tail_zeros"], r["tail_observed_ms"], fmt(r["advance_ratio"], 4), r["accumulated_ms"], r["err_rms_ms"],
            r["baseline_n"], r["cadence_n"], r["stall_n"], r["zero_sim_n"], r["repeat_n"]) for r in runs])
    lines.extend(["## 相邻呈现与重复节奏", "",
                  "相邻变化 |ΔP| 只在相邻两个直接呈现间隔之间计算。含桥接的独立口径见 CSV。"
                  "重复档位样本与持续序列分别计数。间距列按重复事件的呈现间距中位数分组，"
                  "单次 P 至少 100 ms 列按实际间隔计数。两者不可相加。", ""])
    table(lines, ["段","相邻对","ΔP RMS","绝对 ΔP P95","最大绝对 ΔP","最大处提交","重复档位样本",
                  "档位序列","其中间距 ≥100 ms","其他周期","其中间距 ≥100 ms","P ≥100 ms","其中桥接"],
          [[r[k] for k in ("run","adj_p_n","adj_p_rms_ms","adj_p_p95_ms","adj_p_max_ms","adj_p_max_right",
                            "recurrent_n","bands_n","bands_ge100_n","repeat_n","repeat_ge100_n",
                            "ge100_n","ge100_bridge_n")] for r in runs])
    lines.extend(["## 历史四拍与仪表标记", "", *("- "+s for s in four_notes(report, top)), "",
                  "G 为相邻 GPU 完成间隔，ΔD 为完成到上屏等待时间的变化。"
                  "完整明细见 events.csv 的 four_beat，缺测与重试处截断。", ""])
    local = local_windows(report)
    if local and top:
        lines.extend(["按相邻直接间隔变化 RMS 排列五秒窗。只列首末提交相距至少 4.5 秒且至少 20 对的窗口。"
                      "时间按段内提交开始计，完整窗口清单在 windows.csv。", ""])
        table(lines, ["段","窗口","首提交","末提交","相邻对","ΔP RMS","绝对 ΔP P95","重复档位样本","位移−P RMS"],
              [[w[k] for k in ("run","window","first","last","adj_p_n","adj_p_rms_ms","adj_p_p95_ms",
                                 "recurrent_n","travel_err_rms_ms")] for w in local[:top]])
    bands = sorted((e for e in report["events"] if e["kind"]=="bands"),
                   key=lambda e:e["display_s"]-e["end_display_s"])
    if bands and top:
        lines.extend(["按持续时间列出重复档位。仅在各拍稳定时展示每拍间隔中位数，起点取本组的首个定位事件。", ""])
        table(lines, ["段","首提交","末提交","呈现起点秒","终点秒","完整间距数","间距均值","最小","最大","各拍中位 ms","前九个实际 P 示例 ms"],
              [[e.get(k) for k in ("run","right","end_right","display_s","end_display_s","cycles",
                                    "period_mean_ms","period_min_ms","period_max_ms","band_pattern_ms","band_example_ms")]
               for e in bands[:top]])
    lines.extend(["## 动作与呈现匹配", "",
                  "只计直接间隔。位移时长取机体位移除以两端速度均值，速度低于每秒 1 米或资料缺失时留空。"
                  "差值以毫秒计，P95 按绝对值。急转和变速会影响估算。", ""])
    table(lines, ["段","直接样本","S−P RMS","S−P P95","位移样本","位移−P RMS","位移−P P95","位移−S RMS","位移−S P95"],
          [[r[k] for k in ("run","direct_n","direct_err_rms_ms","direct_err_p95_ms","movement_n",
                            "travel_err_rms_ms","travel_err_p95_ms","travel_minus_sim_rms_ms",
                            "travel_minus_sim_p95_ms")] for r in runs])
    lines.extend(["## 运动与相机", "",
                  "位移折算时长为相邻机体位移除以两端速度均值。急转、变速和极低速度会影响估算。"
                  "视向和机体偏离按仿真时间计算。局部偏离按两侧短窗速率复核，并以宽窗偏离为上限。"
                  "实际步幅与参考偏离分别报告。"
                  "运动和相机候选仍需回看操纵过程。", ""])
    table(lines, ["段", "位移样本", "位移时长−S RMS", "目标样本", "目标−P RMS", "固定步残差 RMS",
                  "视向样本", "可筛视向样本", "视向步幅 P95 °", "视向局部 P95 °", "宽窗 P95 °", "机体 P95 °", "眼位步幅 P95 mm", "眼位偏离 P95 mm", "推进候选", "视向候选", "上向候选", "眼位候选"],
          [(r["run"], r["movement_n"], fmt(r["travel_minus_sim_rms_ms"], 5), r["target_n"],
            r["target_err_rms_ms"], fmt(r["fixed_err_rms_ms"], 7), r["look_n"], r["look_tested_n"],
            fmt(r["look_step_p95_deg"], 5), fmt(r["look_p95_deg"], 5), fmt(r["look_wide_p95_deg"], 5),
            fmt(r["body_p95_deg"], 5), fmt(r["eye_step_p95_mm"], 3), fmt(r["eye_p95_mm"], 3),
            r["motion_n"], r["camera_n"], r["roll_n"], r["eye_n"]) for r in runs])
    lines.extend(["## 段首和在途时间", "",
                  "第一列时间取第一条在册提交的 CPU 工作量。首次呈现从该提交的开始时刻计起。"
                  "其余计时均取直接间隔的右端提交，回调至呈现不代表完整输入延迟。", ""])
    table(lines, ["段", "首提交 CPU", "首次呈现", "CPU 中位", "等待中位", "GPU 中位", "回调滞后 P95", "不可判定项"],
          [(r["run"], r["first_cpu_ms"], r["first_display_ms"], r["cpu_p50_ms"],
            r["wait_p50_ms"], r["gpu_p50_ms"], r["callback_lag_p95_ms"], r["limits"]) for r in runs])
    lines.extend(["## 复查示例", "",
                  "事件表按种类择例，完整清单见 events.csv。周期在实际呈现时刻上计算，至少六个完整间距。"
                  "长短步交替时，从同方向起点算到下一同方向起点。单列的长步或短步只描述该方向的间距，"
                  "两种间距可能同时出现。段内秒以对应提交开始为准。"
                  "同现统计排除段首 0.5 秒、桥接与缺少双侧参考的间隔。仅比较本提交及前一直接间隔的资源标记，"
                  "管线排队会带来更长时差。GPU 完成间隔与交付等待为呈现间隔的分解项，单独标记。", ""])
    table(lines, ["段", "提交号", "段内秒", "仿真秒", "事件", "观测", "同时出现"],
          [(e["run"], e["right"], fmt(e["t_s"], 4), fmt(e["sim_s"], 4),
            e["label"], detail(e), e.get("concurrent")) for e in highlights(report, top)])
    examples = [a for a in report["associations"] if a["at_event"] and a["role"]=="coincidence"][:top]
    if examples:
        lines.extend(["## 同现计数示例", "",
                      "段内 0.5 秒后的直接间隔，按记录顺序列出有同现的信号。"
                      "每个分母只含该信号有值的样本。两组各至少五个样本仅表示分母达标。"
                      "完整对照含零次同现，见 associations.csv。", ""])
        table(lines, ["段", "候选", "信号", "候选中", "其他时刻", "两组分母达标"],
              [(row["run"], LABEL[row["kind"]], row["signal"],
                f"{row['at_event']}/{row['event_n']}", f"{row['elsewhere']}/{row['other_n']}",
                "是" if row["sufficient"] else "否") for row in examples])
    lines.extend(["## 记录边界", "",
                  "无法从这些列确认设备刷新率、实际触控到屏幕的全程延迟、用户感知或逐对象场景一致性。"
                  "常规输入标记只代表应用记录的来源。完整的分窗分母、条件同现与未提交事件计数见导出文件。", ""])
    table(lines, ["会话", "最早尝试", "末次尝试", "缺尝试号", "累积丢记录最大值", "未提交", "排除提交",
                  "累计 GPU 错误最大值", "失败提交"],
          [(s["session"], s["first_attempt"], s["last_attempt"], s["missing_attempts"],
            s["dropped_max"], sum(s["non_submission"].values()), sum(s["excluded"].values()),
            s.get("gpu_errors_max"), s.get("gpu_failed_submissions"))
           for s in a["sessions"]])
    return "\n".join(lines)


def save_table(path, rows, initial):
    fields = dict.fromkeys(initial)
    # Preserve the original dynamic column order before appending new fields.
    tails = {"short_present": {}, "four_beat": {}}
    for row in rows:
        tails.get(row.get("kind"), fields).update(dict.fromkeys(row))
    for name, counts in (("short_present", SHORT_COUNTS), ("four_beat", FOUR_COUNTS)):
        for key in counts:
            if key in fields:
                tails[name][key] = fields.pop(key)
        fields.update(tails[name])
    fields = list(fields)
    with private_output(path) as fp:
        writer = csv.DictWriter(fp, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def json_text(result):
    return json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def write_json(result, fp):
    # The event table may be large. Avoid an extra complete output copy.
    json.dump(result, fp, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    fp.write("\n")


TABLES = (("summary", "runs", ["session", "run", "build", "segment", "intervals"]),
          ("windows", "windows", ["session", "run", "window", "intervals"]),
          ("events", "events", ["session", "run", "kind", "label", "attempt", "right", "t_s", "session_s", "sim_s"]),
          ("associations", "associations", ["session", "run", "kind", "signal", "role", "offset",
                                            "at_event", "event_n", "elsewhere", "other_n", "sufficient"]))
NAMES = ["report.md", "summary.json", *(name + ".csv" for name, _, _ in TABLES)]


def private_output(path):
    return open(path, "x", encoding="utf-8", newline="", opener=lambda p, flags: os.open(p, flags, 0o600))


def check_output(out):
    try:
        if out.is_symlink() or (out.exists() and not out.is_dir()):
            raise InputIssue("输出位置应为普通目录，不能是符号链接。")
        if any((out / name).exists() or (out / name).is_symlink() for name in NAMES):
            raise InputIssue("输出已有同名文件。请用新的 --out 目录保留上次证据。")
    except OSError:
        raise InputIssue("无法检查输出目录。") from None


def export(report, out, top):
    """Publish a new directory together, or stage files inside a pre-existing folder."""
    check_output(out)
    try:
        existing = out.exists()
        tag = ".cadence-incomplete-" + secrets.token_hex(8)
        if existing:
            paths = {name: out/(tag+"-"+name) for name in NAMES}
        else:
            staged = out.parent/tag
            staged.mkdir(mode=0o700, parents=True)
            paths = {name: staged/name for name in NAMES}
        with private_output(paths["summary.json"]) as fp:
            write_json(report, fp)
        for name, key, columns in TABLES:
            save_table(paths[name + ".csv"], report[key], columns)
        with private_output(paths["report.md"]) as fp:
            fp.write(markdown(report, top))
        check_output(out)
        if existing:
            for name in NAMES:
                paths[name].rename(out/name)
        elif not out.exists():
            staged.rename(out)
        else:
            raise InputIssue("生成期间输出位置发生变化，请另选目录。")
    except OSError:
        raise InputIssue("输出未完成。请检查权限和空间，保留的隐藏中间文件不是完整报告。") from None


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputIssue("参数无效，请使用 --help 查看示例。")


def main(argv=None):
    parser = Parser(description=__doc__, epilog="python3 diagnose.py SkyFramePacing/ --out report")
    parser.add_argument("files", nargs="+", metavar="INPUT", type=Path, help="原生 CSV 或滚动槽目录。SkyFramePacing/ 下的 rate-v2/ 与 flight-v2/ 分开读取")
    parser.add_argument("--out", metavar="DIR", help="导出 JSON、CSV 和 Markdown")
    parser.add_argument("--json", action="store_true", help="标准输出只写 JSON")
    parser.add_argument("--top", type=int, default=12, help="终端及 Markdown 示例条数，默认 12")
    for key, default, label in (("files", Limits.files, "文件数量"), ("mib", Limits.mib, "总输入 MiB"),
                                ("rows", Limits.rows, "总数据行数")):
        parser.add_argument("--max-" + key, type=int, default=default, metavar="N",
                            help=f"{label}上限，默认 {default}")
    parser.add_argument("--arc07", action="store_true", help="仅 Arc07 初始视角、均衡、RT 和 T2 开启")
    parser.add_argument("--flight-run", type=Path, metavar="DIR",
                        help="配合 --arc07 核对单趟普通包启动凭据，输入仅限 DIR/data/cadence.csv")
    try:
        args = parser.parse_args(argv)
        if not 0 <= args.top <= 1000:
            raise InputIssue("--top 应在 0 到 1000 之间。")
        if args.out is not None:
            if not args.out.strip():
                raise InputIssue("--out 不能为空。")
            check_output(Path(args.out))
        report = analyze(args.files, args.arc07, Limits(args.max_files, args.max_mib, args.max_rows),
                         flight_run=args.flight_run)
        if args.out:
            export(report, Path(args.out), args.top)
        if args.json:
            write_json(report, sys.stdout)
        else:
            print(text_report(report, args.top))
        if report["audit"]["rings"]["omitted_top_slots"]:
            rings = report["audit"]["rings"]
            names = "、".join(name for name in ("rate-v2","flight-v2") if rings.get(name.replace("-","_")+"_files"))
            print(f"自动选取 {names}，旧环请另行指定顶层 frames-v2-*.csv。", file=sys.stderr)
        if report["status"] == "partial":
            print("部分记录不完整，已隔离缺口。详见 audit。", file=sys.stderr)
        return 1 if report["status"] == "insufficient" else 0
    except InputIssue as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
