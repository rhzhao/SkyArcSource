"""Duo219 R3 · C01 · 离线比对两次 --dynamic219 启动的发布证据。

    python3 -I -B compare219.py <base.log> <run.log>
    python3 -I -B compare219.py --self-test <demo 可执行文件>

输入是控制台日志，只取前缀为 "PUB219 " 的行，其他输出一律忽略。不写任何文件。
判定只用 content 行（上传前真实内容的摘要）。claimed 行（自报号）只展示；
一份日志没有 content 行，直接判不成立。gpu 行只证明对象存在及其大小。
退出码 0 表示没有 FAIL。REVIEW 要人看，不代表通过。
"""
import json
import subprocess
import sys

PREFIX = "PUB219 "
M64 = (1 << 64) - 1
REQUIRED = ("main", "mirror", "shadow", "blas", "material")
EDITS = ("base", "remove", "move", "rebuild", "paint", "undo", "reject")


def fnv(h, data):
    for b in data:
        h = ((h ^ b) * 0x100000001B3) & M64
    return h


def mix(x):
    x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & M64
    x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & M64
    return x ^ (x >> 31)


def seal(lines):
    seed, ordered, total = 0xCBF29CE484222325, 0, 0
    for n, line in enumerate(lines):
        own = fnv(seed, line.encode())
        ordered = fnv(seed if n == 0 else ordered, own.to_bytes(8, "little"))
        total = (total + mix(own ^ 0x9E3779B97F4A7C15)) & M64
    return {"n": len(lines), "h": f"{ordered:016x}", "m": f"{total:016x}"}


def load(text, label):
    raw = [l[l.index(PREFIX):].rstrip("\r\n") for l in text.splitlines() if PREFIX in l]
    if not raw:
        raise ValueError(f"{label}: 没有 {PREFIX.strip()} 行")
    rows = [json.loads(l[len(PREFIX):]) for l in raw]
    if [r["seq"] for r in rows] != list(range(len(rows))):
        raise ValueError(f"{label}: 行号不连续，日志被截断或混入了另一次启动")
    end = rows[-1]
    if end["kind"] != "end" or end["lines"] != len(rows) - 1 or end["all"] != seal(raw[:-1]):
        raise ValueError(f"{label}: 封口行不符，日志不完整或被改动")
    if len({(r["edit"], r["build"]) for r in rows}) != 1:
        raise ValueError(f"{label}: 混有不同的 edit 或 build")
    return rows


def streams(rows):
    out, seen = {}, {}
    for r in rows:
        if r["kind"] == "content":
            key = (r["ch"], r["name"], r["what"])
            seen[key] = seen.get(key, 0) + 1
            out[key + (seen[key],)] = r
    return out


def compare(base, run):
    """返回 (级别, 通道, 说明) 列表。"""
    out = []

    def add(level, ch, text):
        out.append((level, ch, text))

    edit = run[0]["edit"]
    if base[0]["edit"] != "base":
        add("FAIL", "-", f"第一份日志的 edit 是 {base[0]['edit']}，不是 base")
    if edit not in EDITS or edit == "base":
        add("FAIL", "-", f"第二份日志的 edit 是 {edit}")
    if base[0]["build"] != run[0]["build"]:
        add("FAIL", "-", f"build 不同：{base[0]['build']} 与 {run[0]['build']}")
    if base[0].get("regions") != run[0].get("regions"):
        add("FAIL", "-", "两次启动的区域定义不同，面数不可比")
    b, r = streams(base), streams(run)
    for label, table in (("base", b), ("run", r)):
        if not table:
            add("FAIL", "-", f"{label} 没有任何 content 行：只有自报号不构成发布证据")
        for ch in REQUIRED:
            if not any(k[0] == ch for k in table):
                add("FAIL", ch, f"{label} 缺少这条通道的真实内容")
    for key in sorted(set(b) ^ set(r)):
        add("FAIL", key[0], f"内容流 {key[1]}#{key[3]} 只出现在一份日志里")

    delta = {}       # (ch, region) -> 面数变化合计
    changed = {}     # ch -> 有变化的流
    same_edit = edit in ("undo", "reject")
    for key in sorted(set(b) & set(r)):
        ch, name = key[0], f"{key[1]}#{key[3]}"
        x, y = b[key], r[key]
        if x.get("bad_index") or y.get("bad_index"):
            add("FAIL", ch, f"{name} 有越界索引")
        if x == {**y, "seq": x["seq"], "edit": x["edit"]}:
            continue
        changed.setdefault(ch, []).append(name)
        if same_edit:
            add("FAIL", ch, f"{name} 与 base 不同，{edit} 之后必须逐位相同")
            continue
        if key[2] == "table":
            if edit != "paint" and ch != "material":
                add("REVIEW", ch, f"表 {name} 变了：{x['all']['n']} 行 → {y['all']['n']} 行")
            continue
        for region in x["regions"]:
            dn = y["regions"][region]["n"] - x["regions"][region]["n"]
            delta[(ch, region)] = delta.get((ch, region), 0) + dn
            if region == "rest":
                if (dn, x["regions"][region]["m"]) != (0, y["regions"][region]["m"]):
                    add("FAIL", ch, f"{name} 区域外的面变了（{dn:+d} 面），影响超出登记范围")
                elif x["regions"][region]["h"] != y["regions"][region]["h"]:
                    add("REVIEW", ch, f"{name} 区域外的面集合相同但顺序变了")
        if edit == "paint" and x["all"] != y["all"]:
            add("FAIL", ch, f"{name} 的位置摘要变了，换材质不应移动任何面")
        classes = sorted(c for c in set(x.get("classes", {})) | set(y.get("classes", {}))
                         if x.get("classes", {}).get(c) != y.get("classes", {}).get(c))
        if classes:
            add("INFO", ch, f"{name} 变化的材质类：{' '.join(classes)}")

    names = [g["name"] for g in base[0].get("regions", [])]
    old, new = (names + [None, None])[:2]
    if not same_edit:
        for ch in ("main", "mirror", "shadow", "blas"):
            lost, gained = -delta.get((ch, old), 0), delta.get((ch, new), 0)
            if edit == "remove" and not (lost > 0 and gained == 0):
                add("FAIL", ch, f"删除后旧址应减少、新址不变：旧址 {-lost:+d}，新址 {gained:+d}")
            if edit in ("move", "rebuild") and not (lost > 0 and gained == lost):
                add("FAIL", ch, f"旧址减少的面数应等于新址增加的：旧址 {-lost:+d}，新址 {gained:+d}")
            if edit == "paint" and (lost or gained):
                add("FAIL", ch, f"换材质不应改变面数：旧址 {-lost:+d}，新址 {gained:+d}")
            if edit != "paint" and lost > 0:
                add("INFO", ch, f"旧址 {-lost:+d} 面，新址 {gained:+d} 面")
        # 纯平移时表面表可以逐位不变，所以 move 不要求材质通道变化。
        if edit != "move" and "material" not in changed:
            add("FAIL", "material", f"{edit} 之后材质通道没有任何变化")
    for e in (x for x in run if x["kind"] == "expect"):
        got = delta.get((e["ch"], e["region"]), 0)
        level = "PASS" if got == e["delta_faces"] else "FAIL"
        add(level, e["ch"], f"期望 {e['region']} {e['delta_faces']:+d} 面，独立数得 {got:+d} 面")
    if same_edit and not changed and b:
        add("INFO", "-", f"{len(b)} 条内容流与 base 逐位相同")
    for x in run:
        if x["kind"] == "unavailable":
            add("INFO", x["ch"], f"暂不可得 {x['name']}：{x['why']}")
        if x["kind"] == "claimed":
            add("INFO", "-", f"自报 {x['name']} = {x['values']}（只展示，不计入判定）")
    gpu = lambda rows: {(x["ch"], x["name"], x["what"]): (x["bytes"], x["dims"]) for x in rows if x["kind"] == "gpu"}
    for key in sorted(set(gpu(base)) | set(gpu(run))):
        before, after = gpu(base).get(key), gpu(run).get(key)
        if before != after:
            add("FAIL" if same_edit else "INFO", key[0], f"GPU 对象 {key[1]} {key[2]}：{before} → {after}")
    if not any(x[0] == "FAIL" for x in out):
        add("PASS", "-", f"{edit}：主、镜、影、BLAS、材质五条通道的判据全部满足")
    return out


def render(results):
    for level, ch, text in results:
        print(f"{level} {ch} {text}")
    fail = sum(r[0] == "FAIL" for r in results)
    review = sum(r[0] == "REVIEW" for r in results)
    print(f"compare219 verdict={'FAIL' if fail else 'PASS'} fail={fail} review={review}")
    return fail


def self_test(demo):
    """用同目录 demo.rs 编出的程序产生日志，确认每种改动的判定和每种作假都被识别。"""
    def log(*args):
        return subprocess.run([demo, *args], check=True, capture_output=True, text=True).stderr

    base = load(log("base"), "base")
    for edit in ("remove", "move", "rebuild", "paint", "undo", "reject"):
        results = compare(base, load(log(edit), edit))
        assert not [r for r in results if r[0] in ("FAIL", "REVIEW")], (edit, results)
        assert any(r[0] == "PASS" for r in results), (edit, results)
    # 每种作假或漏更新都必须判 FAIL。
    cases = {
        "claimed-only": "content 行",        # 只有七个相同的自报号
        "stale-blas": "blas",                # 主图删了楼，BLAS 还是旧的
        "stale-shadow": "shadow",            # 影子没跟着更新
        "leak": "区域外",                    # 改动波及登记范围之外
        "wrong-count": "期望",               # 面数与修订函数给的期望不符
        "undo-residue": "逐位相同",          # 撤销后有残余
        "no-mirror": "mirror",               # 缺一条通道
        "paint-moved": "位置摘要",           # 换材质却动了几何
    }
    for case, needle in cases.items():
        results = compare(base, load(log(case), case))
        fails = [r for r in results if r[0] == "FAIL"]
        assert any(needle in f"{r[1]} {r[2]}" for r in fails), (case, results)
    text = log("remove")
    for label, broken in (("截断", text[: text.rindex(PREFIX)]), ("改动", text.replace('"n":2', '"n":3', 1))):
        try:
            load(broken, label)
            raise AssertionError(label)
        except ValueError as e:
            print("refused:", e)
    render(compare(base, load(log("rebuild"), "rebuild")))
    print("self-test ok")


def main(argv):
    if len(argv) == 3 and argv[1] == "--self-test":
        return self_test(argv[2])
    if len(argv) != 3:
        raise SystemExit(__doc__)
    logs = []
    for path in argv[1:]:
        with open(path, encoding="utf-8", errors="replace") as f:
            logs.append(load(f.read(), path))
    sys.exit(1 if render(compare(*logs)) else 0)


if __name__ == "__main__":
    main(sys.argv)
