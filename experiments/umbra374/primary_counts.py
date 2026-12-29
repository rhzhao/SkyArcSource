#!/usr/bin/env python3
"""MacUmbra374 v4 计数汇总。只读每帧 96 项整型总数，不读任何画面。

用法: python3 -B primary_counts.py --out NEW.json OFF_DIR ON_DIR
退出码: 0 = 检查全过或仅有警告, 1 = 有错误（数字照出, usable=false）,
        2 = 输入缺失/格式/配对失败（不出比例）, 3 = 输出或用法问题
"""
import argparse, json, re, sys
from pathlib import Path

GROUPS = ("tree", "building", "ground", "ridge", "other")
MAIN = (0, 1, 2, 3)
KS = range(-75, 45)
WINDOW = range(-45, 45)
PIXELS = 1536 * 1081            # review299.rs INPUT, 每像素每列至多记一次
SUN = (-0.4134518, 0.14560694, -0.89880824)
FIXED = {"period": "1", "library": "3", "clear": "true", "city": "true", "stream": "false"}
(RECV, SKIP, FADE, BAD, TOWN, ANY, GROVE, CANOPY, AVENUE, WALK, HIT2) = (0, 1, 2, 5, 6, 7, 8, 9, 10, 11, 12)
WORK = {"town_sun_entry": (TOWN,), "city_native_any": (ANY,), "city_second_native_hit": (HIT2,),
        "grove_entry": (GROVE,), "canopy_compare": (CANOPY,),
        "avenue_entry": (AVENUE,), "avenue_after_early_out": (WALK,)}
UNUSED = (3, 4, 13, 14, 15)
NOTES = [
    "主要分母为 tree+building+ground+ridge。all_groups 另含 other。",
    "building 分母含不参与判定的不透明玻璃，它们只计接收点，不会跳过。",
    "other 中 air/skin/sea/traffic 入口不记接收点(0)，但会记 6..12。other 和 all_groups 的跳过比例只覆盖已登记接收点。",
    "计数是逐像素位标记：同一像素多次调用同一步骤只计一次。城区只使用第 7 列的首次查询。第 12 列二次查询同设置复测也有波动，仅作诊断。",
    "canopy_compare(9) 与 avenue_after_early_out(11) 分开列，不相加。",
    "同组总数相等只说明净数一致，不能证明逐点归类相同。",
    "合计按各段计数直接相加，接收点多的段权重更大。结论限于所列段、k=-45..44、本机位与时段。",
    "跳过比例不是 GPU 耗时或整帧收益，也不说明画质。两者由计时和独立盲评另行给出。",
]


class Bad(Exception):
    pass


class Issues:
    """同类问题合并：出现次数、统计窗内次数、最多 5 个例子。"""
    def __init__(self):
        self.items = {}

    def add(self, level, code, text, where=None, k=None):
        e = self.items.setdefault((level, code), {"level": level, "code": code, "text": text,
                                  "count": 0, "in_window": 0, "examples": []})
        e["count"] += 1
        e["in_window"] += k is not None and k in WINDOW
        if where and len(e["examples"]) < 5:
            e["examples"].append(where)

    def list(self):
        return sorted(self.items.values(), key=lambda e: (e["level"] != "error", e["code"]))

    def errors(self):
        return any(level == "error" for level, _ in self.items)


def read(path):
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise Bad(f"无法读取 {path}: {e}")


def key_of(route, k, where):
    if not re.fullmatch(r"\d+", route) or not re.fullmatch(r"-?\d+", k):
        raise Bad(f"{where}: 段号或 k 无效 {route!r}/{k!r}")
    return int(route), int(k)


def load(folder, arm):
    folder = Path(folder)
    done = read(folder / "complete.txt").strip()
    m = re.fullmatch(r"Arc07 (\w+) (\w+) \[(\d+(?:, \d+)*)\]", done)
    if not m:
        raise Bad(f"{folder}/complete.txt 格式不符: {done!r}")
    if m[1] != "count" or m[2] != arm:
        raise Bad(f"{folder}/complete.txt 应为 'Arc07 count {arm}'，实为 {done!r}")
    order = [int(x) for x in m[3].split(", ")]
    if len(set(order)) != len(order):
        raise Bad(f"{folder}/complete.txt 段号重复: {order}")
    expected = [(r, k) for r in order for k in KS]

    counts = {}
    for n, line in enumerate(read(folder / "count.tsv").splitlines(), 1):
        where = f"{folder}/count.tsv:{n}"
        cells = line.split("\t")
        if len(cells) != 3:
            raise Bad(f"{where}: 应有 3 列，实有 {len(cells)}")
        key = key_of(cells[0], cells[1], where)
        try:
            v = json.loads(cells[2])
        except ValueError as e:
            raise Bad(f"{where}: 总数无法解析: {e}")
        if not isinstance(v, list) or len(v) != 96 or any(type(x) is not int or not 0 <= x < 2**32 for x in v):
            raise Bad(f"{where}: 应为 96 个 u32")
        if key in counts:
            raise Bad(f"{where}: 重复帧 {key}")
        counts[key] = v

    lines = read(folder / "trace.tsv").splitlines()
    head = lines[0].split("\t") if lines else []
    missing = {"route", "k", "sun", *FIXED} - set(head)
    if missing or len(set(head)) != len(head):
        raise Bad(f"{folder}/trace.tsv 表头缺列或重名: {sorted(missing)}")
    trace = {}
    for n, line in enumerate(lines[1:], 2):
        where = f"{folder}/trace.tsv:{n}"
        cells = line.split("\t")
        if len(cells) != len(head):
            raise Bad(f"{where}: 应有 {len(head)} 列，实有 {len(cells)}")
        row = dict(zip(head, cells))
        key = key_of(row["route"], row["k"], where)
        if key in trace:
            raise Bad(f"{where}: 重复帧 {key}")
        trace[key] = row

    for name, data in (("count.tsv", counts), ("trace.tsv", trace)):
        if list(data) != expected:
            lost, extra = sorted(set(expected) - set(data)), sorted(set(data) - set(expected))
            raise Bad(f"{folder}/{name} 与 complete.txt 的段序和 k=-75..44 不符: "
                      f"缺 {len(lost)} {lost[:3]}，多 {len(extra)} {extra[:3]}，其余为顺序不符")
    return {"dir": str(folder.resolve()), "order": order, "head": head, "counts": counts, "trace": trace}


def check_trace(off, on, issues):
    if off["head"] != on["head"]:
        raise Bad("两臂 trace.tsv 表头不同")
    for key, a in off["trace"].items():
        b, where = on["trace"][key], f"{key[0]:02}/{key[1]}"
        for col in off["head"]:
            if a[col] != b[col]:
                issues.add("error", "trace_mismatch_" + col, f"两臂 trace 的 {col} 不同，不是同条件配对", where, key[1])
        for arm, row in (("off", a), ("on", b)):
            for col, want in FIXED.items():
                if row[col] != want:
                    issues.add("error", "condition_" + col, f"{col} 应为 {want}", f"{arm} {where}={row[col]}", key[1])
            try:
                sun = json.loads(row["sun"])
                same = len(sun) == 3 and all(abs(x - y) < 2e-6 for x, y in zip(sun, SUN))
            except (ValueError, TypeError):
                same = False
            if not same:
                issues.add("error", "condition_sun", "太阳方向不是固定黄昏值，判定不适用", f"{arm} {where}", key[1])


def check_frame(arm, key, v, issues):
    k = key[1]
    at = f"{arm} {key[0]:02}/{k}"

    def flag(level, code, text, detail=""):
        issues.add(level, code, text, at + detail, k)

    if v[95]:
        flag("error", "group_out_of_range", "95 号非零：有像素组号越界（含不同组标记相混）", f" n={v[95]}")
    if any(v[80:95]):
        flag("error", "reserved_nonzero", "80..94 应为零")
    for c in range(16):
        n = sum(v[g * 16 + c] for g in range(5)) + v[95]
        if n > PIXELS:
            flag("error", "over_visible_cap",
                 f"单列总数超过可见上限 {PIXELS}，不是每像素一次的 v4 计数（旧 v2 重叠绘制会如此）", f" 列{c}={n}")
    for g, name in enumerate(GROUPS):
        x = v[g * 16:g * 16 + 16]
        tag = f" {name}"
        if any(x[c] for c in UNUSED):
            flag("error", "unused_column_nonzero", "3/4/13/14/15 列应为零，疑似旧版计数格式", tag)
        if x[BAD]:
            flag("error", "proof_check_failed", "反查失败：判定覆盖了原高度不支持的点", f"{tag} n={x[BAD]}")
        if arm == "off" and (x[SKIP] or x[FADE]):
            flag("error", "off_arm_has_skip", "关臂出现跳过或过渡", tag)
        pairs = [(x[SKIP] + x[FADE], x[RECV], "1+2>0"), (x[BAD], x[SKIP] + x[FADE], "5>1+2"),
                 (x[ANY], x[TOWN], "7>6"), (x[HIT2], x[ANY], "12>7"),
                 (x[CANOPY], x[GROVE], "9>8"), (x[WALK], x[AVENUE], "11>10")]
        if g in MAIN:
            pairs += [(x[c], x[RECV], f"{c}>0") for c in (TOWN, GROVE, AVENUE)]
        for a, b, rule in pairs:
            if a > b:
                flag("error", "impossible_order", "子步骤总数大于上级步骤", f"{tag} 列{rule}: {a}>{b}")
        if arm == "on" and g in MAIN:
            for c in (TOWN, GROVE, AVENUE):
                if x[c] > x[RECV] - x[SKIP]:
                    flag("warning", "work_after_skip", "完全跳过的点仍有后续步骤，跳过未完全生效", f"{tag} 列{c}")


def check_pair(key, a, b, issues):
    k, at = key[1], f"{key[0]:02}/{key[1]}"
    d = [b[g * 16] - a[g * 16] for g in range(5)]
    if sum(d[g] for g in MAIN):
        issues.add("error", "receiver_total_mismatch", "两臂主要接收点总数不同，分母不可比",
                   f"{at} on-off={sum(d[g] for g in MAIN):+}", k)
    if any(d):
        issues.add("error", "category_drift", "两臂有类别的接收点总数不同",
                   f"{at} " + " ".join(f"{GROUPS[g]}{d[g]:+}" for g in range(5) if d[g]), k)
    for g, name in enumerate(GROUPS):
        for c in (TOWN, ANY, GROVE, CANOPY, AVENUE, WALK, HIT2):
            cut = a[g * 16 + c] - b[g * 16 + c]
            if cut < 0:
                issues.add("warning", "work_increased", "开臂某步骤总数多于关臂", f"{at} {name} 列{c} {-cut:+}", k)
            elif cut > b[g * 16 + SKIP]:
                issues.add("warning", "unexplained_reduction", "减少量大于完全跳过数，不能全部归因于跳过",
                           f"{at} {name} 列{c} 减{cut}>跳过{b[g * 16 + SKIP]}", k)


def ratio(n, d):
    return n / d if d else None


def block(off, on, keys, groups):
    def vec(data):
        return [sum(data[key][g * 16 + c] for key in keys for g in groups) for c in range(16)]
    a, b = vec(off), vec(on)
    work = {}
    for name, cols in WORK.items():
        x, y = sum(a[c] for c in cols), sum(b[c] for c in cols)
        work[name] = {"off": x, "on": y, "removed": x - y, "removed_ratio": ratio(x - y, x)}
    return {"receivers_off": a[RECV], "receivers_on": b[RECV], "full_skip": b[SKIP],
            "full_skip_ratio": ratio(b[SKIP], b[RECV]), "transition": b[FADE],
            "transition_ratio": ratio(b[FADE], b[RECV]), "proof_failures": b[BAD], "work": work}


def section(off, on, keys):
    out = {"frames": len(keys), "main": block(off, on, keys, MAIN), "all_groups": block(off, on, keys, range(5)),
           "groups": {name: block(off, on, keys, (g,)) for g, name in enumerate(GROUPS)}}
    rates = []
    for key in keys:
        n = sum(on[key][g * 16] for g in MAIN)
        if n:
            rates.append((sum(on[key][g * 16 + SKIP] for g in MAIN) / n, key))
    drift = {name: {"frames": sum(on[q][g * 16] != off[q][g * 16] for q in keys),
                    "net": sum(on[q][g * 16] - off[q][g * 16] for q in keys),
                    "abs_sum": sum(abs(on[q][g * 16] - off[q][g * 16]) for q in keys)}
             for g, name in enumerate(GROUPS)}
    out["receiver_match"] = {
        "main_total_equal": out["main"]["receivers_off"] == out["main"]["receivers_on"],
        "main_mismatched_frames": sum(sum(on[q][g * 16] - off[q][g * 16] for g in MAIN) != 0 for q in keys),
        "any_group_mismatched_frames": sum(any(on[q][g * 16] != off[q][g * 16] for g in range(5)) for q in keys),
        "by_group": drift}
    if rates:
        lo, hi = min(rates), max(rates)
        out["main_full_skip_per_frame"] = {
            "min": lo[0], "min_at": "%02d/%d" % lo[1], "max": hi[0], "max_at": "%02d/%d" % hi[1],
            "frames_with_no_skip": sum(r == 0 for r, _ in rates)}
    else:
        out["main_full_skip_per_frame"] = None
    return out


def analyze(off_dir, on_dir):
    off, on = load(off_dir, "off"), load(on_dir, "on")
    if set(off["order"]) != set(on["order"]):
        raise Bad(f"两臂段号不同: off {off['order']} on {on['order']}")
    if off["dir"] == on["dir"]:
        raise Bad("两臂是同一目录")
    issues = Issues()
    routes = sorted(off["order"])
    if routes != [1, 2, 3, 4, 5, 6]:
        issues.add("warning", "not_six_segments", f"实际段为 {routes}，不是正式的 1..6，合计只代表这些段")
    check_trace(off, on, issues)
    a, b = off["counts"], on["counts"]
    for key in a:
        check_frame("off", key, a[key], issues)
        check_frame("on", key, b[key], issues)
        check_pair(key, a[key], b[key], issues)
    segs = {f"{r:02}": section(a, b, [(r, k) for k in WINDOW]) for r in routes}
    total = section(a, b, [(r, k) for r in routes for k in WINDOW])
    if not total["main"]["receivers_on"]:
        issues.add("error", "no_receivers", "统计窗内没有主要接收点")
    elif not total["main"]["full_skip"]:
        issues.add("warning", "no_skip_seen", "开臂统计窗内没有任何完全跳过")
    bad = issues.errors()
    return {"schema":"MacUmbra374.visible.v4.primary","status": "error" if bad else "warning" if issues.items else "ok", "usable": not bad,
            "issues": issues.list(),
            "inputs": {arm: {"dir": x["dir"], "order": x["order"]} for arm, x in (("off", off), ("on", on))},
            "scope": {"segments": routes, "frames_read": [-75, 44], "frames_counted": [-45, 44],
                      "visible_pixel_cap": PIXELS, "main_groups": [GROUPS[g] for g in MAIN]},
            "segments": segs, "total": total, "notes": NOTES}


def show(r):
    def pct(x):
        return "    --" if x is None else f"{100 * x:5.1f}%"
    print(f"状态 {r['status']}  可用于结论: {'是' if r['usable'] else '否'}")
    for e in r["issues"]:
        print(f"[{'错误' if e['level'] == 'error' else '警告'}] {e['code']} x{e['count']}（窗内 {e['in_window']}）: "
              f"{e['text']}" + (f"  例: {'; '.join(e['examples'][:2])}" if e["examples"] else ""))
    if "total" not in r:
        return
    print("主要四组, k=-45..44。后四列为开臂相对关臂的减少比例")
    print("段     接收点(on)   完全跳过  过渡    城区主查(7)  树影比较9  路树遍历11  分母不符帧")
    for name, s in [*r["segments"].items(), ("合计", r["total"])]:
        m, w = s["main"], s["main"]["work"]
        print(f"{name:<4} {m['receivers_on']:>12}   {pct(m['full_skip_ratio'])}  {pct(m['transition_ratio'])}   "
              f"{pct(w['city_native_any']['removed_ratio'])}        {pct(w['canopy_compare']['removed_ratio'])}     "
              f"{pct(w['avenue_after_early_out']['removed_ratio'])}      {s['receiver_match']['any_group_mismatched_frames']}")
    print("以上是计数，不代表耗时收益或画质。")


def main():
    ap = argparse.ArgumentParser(description="MacUmbra374 v4 关/开计数汇总")
    ap.add_argument("--out", required=True, type=Path, help="新 JSON 文件，已存在则拒绝")
    ap.add_argument("off", type=Path)
    ap.add_argument("on", type=Path)
    try:
        args = ap.parse_args()
    except SystemExit as e:
        return 3 if e.code else 0
    if args.out.exists() or args.out.is_symlink():
        print(f"拒绝覆盖 {args.out}", file=sys.stderr)
        return 3
    try:
        result, code = analyze(args.off, args.on), 0
        code = 0 if result["usable"] else 1
    except Bad as e:
        result, code = {"status": "invalid", "usable": False, "issues": [
            {"level": "error", "code": "invalid_input", "text": str(e), "count": 1, "in_window": 0, "examples": []}]}, 2
    try:
        with args.out.open("x", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
            f.write("\n")
    except OSError as e:
        print(f"无法写入 {args.out}: {e}", file=sys.stderr)
        return 3
    show(result)
    return code


if __name__ == "__main__":
    sys.exit(main())
