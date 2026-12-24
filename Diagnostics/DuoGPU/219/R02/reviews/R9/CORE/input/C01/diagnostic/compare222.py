"""Duo219 R9 · C01 · 222 诊断包的离线判定。入口和原有参数与 R4、R5 相同，判据更严。

R9：退出码函数本身不产生 0。即使没有任何 VERIFIED 行、或全部是独立来源、或日志是空清单，最好也是 3。
只有 --self-test 自己通过时进程以 0 退出，那是工具自检，不是任何一批日志的结论，合成时要排除。

R8：不再有返回 0 的路径。冻结格式里的“一致”都来自同一生产者（同一次启动或另一次启动），只能否证，
最高是 3。每个 VERIFIED 行末尾带 src=（self_log、same_launch、other_launch、artifact、independent）。
两侧都查 unavailable；有 BLAS 而没有回读证据时固定封顶，不从“没有声明”推断“已回读”。

R7：退出码把“证据阶段”和“整体验收”分开。0 只表示整体验收通过；3 表示日志能判的都一致，
但有封顶项（图片未给、逐行证据、独立期望、应用自报不可得），不是验收；2 表示证据阶段本身就不完整；1 是 FAIL。
删、移、重做、重建没有稳定面 ID，与换材质一样封顶。应用自报的 unavailable 与期望面数不算独立证据。
新增可选参数 --open N（与 --expect222 --platform 合用，取唯一档位）、--expect-independent FILE（主线程的独立推导）。

R6：完整 PASS 必须核到两侧六张图的文件；只有日志时最高是 INCOMPLETE，另打印 log_only 结论。
换材质没有逐行证据，结论最高是 INCOMPLETE。--chain 可加 --images-root DIR（DIR/<模式>/DYN-0N.png）。

默认按完整口径判：必查项缺任何一个，结论就是 INCOMPLETE，不会是 PASS。

    python3 -I -B compare222.py <base.log> <run.log> [--like <other.log>]
                                [--base-images DIR] [--run-images DIR] [--tsv PATH]
                                [--blas-faces N,N,..] [--expect222 expect222.json [--platform mobile|desktop]]
    python3 -I -B compare222.py --chain <base> <remove> <move> <rebuild> <paint> <undo> <redo> <reject> [--blas-faces ..]
    python3 -I -B compare222.py --self-test <samples 目录>

输入是控制台日志原文，只取前缀为 "PUB219 " 的行，其他输出一律忽略。
除非给了 --tsv，否则不写任何文件（--self-test 会在临时目录里写占位图片，结束即删）。

每一项判定只有三种结果：
  VERIFIED    经验证一致：两边都有真实观测值，且符合该模式的判据
  UNOBSERVED  未观测：缺行、缺键、状态为 unknown、没给图片目录。不算通过
  FAIL        有观测值且不符合判据
另有 INFO（原样列出，不参与结论）和 DATA（原始明细）。
结论：有 FAIL 为 FAIL；没有 FAIL 但有必查项未观测为 INCOMPLETE；否则 PASS。
退出码：PASS 0，FAIL 1，INCOMPLETE 且证据阶段也不完整 2，INCOMPLETE 但证据阶段一致（log_only=PASS）3。

判定只用 content 行（上传前真实内容的摘要）和 shot 行（每张图那一帧的真实值）。
claimed 行（自报号）只在明细里列出，不进入任何判定。
"""
import json
import pathlib
import sys
import zlib

PREFIX = "PUB219 "
M64 = (1 << 64) - 1
CHANNELS = ("main", "mirror", "shadow", "blas", "material")
GEOMETRY = ("main", "mirror", "shadow", "blas")
EDITS = ("base", "remove", "move", "rebuild", "paint", "undo", "redo", "reject")
VIEWS = ("old_front", "old_back", "move_front", "move_back", "rebuild_front", "rebuild_back")
STATES = ("shadow/district", "shadow/district_drawn", "shadow/rt", "mirror/planar", "rt",
          "light/sun", "light/beacons", "light/cars")
# 各模式下楼应当出现的区域：C05 的 near / far，R3 旧日志里叫 new。
DESTINATION = {"move": ("near", "new"), "redo": ("near", "new"), "rebuild": ("far", "new")}


# JC-R5-03：冷建对比能判的和不能判的，分开列。
SCOPE = (
    "SCOPE 可判 两次冷启动之间：上传前内容的面数与摘要、区域盒内外、表面表与 BLAS 输入的对应、每图凭据与图片文件",
    "SCOPE 未证 运行中的发布、换代、撤销、回滚与部件混代；GPU 内加速结构的内容；像素、遮挡、倒影与间接光；"
    "八次启动都一样缺或一样错的类、行与页；换材质落在哪些行",
)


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
    """取出一次启动的全部 PUB219 行并核对封口。日志不完整就拒绝。"""
    raw = [l[l.index(PREFIX):].rstrip("\r\n") for l in text.splitlines() if PREFIX in l]
    if not raw:
        raise ValueError(f"{label}: 没有 {PREFIX.strip()} 行")
    try:
        rows = [json.loads(l[len(PREFIX):]) for l in raw]
    except json.JSONDecodeError as e:
        raise ValueError(f"{label}: 有一行不是合法 JSON（{e.msg}）") from None
    if any(not isinstance(r, dict) or "seq" not in r or "kind" not in r or "edit" not in r for r in rows):
        raise ValueError(f"{label}: 有一行缺 seq、kind 或 edit")
    if [r["seq"] for r in rows] != list(range(len(rows))):
        raise ValueError(f"{label}: 行号不连续，日志被截断或混入了另一次启动")
    end = rows[-1]
    if end["kind"] != "end" or end["lines"] != len(rows) - 1 or end["all"] != seal(raw[:-1]):
        raise ValueError(f"{label}: 封口行不符，日志不完整或被改动")
    if len({(r["edit"], r["build"]) for r in rows}) != 1:
        raise ValueError(f"{label}: 混有不同的 edit 或 build")
    published = seal([l for l, r in zip(raw, rows) if r["kind"] == "content"])
    if "pub" in end and end["pub"] != published:
        raise ValueError(f"{label}: 内容封口与 content 行不符")
    return rows


def streams(rows):
    out, seen = {}, {}
    for r in rows:
        if r["kind"] == "content":
            key = (r["ch"], r["name"], r["what"])
            seen[key] = seen.get(key, 0) + 1
            out[key + (seen[key],)] = r
    return out


def same(x, y):
    return {k: v for k, v in x.items() if k not in ("seq", "edit")} == \
           {k: v for k, v in y.items() if k not in ("seq", "edit")}


# 封顶项：冻结包或只凭日志给不出的证据。缺它们时结论是 INCOMPLETE，但不影响证据阶段结论 log_only。
CAPS = ("file/", "paint/rows", "surfaces/rows", "independent/", "unavailable/", "readback/", "source/")


def source(item):
    """一条 VERIFIED 的期望值从哪里来（JC-R7-02）。只有 independent 才可能支持验收。"""
    if item.startswith("independent/"):
        return "independent"
    if item.startswith("expect"):
        return "same_launch"          # 应用自己的修订函数，与输出同一次启动
    if item.startswith("file/"):
        return "artifact"             # 磁盘上的图片文件对凭据里的 CRC
    if item.startswith(("shot/", "pub/", "crc/", "stream/", "material/lockstep")):
        return "self_log"             # 一份日志内部自洽
    return "other_launch"             # 与 base 或 --like 那次启动相比
EXIT = {"PASS": 0, "FAIL": 1, "INCOMPLETE": 2}


def exit_code(verdict, log_only):
    """1 冲突，2 证据阶段不完整，3 证据阶段一致。本格式下没有 0：PASS 也只报 3（C06-R8-04）。"""
    if verdict == "FAIL" or log_only == "FAIL":
        return 1
    if verdict == "PASS" or log_only == "PASS":
        return 3
    return 2


class Report:
    def __init__(self):
        self.rows, self.data = [], []

    def add(self, status, item, text, required=False):
        self.rows.append((status, item, text, required))

    def raw(self, *cells):
        self.data.append(tuple(str(c) for c in cells))

    def verdict(self):
        if any(r[0] == "FAIL" for r in self.rows):
            return "FAIL"
        if any(r[0] == "UNOBSERVED" and r[3] for r in self.rows):
            return "INCOMPLETE"
        return "PASS"

    def log_only(self):
        """证据阶段结论：不计图片与封顶项（CAPS）。只说明日志能判的部分，不是整体验收。"""
        if any(r[0] == "FAIL" for r in self.rows):
            return "FAIL"
        if any(r[0] == "UNOBSERVED" and r[3] and not r[1].startswith(CAPS) for r in self.rows):
            return "INCOMPLETE"
        return "PASS"

    def has(self, status, needle):
        return any(r[0] == status and needle in f"{r[1]} {r[2]}" for r in self.rows)


def compare(base, run, like=None, base_images=None, run_images=None, blas_faces=None, independent=None):
    """base、run、like 是 load() 的返回值。blas_faces 是 BLAS 输入里目标楼允许的面数集合
    （各档位各一个值，取自 C05 R4proof 的 expect222.json）；不给时 BLAS 的期望记为未观测。"""
    rep = Report()
    edit = run[0]["edit"]
    regions = base[0].get("regions", [])
    names = [g["name"] for g in regions]
    rep.add("INFO", "mode", f"edit={edit} build={run[0]['build']}")
    for g in regions:
        rep.add("INFO", "region", f"{g['name']} lo={g['lo']} hi={g['hi']}")
    if base[0]["edit"] != "base":
        rep.add("FAIL", "mode", f"第一份日志的 edit 是 {base[0]['edit']}，不是 base")
    if edit not in EDITS or edit == "base":
        rep.add("FAIL", "mode", f"第二份日志的 edit 是 {edit}")
    if base[0]["build"] != run[0]["build"]:
        rep.add("FAIL", "mode", f"build 不同：{base[0]['build']} 与 {run[0]['build']}")
    if regions != run[0].get("regions"):
        rep.add("FAIL", "region", "两次启动的区域定义不同，面数不可比")
    if not names or names[0] != "old":
        rep.add("FAIL", "region", "第一个区域必须是 old")
    target = next((n for n in DESTINATION.get(edit, ()) if n in names), None)
    if edit in DESTINATION and target is None:
        rep.add("FAIL", "region", f"{edit} 需要目的地区域 {DESTINATION[edit][0]}，日志里没有")
    identical = edit in ("undo", "reject")
    geometric = edit in ("remove", "move", "redo", "rebuild")

    # ---- 内容通道 ----------------------------------------------------------
    b, r = streams(base), streams(run)
    if not r:
        rep.add("FAIL", "content", "run 没有任何 content 行：只有自报号不构成发布证据")

    def rollup(table):
        """几何通道按通道归并：面数与多重集摘要的和，与分页无关。"""
        out = {}
        for key, row in table.items():
            if key[2] != "triangles":
                continue
            for region, d in list(row["regions"].items()) + [("*", row["all"])]:
                n, m = out.get((key[0], region), (0, 0))
                out[(key[0], region)] = (n + d["n"], (m + int(d["m"], 16)) & M64)
        return out

    def rows(table, ch, pick):
        """若干张表归并后的（行数, 多重集摘要, 张数）。"""
        n = m = count = 0
        for key, row in table.items():
            if key[0] == ch and key[2] == "table" and pick(key[1]):
                n, m, count = n + row["all"]["n"], (m + int(row["all"]["m"], 16)) & M64, count + 1
        return n, m, count

    rb, rr = rollup(b), rollup(r)
    # 每条几何流自身要配平：faces、all.n、各区域（含 rest）之和三者一致，多重集摘要之和也一致。
    for label, table in (("base", b), ("run", r)):
        for key, row in table.items():
            if key[2] != "triangles":
                continue
            parts = row.get("regions")
            if not isinstance(parts, dict) or set(parts) != set(names) | {"rest"}:
                rep.add("FAIL", f"stream/{key[0]}", f"{label} 的 {key[1]} 区域不齐或多出：{sorted(parts or {})}")
                continue
            n = sum(d["n"] for d in parts.values())
            m = sum(int(d["m"], 16) for d in parts.values()) & M64
            if not (row.get("faces") == row["all"]["n"] == n and m == int(row["all"]["m"], 16)):
                rep.add("FAIL", f"stream/{key[0]}",
                        f"{label} 的 {key[1]} 不配平：faces {row.get('faces')}，all {row['all']['n']}，各区域之和 {n}"
                        + ("" if m == int(row["all"]["m"], 16) else "，多重集摘要之和也不等"))
    for (ch, region) in sorted(set(rb) | set(rr)):
        x, y = rb.get((ch, region), (0, 0)), rr.get((ch, region), (0, 0))
        rep.raw("rollup", ch, region, x[0], f"{x[1]:016x}", y[0], f"{y[1]:016x}")
    delta = {k: rr.get(k, (0, 0))[0] - rb.get(k, (0, 0))[0] for k in set(rb) | set(rr)}
    changed = {}
    for key in sorted(set(b) | set(r)):
        ch, name = key[0], f"{key[1]}#{key[3]}"
        x, y = b.get(key), r.get(key)
        for label, row in (("base", x), ("run", y)):
            if row is None:
                continue
            for region, d in row.get("regions", {"all": row["all"]}).items():
                rep.raw("content", ch, name, key[2], label, region, d["n"], d["h"], d["m"])
            for c, d in row.get("classes", {}).items():
                rep.raw("class", ch, name, key[2], label, c, d["n"], d["h"], d["m"])
        for label, row in (("base", x), ("run", y)):
            if row is not None and row.get("bad_index"):
                rep.add("FAIL", f"channel/{ch}", f"{label} 的 {name} 有越界索引（{row.get('bad_index')}）")
        if x is None or y is None or not same(x, y):
            changed.setdefault(ch, []).append(name)
            if identical:
                rep.add("FAIL", f"channel/{ch}", f"{name} 与 base 不同，{edit} 之后必须逐位相同")
            elif x is None or y is None:
                rep.add("INFO", f"channel/{ch}", f"内容流 {name} 只在一份日志里（页数变化），已并入通道归并")

    # 每个区域单独比：目的地以外的盒子连同区域外，面数和多重集摘要都必须不变。
    for ch in GEOMETRY:
        if (ch, "*") not in rb or (ch, "*") not in rr:
            continue
        fixed = ["rest"] + [n for n in names if edit == "paint" or n not in ("old", target)]
        for region in (fixed if not identical else []):
            if rb.get((ch, region), (0, 0)) != rr.get((ch, region), (0, 0)):
                where = "区域外" if region == "rest" else f"区域 {region}"
                rep.add("FAIL", f"channel/{ch}",
                        f"归并后{where}的面变了（{delta.get((ch, region), 0):+d} 面或内容不同），影响超出登记范围")
        if edit == "paint" and rb[(ch, "*")] != rr[(ch, "*")]:
            rep.add("FAIL", f"channel/{ch}", "归并后的位置摘要变了，换材质不应移动任何面")

    for ch in GEOMETRY:
        item = f"channel/{ch}"
        pages = tuple(sum(k[0] == ch and k[2] == "triangles" for k in t) for t in (b, r))
        if not all(pages):
            missing = " 和 ".join(l for l, n in zip(("base", "run"), pages) if not n)
            rep.add("UNOBSERVED", item, f"{missing} 没有这条通道的三角形内容", True)
            continue
        if rep.has("FAIL", item):
            continue
        moved = {reg: delta.get((ch, reg), 0) for reg in names}
        lost = -moved.get("old", 0)
        if identical:
            rep.add("VERIFIED", item, f"{pages[1]} 条内容流与 base 逐位相同", True)
        elif edit == "paint":
            rep.add("VERIFIED", item, f"{pages[1]} 条内容流，各区域位置与面数不变", True)
        elif lost <= 0:
            rep.add("FAIL", item, f"旧址没有减少（{-lost:+d} 面），这条通道没有跟着更新")
        elif edit == "remove":
            rep.add("VERIFIED", item, f"旧址 {-lost:+d} 面，其余区域内容不变", True)
        elif moved.get(target, 0) != lost:
            rep.add("FAIL", item, f"旧址 {-lost:+d} 面，{target} {moved.get(target, 0):+d} 面，两者应相等")
        else:
            rep.add("VERIFIED", item, f"旧址 {-lost:+d} 面，{target} {lost:+d} 面，其余区域内容不变", True)

    # ---- 材质通道：顶点颜色表、命中表面表、反射分块，各判各的 ------------------
    page_paint = lambda name: name.endswith("/paint") and name != "city/paint"
    surface = lambda name: name.startswith("surfaces/")
    # 表面表与光追输入一行对一面。脱节就是命中材质错位。
    for label, table in (("base", b), ("run", r)):
        for key, row in table.items():
            if key[0] == "blas" and key[2] == "triangles" and key[1].startswith("class/"):
                twin = table.get(("material", "surfaces/" + key[1][6:], "table", key[3]))
                if twin is None:
                    rep.add("UNOBSERVED", "material/lockstep", f"{label} 有 {key[1]} 没有对应的表面表", True)
                elif twin["all"]["n"] != row["all"]["n"]:
                    rep.add("FAIL", "material/lockstep",
                            f"{label} {key[1]} 有 {row['all']['n']} 面，表面表 {twin['all']['n']} 行：命中材质会错位")
        for key in table:
            if key[0] == "material" and key[2] == "table" and surface(key[1]) \
                    and ("blas", "class/" + key[1][9:], "triangles", key[3]) not in table:
                rep.add("FAIL", "material/lockstep", f"{label} 有 {key[1]} 没有对应的 BLAS 类：表面表与光追输入对不上")
    klass = lambda t: {k[1] for k in t if k[0] == "blas" and k[2] == "triangles" and k[1].startswith("class/")}
    if klass(b) != klass(r):
        gone = sorted(klass(b) ^ klass(r))
        rep.add("FAIL" if (identical or edit == "paint") else "INFO", "channel/blas",
                f"BLAS 类只在一份日志里：{' '.join(gone)}")
    has_blas = all(any(k[0] == "blas" and k[2] == "triangles" for k in t) for t in (b, r))
    if has_blas and not rep.has("FAIL", "material/lockstep") and not rep.has("UNOBSERVED", "material/lockstep"):
        rep.add("VERIFIED", "material/lockstep", "两份日志里每个 BLAS 类的面数都等于其表面表行数", True)
    pb, pr = rows(b, "material", page_paint), rows(r, "material", page_paint)
    sb_, sr_ = rows(b, "material", surface), rows(r, "material", surface)
    rep.raw("tables", "paint", *pb, *pr)
    rep.raw("tables", "surfaces", *sb_, *sr_)
    if not pb[2] or not pr[2]:
        rep.add("UNOBSERVED", "channel/material", "缺逐页的顶点颜色表 district/*/paint", True)
    elif identical:
        ok = not changed.get("material")
        rep.add("VERIFIED" if ok else "FAIL", "channel/material",
                "全部材质表与 base 逐位相同" if ok else "材质表与 base 不同", ok)
    elif edit in ("move", "redo", "rebuild"):
        # 平移或异地重建不增删颜色行：跨页归并后的行集合必须守恒。
        ok = pb[:2] == pr[:2]
        rep.add("VERIFIED" if ok else "FAIL", "channel/material",
                f"顶点颜色行归并后{'守恒' if ok else '不守恒'}：base {pb[0]} 行 run {pr[0]} 行", ok)
    elif edit == "remove":
        ok = pr[0] < pb[0]
        rep.add("VERIFIED" if ok else "FAIL", "channel/material",
                f"顶点颜色行 {pb[0]} → {pr[0]}" + ("" if ok else "：删楼后应减少"), ok)
    else:  # paint
        ok = pb[0] == pr[0] and pb[1] != pr[1]
        rep.add("VERIFIED" if ok else "FAIL", "channel/material",
                f"顶点颜色行数 {pb[0]} → {pr[0]}，内容{'已变' if pb[1] != pr[1] else '未变'}", ok)
    if geometric and has_blas:
        want = sum(v for (ch, reg), v in delta.items() if ch == "blas" and reg == "*")
        # 删楼：行数随面数减少。异地重建：行集合守恒，但楼排到了流尾，至少一张表的顺序会变。
        # 原位平移：行集合和顺序都可以不变。
        reordered = any(k[0] == "material" and surface(k[1]) and (k not in b or not same(b[k], r[k])) for k in r)
        ok = (sr_[0] - sb_[0] == want
              and (edit != "remove" or sr_[0] < sb_[0])
              and (edit != "rebuild" or reordered)
              and (edit == "remove" or sb_[:2] == sr_[:2]))
        rep.add("VERIFIED" if ok else "FAIL", "material/surfaces",
                f"表面表行数变化 {sr_[0] - sb_[0]:+d}，BLAS 面数变化 {want:+d}"
                + ("" if ok else "：表面表没有按这种改动该有的方式跟着光追输入更新"), ok)
        if edit != "remove":
            # 按类分别守恒：两类之间互换一行，合并后的多重集不变，分开看就变了。
            def per(t):
                out = {}                       # 同一类分了几页就先归并
                for k, row in t.items():
                    if k[0] == "material" and k[2] == "table" and surface(k[1]):
                        n, m = out.get(k[1], (0, 0))
                        out[k[1]] = (n + row["all"]["n"], (m + int(row["all"]["m"], 16)) & M64)
                return out
            moved_rows = sorted(k for k in set(per(b)) | set(per(r)) if per(b).get(k) != per(r).get(k))
            rep.add("FAIL" if moved_rows else "VERIFIED", "material/surfaces/class",
                    (f"按类看表面行不守恒：{' '.join(moved_rows)}（行在类之间串了）" if moved_rows
                     else "每一类表面表的行数与多重集摘要各自守恒"), not moved_rows)
    if geometric:
        rep.add("UNOBSERVED", "surfaces/rows",
                "没有稳定面 ID，也没有独立的逐类预期：同类内部行错配、盒内换入等量的别的面、"
                "每次启动都漏同一类，这三种情况日志判不出来。几何改动的结论到此为止", True)
    if geometric:
        key = ("mirror", "shell_grid", "table", 1)
        if key not in b or key not in r:
            rep.add("UNOBSERVED", "mirror/shell_grid", "缺反射分块表 shell_grid", True)
        elif same(b[key], r[key]):
            rep.add("FAIL", "mirror/shell_grid", "反射分块表与 base 相同：楼变了，倒影代理没有跟着变")
        else:
            rep.add("VERIFIED", "mirror/shell_grid", "反射分块表相对 base 已变化", True)

    if edit == "paint":
        key = ("mirror", "shell_grid", "table", 1)
        if key not in b or key not in r:
            rep.add("UNOBSERVED", "mirror/shell_grid", "缺反射分块表 shell_grid", True)
        elif not same(b[key], r[key]):
            rep.add("FAIL", "mirror/shell_grid", "换材质后反射分块表变了：按 C05 R4proof 壳的换色预期是 0，位置也不该动")
        else:
            rep.add("VERIFIED", "mirror/shell_grid", "反射分块表与 base 相同（壳保留旧色，见 H6）", True)
        rep.add("UNOBSERVED", "paint/rows",
                "采集模块只给整张表的摘要，没有逐行或色键证据：不能指认变的是目标楼的行，"
                "也不能判 city/paint 与未命中行该不该变。换材质的结论到此为止", True)
    # 换材质：旧址那栋楼所在的每一页、每一个 BLAS 类，对应的表都必须变。
    # 别的页变了不算数：那可能只是共享材质的其他楼，或者换色做到一半被拒。
    if edit == "paint":
        hits = {"vertex": [], "surfaces": []}
        for key, row in b.items():
            if key[2] == "triangles" and row["regions"].get("old", {}).get("n", 0) > 0:
                if key[0] == "main" and key[1] != "city":
                    hits["vertex"].append(("material", key[1] + "/paint", "table", key[3]))
                if key[0] == "blas" and key[1].startswith("class/"):
                    hits["surfaces"].append(("material", "surfaces/" + key[1][6:], "table", key[3]))
        for kind, label in (("vertex", "顶点颜色表（主画面与镜像）"), ("surfaces", "命中表面表（光追）")):
            item = f"paint/{kind}"
            if not hits[kind]:
                rep.add("UNOBSERVED", item, f"base 里找不到旧址楼所在的{'页' if kind == 'vertex' else ' BLAS 类'}，无法指认哪张表必须变", True)
                continue
            stale = [k[1] for k in hits[kind] if k in b and k in r and same(b[k], r[k])]
            lost = [k[1] for k in hits[kind] if k not in b or k not in r]
            if lost:
                rep.add("UNOBSERVED", item, f"缺{label} {' '.join(lost)}", True)
            elif stale:
                rep.add("FAIL", item, f"{label} {' '.join(stale)} 与 base 相同：旧址楼所在的这部分没有换色")
            else:
                rep.add("VERIFIED", item, f"{label} {' '.join(k[1] for k in hits[kind])} 已变化", True)

    # ---- 期望面数 ----------------------------------------------------------
    # 主画面、镜像、光栅投影者是全部细节档，必须与期望相等。BLAS 只含保留的档位，
    # 目标楼在其中的面数只能是 blas_faces 里的某一个值；不给这张表就不下结论。
    expects = [x for x in run if x["kind"] == "expect"]
    if geometric and not any(e["ch"] == "main" and e["region"] == "old" for e in expects):
        rep.add("UNOBSERVED", "expect", "日志里没有修订函数给出的期望面数", True)
    if geometric:
        have = [(e["ch"], e["region"]) for e in expects]
        need = [(ch, reg) for ch in ("main", "mirror", "shadow") + (("blas",) if has_blas else ())
                for reg in ["old"] + ([target] if target else [])]
        for pair in sorted(set(have)):
            if have.count(pair) > 1:
                rep.add("FAIL", f"expect/{pair[0]}/{pair[1]}", "同一通道同一区域有不止一条期望")
        absent = [f"{c}/{g}" for c, g in need if (c, g) not in have]
        if absent:
            rep.add("UNOBSERVED", "expect", f"期望面数不齐，缺 {' '.join(absent)}", True)
    for e in expects:
        got, want = delta.get((e["ch"], e["region"]), 0), e["delta_faces"]
        item = f"expect/{e['ch']}/{e['region']}"
        if e["ch"] != "blas" or want == 0:
            status = "VERIFIED" if got == want else "FAIL"
            rep.add(status, item, f"期望 {want:+d} 面，独立数得 {got:+d} 面", status == "VERIFIED")
        elif not has_blas:
            rep.add("UNOBSERVED", item, "没有 BLAS 内容（光追关闭）", True)
        elif not blas_faces:
            rep.add("UNOBSERVED", item,
                    f"全档期望 {want:+d} 面，数得 {got:+d} 面。保留档位下应有的面数没有给（--blas-faces），不下结论", True)
        elif len(blas_faces) != 1:
            rep.add("UNOBSERVED", item,
                    f"数得 {got:+d} 面。给了 {len(blas_faces)} 个档位面数 {sorted(blas_faces)}，档位没有唯一确定"
                    "（用 --expect222 加 --platform 与 --open，或只给一个 --blas-faces），不下结论", True)
        elif (got > 0) == (want > 0) and abs(got) in blas_faces:
            rep.add("VERIFIED", item, f"数得 {got:+d} 面，等于指定档位的面数 {sorted(blas_faces)[0]}", True)
        else:
            rep.add("FAIL", item, f"数得 {got:+d} 面，不在允许的档位面数 {sorted(blas_faces)} 里")

    # 日志里的期望是应用自己的修订函数算的，与输出同源。独立期望由主线程离线推导后给进来。
    if geometric:
        mine = (independent or {}).get(edit)
        need = [f"{ch}/{reg}" for ch in ("main", "mirror", "shadow") + (("blas",) if has_blas else ())
                for reg in ["old"] + ([target] if target else [])]
        if not isinstance(mine, dict):
            rep.add("UNOBSERVED", "independent/expect",
                    "没有给独立推导的期望面数（--expect-independent）。日志里的期望与输出同源，只能查出两者不一致，不能当签章", True)
        else:
            for key in need:
                ch, reg = key.split("/")
                if type(mine.get(key)) is not int:
                    rep.add("UNOBSERVED", f"independent/{key}", "独立期望里没有这一项", True)
                elif mine[key] != delta.get((ch, reg), 0):
                    rep.add("FAIL", f"independent/{key}", f"独立期望 {mine[key]:+d} 面，数得 {delta.get((ch, reg), 0):+d} 面")
                else:
                    rep.add("VERIFIED", f"independent/{key}", f"独立期望 {mine[key]:+d} 面，数得相同", True)

    if edit == "redo" or like is not None:
        if like is None:
            rep.add("UNOBSERVED", "like", "redo 应与 move 逐位相同，没有给 --like move.log", True)
        elif like[0]["build"] != run[0]["build"] or like[0].get("regions") != run[0].get("regions"):
            rep.add("FAIL", "like", "--like 那份日志的 build 或区域与 run 不同")
        elif like[0]["edit"] == edit or (edit == "redo" and like[0]["edit"] != "move"):
            rep.add("FAIL", "like", f"--like 那份日志的 edit 是 {like[0]['edit']}：redo 只能与 move 比，也不能与自己比")
        else:
            other = streams(like)
            diff = sorted(f"{k[0]}:{k[1]}#{k[3]}" for k in set(other) | set(r)
                          if k not in other or k not in r or not same(other[k], r[k]))
            if diff or not r:
                rep.add("FAIL", "like", f"与 {like[0]['edit']} 那次不同的内容流：{' '.join(diff[:6])}")
            else:
                rep.add("VERIFIED", "like", f"{len(r)} 条内容流与 {like[0]['edit']} 那次逐位相同", True)

    # ---- 每图凭据 ----------------------------------------------------------
    shots = lambda rws: {x["image"]: x for x in rws if x["kind"] == "shot"}
    sb, sr = shots(base), shots(run)
    for label, rws, table in (("base", base, sb), ("run", run, sr)):
        if len([x for x in rws if x["kind"] == "shot"]) != len(table):
            rep.add("FAIL", "shot", f"{label} 里同一个图号有不止一张图")
        for number, x in table.items():
            if not 1 <= number <= len(VIEWS):
                rep.add("INFO", "shot", f"{label} 有约定之外的图号 {number}（{x['view']}）")
    for image, view in enumerate(VIEWS, 1):
        x, y = sb.get(image), sr.get(image)
        for label, row in (("base", x), ("run", y)):
            if row is None:
                continue
            rep.raw("shot", view, label, row["image"], row.get("serial"), row.get("crc32"),
                    row["pose"]["h"], row["pose"]["m"], (row.get("uniforms") or {}).get("h"), row["pub"]["h"])
            for ch, per in (row.get("in_frustum") or {}).items():
                for region, (seen, total) in per.items():
                    rep.raw("in_frustum", view, label, ch, region, seen, total)
            for key, obs in (row.get("obs") or {}).items():
                rep.raw("state", view, label, key, obs["s"], obs.get("n", ""))
        if x is None or y is None:
            missing = " 和 ".join(l for l, v in (("base", x), ("run", y)) if v is None)
            rep.add("UNOBSERVED", f"shot/{view}", f"{missing} 没有这个视角的图", True)
            continue
        if x["view"] != y["view"] or x["view"] not in (view, f"DYN-{image:02d}"):
            rep.add("FAIL", f"shot/{view}", f"图号 {image} 的视角名应为 {view} 或 DYN-{image:02d}：base {x['view']}，run {y['view']}")
        else:
            rep.add("VERIFIED", f"shot/{view}", f"DYN-{image:02d} 两边都有（日志里的名字 {x['view']}）", True)
        if (x["pose"], x.get("pose_floats")) == (y["pose"], y.get("pose_floats")) and x["pose"]["n"]:
            rep.add("VERIFIED", f"pose/{view}", f"逐位相同 {x['pose']['h']}", True)
        else:
            rep.add("FAIL", f"pose/{view}", f"抓图 pose 不一致：{x['pose']['h']} 与 {y['pose']['h']}，两张图不可比")
        for label, row, rws in (("base", x, base), ("run", y, run)):
            final = rws[-1].get("pub")
            if final is None:
                rep.add("UNOBSERVED", f"pub/{view}", f"{label} 的封口行没有内容封口", True)
            elif row["pub"] != final:
                rep.add("FAIL", f"pub/{view}", f"{label} 拍这张图时的内容封口与日志结尾不同，拍图前后发布内容变过")
            elif label == "run":
                rep.add("VERIFIED", f"pub/{view}", f"拍图时的发布内容等于日志记录的内容 {final['h']}", True)
        if x.get("crc32") is None or y.get("crc32") is None:
            rep.add("UNOBSERVED", f"crc/{view}", "凭据里没有 PNG 的 CRC，图与凭据对不上号", True)
        else:
            rep.add("VERIFIED", f"crc/{view}", f"base {x['crc32']} run {y['crc32']}", True)
            for label, row, folder in (("base", x, base_images), ("run", y, run_images)):
                if folder is None:
                    rep.add("UNOBSERVED", f"file/{view}", f"{label} 没有给图片目录，文件未核对", True)
                    continue
                path = pathlib.Path(folder) / f"DYN-{image:02d}.png"
                if not path.is_file():
                    rep.add("FAIL", f"file/{view}", f"{label} 给了图片目录，但没有 {path.name}")
                    continue
                actual = f"{zlib.crc32(path.read_bytes()) & 0xFFFFFFFF:08x}"
                status = "VERIFIED" if actual == row["crc32"] else "FAIL"
                rep.add(status, f"file/{view}", f"{label} {path.name} 实算 {actual}，凭据 {row['crc32']}")
        if x.get("uniforms") and y.get("uniforms"):
            note = "逐位相同" if x["uniforms"] == y["uniforms"] else "不同"
            rep.add("INFO", f"uniforms/{view}", f"{note}：base {x['uniforms']['h']} run {y['uniforms']['h']}")
        for key in STATES:
            ox, oy = (x.get("obs") or {}).get(key), (y.get("obs") or {}).get(key)
            item = f"state/{key}/{view}"
            if ox is None or oy is None or "unknown" in (ox["s"], oy["s"]):
                rep.add("UNOBSERVED", item, f"base {ox and ox['s']} run {oy and oy['s']}", True)
            elif ox["s"] != oy["s"]:
                rep.add("FAIL", item, f"参与状态不同：base {ox['s']} run {oy['s']}，两张图不可比")
            else:
                rep.add("VERIFIED", item, f"{ox['s']}，数量 base {ox.get('n', '-')} run {oy.get('n', '-')}", True)
        for label, row in (("base", x), ("run", y)):
            o = {k: v["s"] for k, v in (row.get("obs") or {}).items()}
            if o.get("light/sun") == "yes" and o.get("shadow/district") == "no" and o.get("shadow/rt") == "no":
                rep.add("FAIL", f"state/shadow/{view}", f"{label} 有太阳直射，但街区深度和光追两条投影路径都没有参与")
        # 每张图的盒内总面数必须等于这次启动自己发布的内容（按通道、按区域），与朝向无关。
        for label, row, roll, table in (("base", x, rb, b), ("run", y, rr, r)):
            frustum = row.get("in_frustum")
            if not frustum:
                continue
            want_ch = ["main", "shadow"] + (["blas"] if any(k[0] == "blas" and k[2] == "triangles" for k in table) else [])
            for ch in want_ch:
                for region in names:
                    cell = (frustum.get(ch) or {}).get(region)
                    if cell is None:
                        rep.add("UNOBSERVED", f"frustum/cells/{view}", f"{label} 缺 {ch}/{region} 的入镜面数", True)
                    elif not (isinstance(cell, list) and len(cell) == 2 and all(type(v) is int for v in cell)
                              and 0 <= cell[0] <= cell[1]):
                        rep.add("FAIL", f"frustum/total/{view}", f"{label} {ch}/{region} 的入镜面数 {cell!r} 不是 0<=seen<=total 的两个整数")
                    elif cell[1] != roll.get((ch, region), (0, 0))[0]:
                        rep.add("FAIL", f"frustum/total/{view}",
                                f"{label} {ch}/{region} 盒内总面数 {cell[1]}，这次启动发布的内容是 {roll.get((ch, region), (0, 0))[0]}")
        # 入镜面数。必查：没有它就不知道这张图有没有对着该拍的地方。
        fx, fy = x.get("in_frustum"), y.get("in_frustum")
        site = "old" if image <= 2 else DESTINATION["move" if image <= 4 else "rebuild"][0]
        site = site if site in names else ("new" if "new" in names else site)
        item = f"frustum/{view}"
        if not fx or not fy or any(site not in (f.get(ch) or {}) for f in (fx, fy) for ch in ("main",)):
            rep.add("UNOBSERVED", item, f"没有 {site} 的入镜面数（缺视锥平面或缺通道）", True)
            continue
        bad = [ch for ch in ("main", "shadow", "blas")
               if site in (fx.get(ch) or {}) and site in (fy.get(ch) or {})
               and fy[ch][site][1] - fx[ch][site][1] != delta.get((ch, site), 0)]
        (sx, tx), (sy, ty) = fx["main"][site], fy["main"][site]
        if bad:
            rep.add("FAIL", item, f"{site} 盒内面数的变化与内容流不符（{' '.join(bad)}）：拍图用的不是日志记录的那份内容")
        elif tx == 0 and ty == 0:
            rep.add("VERIFIED", item, f"{site} 是空址，两边盒内都没有面", True)
        elif (tx and not sx) or (ty and not sy and site != "old") or (ty and not sy and not geometric):
            rep.add("FAIL", item, f"相机没有对着 {site}：入镜 base {sx}/{tx} run {sy}/{ty}")
        elif not geometric or delta.get(("main", site), 0) == 0:
            ok = (sx, tx) == (sy, ty)
            rep.add("VERIFIED" if ok else "FAIL", item, f"{site} 入镜 base {sx}/{tx} run {sy}/{ty}", ok)
        elif site == "old":
            ok = sy < sx
            rep.add("VERIFIED" if ok else "FAIL", item,
                    f"旧址入镜面数 {sx} → {sy}（入镜不等于可见，暴露面以图为准）", ok)
        else:
            ok = sy > sx
            rep.add("VERIFIED" if ok else "FAIL", item, f"{site} 入镜面数 {sx} → {sy}", ok)

    for label, rws in (("base", base), ("run", run)):
        for x in rws:
            if x["kind"] == "unavailable":
                rep.add("UNOBSERVED", f"unavailable/{x['ch']}",
                        f"{label} {x['name']}：{x['why']}（应用自报不可得，这一项没有证据）", True)
    # 正面证据才算数：冻结格式里没有任何一种行能证明加速结构已回读，声明删掉了也一样。
    if any(k[0] == "blas" and k[2] == "triangles" for t in (b, r) for k in t):
        rep.add("UNOBSERVED", "readback/blas", "有 BLAS 输入，但日志格式里没有加速结构的回读证据；只核了输入三角流", True)
    # 不看有没有 VERIFIED：一条都没有时更不能通过。冻结格式下这一项永远在。
    verified = [row for row in rep.rows if row[0] == "VERIFIED"]
    rep.add("UNOBSERVED", "source/independent",
            "没有任何一项被核到" if not verified else
            "以上“一致”的依据都来自同一生产者（本日志、同一次启动或另一次启动），或只是与操作者给的数相符；只能否证，不能签发", True)
    if not verified:
        rep.add("UNOBSERVED", "evidence", "日志里没有可核的内容：空清单不是通过", True)
    for x in run:
        if x["kind"] == "claimed":
            rep.raw("claimed", x["name"], *x["values"])
            rep.add("INFO", "claimed", f"{x['name']} = {x['values']}（自报，只展示）")
    gpu = lambda rws: {(x["ch"], x["name"], x["what"]): (x["bytes"], x["dims"]) for x in rws if x["kind"] == "gpu"}
    gb, gr = gpu(base), gpu(run)
    for key in sorted(set(gb) | set(gr)):
        rep.raw("gpu", *key, gb.get(key), gr.get(key))
        if gb.get(key) != gr.get(key):
            rep.add("FAIL" if identical else "INFO", f"gpu/{key[0]}", f"{key[1]} {key[2]}：{gb.get(key)} → {gr.get(key)}")
    return rep


def render(rep, tsv=None):
    for status, item, text, required in rep.rows:
        print(f"{status} {item} {text}" + (" [必查]" if required and status == "UNOBSERVED" else "")
              + (f" src={source(item)}" if status == "VERIFIED" else ""))
    lines = ["\t".join(("DATA",) + row) for row in rep.data]
    if tsv:
        pathlib.Path(tsv).write_text("\n".join(lines) + "\n", encoding="utf-8")
    else:
        print("\n".join(lines))
    count = lambda s: sum(r[0] == s for r in rep.rows)
    for line in SCOPE:
        print(line)
    code = exit_code(rep.verdict(), rep.log_only())
    caps = sorted({r[1] for r in rep.rows if r[0] == "UNOBSERVED" and r[3] and r[1].startswith(CAPS)})
    print(f"compare222 verdict={rep.verdict()} log_only={rep.log_only()} exit={code} verified={count('VERIFIED')} "
          f"unobserved={count('UNOBSERVED')} fail={count('FAIL')} data_rows={len(rep.data)}"
          + (f" capped_by={','.join(sorted({c.split('/')[0] + ('/rows' if c.endswith('/rows') else '') for c in caps}))}" if caps else ""))
    return code


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return load(f.read(), str(path))


def tier_faces(path, platform=None, open_level=None):
    """从 C05 R4proof 的 expect222.json 取目标楼在 BLAS 输入里可能有的面数：每个档位一个值。
    platform 给 mobile 或 desktop 时只取那一档表；不给就取两张表的并集。
    具体是哪一档由 C05 的 check222.py 判，这里只保证数到的面数是某个合法档位的值。"""
    with open(path, encoding="utf-8") as f:
        tiers = json.load(f)["tiers"]
    picked = {k: v for k, v in tiers.items() if not platform or k.startswith(platform)}
    if not picked:
        raise ValueError(f"expect222.json 里没有 {platform} 档表")
    faces = {int(t["old"]) for table in picked.values() for name, t in table.items()
             if name.startswith("open") and (open_level is None or name == f"open{int(open_level)}")}
    if not faces or min(faces) <= 0:
        raise ValueError("expect222.json 的档位面数为空或非正")
    return faces


def chain(paths, blas_faces=None, images_root=None, independent=None):
    return chain_logs([read(p) for p in paths], blas_faces, images_root, independent)


def region_table(rows):
    """一次启动的归并表：光栅通道按通道，BLAS 按类。值是（面数, 多重集摘要）。"""
    out = {}
    for key, row in streams(rows).items():
        if key[2] != "triangles":
            continue
        group = f"blas {key[1]}" if key[0] == "blas" else key[0]
        for region, d in row["regions"].items():
            n, m = out.get((group, region), (0, 0))
            out[(group, region)] = (n + d["n"], (m + int(d["m"], 16)) & M64)
    return out


def chain_logs(logs, blas_faces=None, images_root=None, independent=None):
    """八模式等价链（JC-R4-03 并行试）：base 之后依次是 remove move rebuild paint undo redo reject。
    逐个与 base 比，再核模式之间的等价与分离。这些是八次冷启动整景重建之间的关系，
    不是同一进程里的撤销、重做或回滚，不能当作在线回滚的证据。"""
    by = {l[0]["edit"]: l for l in logs}
    if [l[0]["edit"] for l in logs] != list(EDITS):
        print(f"FAIL chain 需要按顺序给出八份日志 {' '.join(EDITS)}，实际是 {[l[0]['edit'] for l in logs]}")
        return 1
    worst = log_worst = 0
    for edit in EDITS[1:]:
        folder = (lambda e: str(pathlib.Path(images_root) / e)) if images_root else (lambda e: None)
        rep = compare(by["base"], by[edit], by["move"] if edit == "redo" else None,
                      folder("base"), folder(edit), blas_faces, independent)
        code = {"PASS": 0, "FAIL": 1, "INCOMPLETE": 2}[rep.verdict()]
        worst = 1 if 1 in (worst, code) else max(worst, code)
        quiet = {"PASS": 0, "FAIL": 1, "INCOMPLETE": 2}[rep.log_only()]
        log_worst = 1 if 1 in (log_worst, quiet) else max(log_worst, quiet)
        why = [r for r in rep.rows if r[0] == "FAIL"] or \
              [r for r in rep.rows if r[0] == "UNOBSERVED" and r[3] and not r[1].startswith(CAPS)]
        files = sum(r[0] == "UNOBSERVED" and r[1].startswith("file/") for r in rep.rows)
        print(f"{rep.verdict()} chain/{edit} log_only={rep.log_only()} "
              + "; ".join(f"{r[1]} {r[2]}" for r in why)[:300] + (f" 图片文件未核对 {files} 项" if files else ""))
    sig = {e: tuple(sorted((k, json.dumps({a: v for a, v in row.items() if a not in ('seq', 'edit')}, sort_keys=True))
                           for k, row in streams(l).items())) for e, l in by.items()}
    poses = {e: tuple(x["pose"]["h"] for x in l if x["kind"] == "shot") for e, l in by.items()}
    checks = [("base undo reject 三者内容相同", sig["base"] == sig["undo"] == sig["reject"]),
              ("move 与 redo 内容相同", sig["move"] == sig["redo"]),
              ("base remove move rebuild paint 两两不同", len({sig[e] for e in ("base", "remove", "move", "rebuild", "paint")}) == 5),
              ("八次启动的六个位姿逐位相同", len(set(poses.values())) == 1 and len(poses["base"]) == len(VIEWS))]
    # JC-R6-01：remove 是共同背景。旧址在删、移、重做、重建四次里必须是同一份内容；
    # 没有楼落进去的盒子必须等于 base；区域外八次都相同。只比（面数, 多重集摘要），不比跨页顺序。
    tables = {e: region_table(l) for e, l in by.items()}
    groups = sorted({g for t in tables.values() for g, _ in t})
    regions_ = [g["name"] for g in by["base"][0].get("regions", [])]
    bad = []
    for g in groups:
        cell = lambda e, reg: tables[e].get((g, reg))
        for e in ("move", "redo", "rebuild"):
            if cell(e, "old") != cell("remove", "old"):
                bad.append(f"{g} 旧址在 {e} 与 remove 不同（有残留或被换过）")
        for reg in regions_ + ["rest"]:
            for e in EDITS[1:]:
                lands = (reg == "old" and e in ("remove", "move", "redo", "rebuild")) or \
                        (reg in DESTINATION.get(e, ()))
                if not lands and cell(e, reg) != cell("base", reg):
                    bad.append(f"{g} 的 {reg} 在 {e} 与 base 不同")
    raster = [g for g in groups if not g.startswith("blas ")]
    for g in raster:
        gone = (tables["base"].get((g, "old"), (0, 0))[0] - tables["remove"].get((g, "old"), (0, 0))[0])
        for e, reg in (("move", "near"), ("redo", "near"), ("rebuild", "far")):
            reg = reg if reg in regions_ else "new"
            came = tables[e].get((g, reg), (0, 0))[0] - tables["remove"].get((g, reg), (0, 0))[0]
            if came != gone:
                bad.append(f"{g}：旧址少了 {gone} 面，{e} 在 {reg} 多了 {came} 面")
    checks.append((f"以 remove 为背景，{len(groups)} 组（光栅按通道、BLAS 按类）的旧址、空盒与区域外都对得上"
                   if not bad else "背景对不上：" + "；".join(bad[:6]), not bad))
    for text, ok in checks:
        print(("VERIFIED" if ok else "FAIL") + " chain/lattice " + text)
        worst = 1 if not ok else worst
        log_worst = 1 if not ok else log_worst
    for line in SCOPE:
        print(line)
    print("INFO chain 以上是八次冷启动整景重建之间的等价关系，不是在线撤销、重做或回滚的证据")
    names3 = ("PASS", "FAIL", "INCOMPLETE")
    code = exit_code(names3[worst], names3[log_worst])
    print(f"compare222 chain verdict={names3[worst]} log_only={names3[log_worst]} exit={code}")
    return code


def self_test(folder):
    """用随附样例日志跑正控和负控。manifest.json 写明每份日志应得的结论和应出现的条目。"""
    folder = pathlib.Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    base = read(folder / "base.log")
    for name, case in manifest["cases"].items():
        like = read(folder / case["like"]) if case.get("like") else None
        faces = set(case["blas_faces"]) if case.get("blas_faces") else None
        images = folder if case.get("images") else None
        rep = compare(base, read(folder / case.get("log", name)), like, None, images, faces)
        assert exit_code(rep.verdict(), rep.log_only()) != 0, (name, "退出码 0")
        got = rep.log_only() if images is None else rep.verdict()
        assert images is not None or rep.verdict() != "PASS", (name, "没有图片也给了完整 PASS")
        assert got == case["verdict"], (name, got, [r for r in rep.rows if r[0] in ("FAIL", "UNOBSERVED") and (r[0] == "FAIL" or r[3])])
        for status, needle in case.get("must", []):
            assert rep.has(status, needle), (name, status, needle, [r for r in rep.rows if r[0] != "INFO"])
        print(f"{name}: {got}" + "".join(f" [{s} {n}]" for s, n in case.get("must", [])))
    text = (folder / "remove.log").read_text(encoding="utf-8")
    broken = {"截断": text[: text.rindex(PREFIX)], "改动": text.replace('"n":2', '"n":3', 1),
              "拼接": text + (folder / "move.log").read_text(encoding="utf-8"), "空文件": "",
              "坏 JSON": text.replace(PREFIX + "{", PREFIX + "{{", 1)}
    for label, bad in broken.items():
        try:
            load(bad, label)
            raise AssertionError(label)
        except ValueError as e:
            print("refused:", e)
    # R6 负控：在样例上改一处再重新封口，日志本身完好，内容有错。
    def forged(name, change):
        rows = [dict(x) for x in read(folder / name)[:-1]]
        rows = change(rows) or rows
        raw = [PREFIX + json.dumps(dict(x, seq=n), ensure_ascii=False) for n, x in enumerate(rows)]
        kinds = [x["kind"] for x in rows]
        end = {"seq": len(raw), "edit": rows[0]["edit"], "build": rows[0]["build"], "kind": "end", "lines": len(raw),
               "all": seal(raw), "pub": seal([l for l, k in zip(raw, kinds) if k == "content"])}
        out = load("\n".join(raw + [PREFIX + json.dumps(end)]), name)
        for x in out:                      # 每图凭据里的内容封口跟着新内容走，只留下要测的那一处错
            if x["kind"] == "shot":
                x["pub"] = end["pub"]
        return out

    def first(rows, test):
        return next(i for i, x in enumerate(rows) if test(x))

    def bad_index(rows):
        rows[first(rows, lambda x: x["kind"] == "content" and x["ch"] == "main" and x["what"] == "triangles")]["bad_index"] = 1

    def shell(rows):
        i = first(rows, lambda x: x["kind"] == "content" and x["name"] == "shell_grid")
        rows[i] = dict(rows[i], all=dict(rows[i]["all"], h="0" * 16))

    def few(rows):
        return [x for x in rows if x["kind"] != "expect" or (x["ch"], x["region"]) == ("main", "old")]

    def twice(rows):
        i = first(rows, lambda x: x["kind"] == "expect")
        rows.insert(i, dict(rows[i]))

    def orphan(rows):
        del rows[first(rows, lambda x: x["kind"] == "content" and x["ch"] == "blas" and x["name"].startswith("class/"))]

    faces = set(manifest.get("blas_faces", []))
    for label, name, change, want, needle in (
            ("run 单侧越界索引", "remove.log", bad_index, "FAIL", "run 的"),
            ("换材质却动了反射分块", "paint.log", shell, "FAIL", "换材质后反射分块表变了"),
            ("期望只剩 main/old", "remove.log", few, "INCOMPLETE", "期望面数不齐"),
            ("同一期望两条", "remove.log", twice, "FAIL", "不止一条期望"),
            ("表面表没有对应的 BLAS 类", "remove.log", orphan, "FAIL", "没有对应的 BLAS 类")):
        rep = compare(base, forged(name, change), blas_faces=faces)
        assert rep.log_only() == want and any(needle in r[2] for r in rep.rows), (label, rep.log_only(),
            [r for r in rep.rows if r[0] == "FAIL" or (r[0] == "UNOBSERVED" and r[3])])
        assert rep.verdict() != "PASS"
        print(f"forged {label}: {rep.log_only()} [{needle}]")
    # 完整 PASS 的唯一途径：两侧都给图片目录，文件的 CRC 与凭据相符。图片内容是占位字节，只测对号。
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        crcs = {}
        for side in ("base", "run"):
            (pathlib.Path(tmp) / side).mkdir()
            for n in range(1, len(VIEWS) + 1):
                data = f"{side} DYN-{n:02d}".encode()
                (pathlib.Path(tmp) / side / f"DYN-{n:02d}.png").write_bytes(data)
                crcs[side, n] = f"{zlib.crc32(data) & 0xFFFFFFFF:08x}"

        def stamp(side):
            def change(rows):
                for x in rows:
                    if x["kind"] == "shot":
                        x["crc32"] = crcs[side, x["image"]]
            return change
        dirs = (str(pathlib.Path(tmp) / "base"), str(pathlib.Path(tmp) / "run"))
        b2, r2 = forged("base.log", stamp("base")), forged("remove.log", stamp("run"))
        full = compare(b2, r2, None, *dirs, faces)
        # R7：图片齐了，几何改动仍然封顶。证据阶段一致，退出码 3，不是 0。
        assert (full.verdict(), full.log_only(), exit_code(full.verdict(), full.log_only())) == ("INCOMPLETE", "PASS", 3)
        assert not full.has("UNOBSERVED", "file/") and full.has("UNOBSERVED", "surfaces/rows") \
            and full.has("UNOBSERVED", "independent/expect") and full.has("UNOBSERVED", "unavailable/")
        swapped = compare(b2, r2, None, dirs[1], dirs[0], faces)
        assert swapped.verdict() == "FAIL" and swapped.has("FAIL", "实算")
        # 退出码 0 只在没有任何封顶项时出现：撤销、图片齐全、日志里没有自报不可得的行。冻结包做不到最后一条。
        def no_unavailable(side):
            def change(rows):
                stamp(side)(rows)
                return [x for x in rows if x["kind"] != "unavailable"]
            return change
        b3, u3 = forged("base.log", no_unavailable("base")), forged("undo.log", no_unavailable("run"))
        u2 = forged("undo.log", stamp("run"))
        # C06-R7-04：声明留在一侧、两侧都删、两侧都留，三种都不得为 0。删掉声明不是补证。
        for label, pair in (("两侧都留", (b2, u2)), ("只留 base 一侧", (b2, u3)), ("只留 run 一侧", (b3, u2)), ("两侧都删", (b3, u3))):
            got = compare(*pair, None, *dirs, faces)
            code = exit_code(got.verdict(), got.log_only())
            assert (got.verdict(), code) == ("INCOMPLETE", 3) and got.has("UNOBSERVED", "readback/blas") \
                and got.has("UNOBSERVED", "source/independent"), (label, got.verdict(), code)
            assert got.has("UNOBSERVED", "unavailable/") == (label != "两侧都删"), label
        print("images: 几何改动图片齐全仍是 INCOMPLETE（退出码 3）；目录对调 FAIL；"
              "撤销图片齐全，不可得声明两侧都留、只留一侧、两侧都删，四种都是退出码 3，没有 0")

    # R7 负控
    def cross_class(rows):
        i = first(rows, lambda x: x["kind"] == "content" and x["name"] == "surfaces/0")
        j = first(rows, lambda x: x["kind"] == "content" and x["name"] == "surfaces/1")
        bump = lambda row, d: dict(row, all=dict(row["all"], m=f"{(int(row['all']['m'], 16) + d) & M64:016x}"))
        rows[i], rows[j] = bump(rows[i], 1), bump(rows[j], -1)

    def unbalanced(rows):
        i = first(rows, lambda x: x["kind"] == "content" and x["ch"] == "main" and x["what"] == "triangles")
        regions = dict(rows[i]["regions"])
        regions["old"] = dict(regions["old"], n=regions["old"]["n"] + 1)
        rows[i] = dict(rows[i], regions=regions)

    def one_more(rows):
        for x in rows:
            if x["kind"] == "shot":
                cell = x["in_frustum"]["main"]["old"]
                x["in_frustum"] = dict(x["in_frustum"], main=dict(x["in_frustum"]["main"], old=[cell[0] + 1, cell[1] + 1]))

    for label, name, change, base_change, want, needle in (
            ("两类表面表之间串了一行", "move.log", cross_class, None, "FAIL", "按类看表面行不守恒"),
            ("几何流自身不配平", "remove.log", unbalanced, None, "FAIL", "不配平"),
            ("两边每张图都多算一面", "remove.log", one_more, one_more, "FAIL", "盒内总面数")):
        rep = compare(forged("base.log", base_change) if base_change else base, forged(name, change), blas_faces=faces)
        assert rep.log_only() == want and any(needle in r[2] for r in rep.rows), (label, rep.log_only(),
            [r for r in rep.rows if r[0] == "FAIL" or (r[0] == "UNOBSERVED" and r[3])])
        print(f"forged {label}: {rep.log_only()} [{needle}]")
    two = compare(base, read(folder / "remove.log"), blas_faces=faces | {max(faces) + 1})
    assert two.log_only() == "INCOMPLETE" and two.has("UNOBSERVED", "档位没有唯一确定")
    removed = read(folder / "remove.log")
    own = {f"{e['ch']}/{e['region']}": (e["delta_faces"] if e["ch"] != "blas" else -min(faces))
           for e in removed if e["kind"] == "expect"}
    agree = compare(base, removed, blas_faces=faces, independent={"remove": own})
    assert agree.has("VERIFIED", "independent/main/old") and not agree.has("UNOBSERVED", "independent/"), \
        [r for r in agree.rows if r[1].startswith("independent")]
    differ = compare(base, removed, blas_faces=faces, independent={"remove": dict(own, **{"main/old": own["main/old"] - 1})})
    assert differ.verdict() == "FAIL" and differ.has("FAIL", "independent/main/old")
    print("档位两个值: INCOMPLETE；独立期望相符 VERIFIED、不符 FAIL")

    # JC-R6-01：move 与 redo 的旧址留了同一处残留，两两比较看不出来，以 remove 为背景能看出来。
    import contextlib
    import io

    def residue(rows):
        i = first(rows, lambda x: x["kind"] == "content" and x["ch"] == "main" and x["what"] == "triangles")
        bump = lambda d: dict(d, m=f"{(int(d['m'], 16) + 1) & M64:016x}")
        rows[i] = dict(rows[i], all=bump(rows[i]["all"]), regions=dict(rows[i]["regions"], old=bump(rows[i]["regions"]["old"])))
    logs = [read(folder / f"{e}.log") for e in EDITS]
    stained = [forged(f"{e}.log", residue) if e in ("move", "redo") else l for e, l in zip(EDITS, logs)]
    assert compare(base, stained[2], blas_faces=faces).log_only() == "PASS"       # 单看 move 与 base：看不出来
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = chain_logs(stained, faces)
    assert code == 1 and "背景对不上" in out.getvalue() and "旧址在 move 与 remove 不同" in out.getvalue(), out.getvalue()[-600:]
    print("forged move 与 redo 旧址同一处残留: 两两比较 PASS，链 FAIL [背景对不上]")
    # C06-R8-04：没有任何路径给 0。退出码函数的全部输入、空报告、只有独立来源的报告、空清单日志。
    for v in ("PASS", "FAIL", "INCOMPLETE"):
        for lo in ("PASS", "FAIL", "INCOMPLETE"):
            assert exit_code(v, lo) in (1, 2, 3), (v, lo)
    hollow = Report()
    assert (hollow.verdict(), exit_code(hollow.verdict(), hollow.log_only())) == ("PASS", 3)
    only_independent = Report()
    only_independent.add("VERIFIED", "independent/main/old", "x", True)
    assert exit_code(only_independent.verdict(), only_independent.log_only()) == 3

    def empty(rows):
        return [x for x in rows if x["kind"] == "start"]
    for label, pair in (("两侧都是空清单", (forged("base.log", empty), forged("undo.log", empty))),
                        ("run 是空清单", (base, forged("undo.log", empty))),
                        ("base 是空清单", (forged("base.log", empty), read(folder / "undo.log")))):
        got = compare(*pair, blas_faces=faces)
        code = exit_code(got.verdict(), got.log_only())
        assert code in (1, 2) and got.verdict() != "PASS", (label, got.verdict(), code)
        print(f"forged {label}: {got.verdict()} 退出码 {code}")
    order = [folder / f"{e}.log" for e in EDITS]
    assert chain(order, set(manifest.get("blas_faces", []))) == 3      # 证据阶段一致，有封顶项：不是验收
    assert chain(order[:1] + order[2:] + order[1:2]) == 1
    print(f"self-test ok: {len(manifest['cases'])} cases")


def main(argv):
    """入口与参数与 R4 相同。新增可选的 --blas-faces 与 --chain。输入有问题时打印原因并以 1 退出，不抛异常。"""
    try:
        if len(argv) == 3 and argv[1] == "--self-test":
            return self_test(argv[2])
        extra = {}
        for flag in ("--blas-faces", "--expect222", "--platform", "--images-root", "--open", "--expect-independent"):
            if flag in argv[1:-1]:
                i = argv.index(flag)
                extra[flag] = argv[i + 1]
                argv = argv[:i] + argv[i + 2:]
        faces = {int(x) for x in extra.get("--blas-faces", "").split(",") if x} or None
        if "--expect222" in extra:
            faces = (faces or set()) | tier_faces(extra["--expect222"], extra.get("--platform"), extra.get("--open"))
        independent = None
        if "--expect-independent" in extra:
            with open(extra["--expect-independent"], encoding="utf-8") as f:
                independent = json.load(f)
            if not isinstance(independent, dict):
                raise ValueError("--expect-independent 应是 {模式: {\"通道/区域\": 面数变化}}")
        if len(argv) > 1 and argv[1] == "--chain":
            sys.exit(chain(argv[2:], faces, extra.get("--images-root"), independent))
        if len(argv) < 3 or len(argv) % 2 == 0:
            raise SystemExit(__doc__)
        options = dict(zip(argv[3::2], argv[4::2]))
        unknown = set(options) - {"--like", "--base-images", "--run-images", "--tsv"}
        if unknown:
            raise ValueError(f"未知参数 {sorted(unknown)}")
        like = read(options["--like"]) if "--like" in options else None
        rep = compare(read(argv[1]), read(argv[2]), like, options.get("--base-images"),
                      options.get("--run-images"), faces, independent)
    except (ValueError, KeyError, TypeError, OSError) as e:
        print(f"compare222 verdict=FAIL refused={type(e).__name__}: {e}")
        sys.exit(1)
    sys.exit(render(rep, options.get("--tsv")))


if __name__ == "__main__":
    main(sys.argv)
