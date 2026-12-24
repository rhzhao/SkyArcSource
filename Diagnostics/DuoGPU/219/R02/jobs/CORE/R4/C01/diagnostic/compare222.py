"""Duo219 R4 · C01 · 222 诊断包的离线判定（取代 R4dyn 的 compare222.py）。

相对 compare222.py：几何通道跨页归并后再判；换材质时顶点颜色表与命中表面表分别必须变化；
投影者与 BLAS 的期望面数按保留档位的范围判。采集模块与日志格式不变。

    python3 -I -B compare222.py <base.log> <run.log> [--like <other.log>]
                                [--base-images DIR] [--run-images DIR] [--tsv PATH]
    python3 -I -B compare222.py --self-test <samples 目录>

输入是控制台日志原文，只取前缀为 "PUB219 " 的行，其他输出一律忽略。
除非给了 --tsv，否则不写任何文件。

每一项判定只有三种结果：
  VERIFIED    经验证一致：两边都有真实观测值，且符合该模式的判据
  UNOBSERVED  未观测：缺行、缺键、状态为 unknown、没给图片目录。不算通过
  FAIL        有观测值且不符合判据
另有 INFO（原样列出，不参与结论）和 DATA（原始明细）。
结论：有 FAIL 为 FAIL；没有 FAIL 但有必查项未观测为 INCOMPLETE；否则 PASS。
退出码：PASS 0，FAIL 1，INCOMPLETE 2。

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
    rows = [json.loads(l[len(PREFIX):]) for l in raw]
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

    def has(self, status, needle):
        return any(r[0] == status and needle in f"{r[1]} {r[2]}" for r in self.rows)


def compare(base, run, like=None, base_images=None, run_images=None):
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

    # ---- 内容通道 ----------------------------------------------------------
    # 几何通道按通道归并后再判：删掉或追加几千个顶点会让 100 万顶点一页的页界滑动，
    # 同一个面换到相邻页是正常的。归并用面数和多重集摘要的和，与分页无关。
    b, r = streams(base), streams(run)
    if not r:
        rep.add("FAIL", "content", "run 没有任何 content 行：只有自报号不构成发布证据")

    def rollup(table):
        out = {}
        for key, row in table.items():
            if key[2] != "triangles":
                continue
            for region, d in list(row["regions"].items()) + [("*", row["all"])]:
                n, m = out.get((key[0], region), (0, 0))
                out[(key[0], region)] = (n + d["n"], (m + int(d["m"], 16)) & M64)
        return out

    rb, rr = rollup(b), rollup(r)
    for (ch, region) in sorted(set(rb) | set(rr)):
        x, y = rb.get((ch, region), (0, 0)), rr.get((ch, region), (0, 0))
        rep.raw("rollup", ch, region, x[0], f"{x[1]:016x}", y[0], f"{y[1]:016x}")
    delta = {k: rr.get(k, (0, 0))[0] - rb.get(k, (0, 0))[0] for k in set(rb) | set(rr)}
    changed, tables = {}, {"vertex": [0, 0], "surfaces": [0, 0], "other": [0, 0]}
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
        if (x or y).get("bad_index"):
            rep.add("FAIL", f"channel/{ch}", f"{name} 有越界索引")
        differs = x is None or y is None or not same(x, y)
        if key[2] == "table" and ch == "material":
            kind = "vertex" if key[1].endswith("/paint") else "surfaces" if key[1].startswith("surfaces/") else "other"
            tables[kind][0] += 1
            tables[kind][1] += differs
        if differs:
            changed.setdefault(ch, []).append(name)
            if identical:
                rep.add("FAIL", f"channel/{ch}", f"{name} 与 base 不同，{edit} 之后必须逐位相同")
            elif x is None or y is None:
                rep.add("INFO", f"channel/{ch}", f"内容流 {name} 只在一份日志里（页数变化），已并入通道归并")
    for ch in GEOMETRY:
        if (ch, "rest") not in rb or (ch, "rest") not in rr:
            continue
        if rb[(ch, "rest")] != rr[(ch, "rest")]:
            rep.add("FAIL", f"channel/{ch}",
                    f"归并后区域外的面变了（{delta[(ch, 'rest')]:+d} 面），影响超出登记范围")
        if edit == "paint" and rb[(ch, "*")] != rr[(ch, "*")]:
            rep.add("FAIL", f"channel/{ch}", "归并后的位置摘要变了，换材质不应移动任何面")

    for ch in CHANNELS:
        item = f"channel/{ch}"
        pages = (sum(k[0] == ch for k in b), sum(k[0] == ch for k in r))
        if not all(pages):
            missing = " 和 ".join(l for l, n in zip(("base", "run"), pages) if not n)
            rep.add("UNOBSERVED", item, f"{missing} 没有这条通道的真实内容", True)
            continue
        if rep.has("FAIL", item):
            continue
        moved = {reg: delta.get((ch, reg), 0) for reg in names}
        lost = -moved.get("old", 0)
        others = {k: v for k, v in moved.items() if k not in ("old", target) and v}
        if ch == "material":
            if identical:
                rep.add("VERIFIED", item, f"{pages[1]} 张表与 base 逐位相同", True)
            elif edit in ("remove", "rebuild", "paint") and ch not in changed:
                rep.add("FAIL", item, f"{edit} 之后材质通道没有任何变化")
            else:
                note = "逐位相同" if ch not in changed else f"{len(changed[ch])} 张表有变化"
                rep.add("VERIFIED", item, f"{pages[1]} 张表，{note}", True)
            continue
        if identical:
            rep.add("VERIFIED", item, f"{pages[1]} 条内容流与 base 逐位相同", True)
        elif edit == "paint":
            if any(moved.values()):
                rep.add("FAIL", item, f"换材质不应改变面数：{moved}")
            else:
                rep.add("VERIFIED", item, f"{pages[1]} 条内容流，归并后位置与面数不变", True)
        elif lost <= 0:
            rep.add("FAIL", item, f"旧址没有减少（{-lost:+d} 面），这条通道没有跟着更新")
        elif others:
            rep.add("FAIL", item, f"不该变的区域变了：{others}")
        elif edit == "remove":
            rep.add("VERIFIED", item, f"旧址 {-lost:+d} 面，其余区域不变", True)
        elif moved.get(target, 0) != lost:
            rep.add("FAIL", item, f"旧址 {-lost:+d} 面，{target} {moved.get(target, 0):+d} 面，两者应相等")
        else:
            rep.add("VERIFIED", item, f"旧址 {-lost:+d} 面，{target} {lost:+d} 面，其余区域不变", True)

    # 换材质：主画面与镜像共用的顶点颜色表、光追命中用的表面表，必须各自都变。
    # 只有其中一张变，就是另一条通道还在用旧颜色。
    if edit == "paint":
        for kind, label in (("vertex", "顶点颜色表 */paint（主画面与镜像）"), ("surfaces", "命中表面表 surfaces/*（光追）")):
            total, moved_tables = tables[kind]
            if not total:
                rep.add("UNOBSERVED", f"paint/{kind}", f"日志里没有{label}", True)
            elif not moved_tables:
                rep.add("FAIL", f"paint/{kind}", f"{label} {total} 张全部与 base 相同：这条通道没有换色")
            else:
                rep.add("VERIFIED", f"paint/{kind}", f"{label} {moved_tables}/{total} 张有变化", True)

    # 期望面数。主画面与镜像是全部细节档，必须相等。投影者段和 BLAS 输入只含一部分档位
    #（移动端 TraceBuilder::fit 会丢掉细档，casters 也只是一段），所以只要求同号且不超过期望。
    for e in (x for x in run if x["kind"] == "expect"):
        got, want = delta.get((e["ch"], e["region"]), 0), e["delta_faces"]
        item = f"expect/{e['ch']}/{e['region']}"
        if e["ch"] in ("main", "mirror") or want == 0:
            status = "VERIFIED" if got == want else "FAIL"
            rep.add(status, item, f"期望 {want:+d} 面，独立数得 {got:+d} 面")
        elif got and (got > 0) == (want > 0) and abs(got) <= abs(want):
            rep.add("VERIFIED", item, f"全档期望 {want:+d} 面，这条通道保留的档位里数得 {got:+d} 面")
        else:
            rep.add("FAIL", item, f"全档期望 {want:+d} 面，数得 {got:+d} 面：应同号、非零且不超过期望")

    if edit == "redo" or like is not None:
        if like is None:
            rep.add("UNOBSERVED", "like", "redo 应与 move 逐位相同，没有给 --like move.log", True)
        else:
            other = streams(like)
            diff = sorted(f"{k[0]}:{k[1]}#{k[3]}" for k in set(other) | set(r)
                          if k not in other or k not in r or not same(other[k], r[k]))
            if diff:
                rep.add("FAIL", "like", f"与 {like[0]['edit']} 那次不同的内容流：{' '.join(diff[:6])}")
            else:
                rep.add("VERIFIED", "like", f"{len(r)} 条内容流与 {like[0]['edit']} 那次逐位相同", True)

    # ---- 每图凭据 ----------------------------------------------------------
    # 按图号配对。视角名可以是 old_front 这类标签，也可以是 DYN-0k，两边必须相同。
    shots = lambda rows: {x["image"]: x for x in rows if x["kind"] == "shot"}
    sb, sr = shots(base), shots(run)
    for label, rows, table in (("base", base, sb), ("run", run, sr)):
        if len([x for x in rows if x["kind"] == "shot"]) != len(table):
            rep.add("FAIL", "shot", f"{label} 里同一个图号有不止一张图")
        for number, x in table.items():
            if not 1 <= number <= len(VIEWS):
                rep.add("INFO", "shot", f"{label} 有约定之外的图号 {number}（{x['view']}）")
    for image, view in enumerate(VIEWS, 1):
        x, y = sb.get(image), sr.get(image)
        for label, row, rows in (("base", x, base), ("run", y, run)):
            if row is None:
                continue
            rep.raw("shot", view, label, row["image"], row.get("serial"), row.get("crc32"),
                    row["pose"]["h"], row["pose"]["m"], row.get("uniforms", {}).get("h"), row["pub"]["h"])
            for ch, per in (row.get("in_frustum") or {}).items():
                for region, (seen, total) in per.items():
                    rep.raw("in_frustum", view, label, ch, region, seen, total)
            for key, obs in row.get("obs", {}).items():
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
        for label, row, rows in (("base", x, base), ("run", y, run)):
            final = rows[-1].get("pub")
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
                path = None if folder is None else pathlib.Path(folder) / f"DYN-{image:02d}.png"
                if path is None or not path.is_file():
                    rep.add("UNOBSERVED", f"file/{view}", f"{label} 没有给图片，文件未核对")
                    continue
                actual = f"{zlib.crc32(path.read_bytes()) & 0xFFFFFFFF:08x}"
                status = "VERIFIED" if actual == row["crc32"] else "FAIL"
                rep.add(status, f"file/{view}", f"{label} {path.name} 实算 {actual}，凭据 {row['crc32']}")
        if "uniforms" in x and "uniforms" in y:
            note = "逐位相同" if x["uniforms"] == y["uniforms"] else "不同"
            rep.add("INFO", f"uniforms/{view}", f"{note}：base {x['uniforms']['h']} run {y['uniforms']['h']}")
        for key in STATES:
            ox, oy = x.get("obs", {}).get(key), y.get("obs", {}).get(key)
            item = f"state/{key}/{view}"
            if ox is None or oy is None or "unknown" in (ox["s"], oy["s"]):
                rep.add("UNOBSERVED", item, f"base {ox and ox['s']} run {oy and oy['s']}", True)
            elif ox["s"] != oy["s"]:
                rep.add("FAIL", item, f"参与状态不同：base {ox['s']} run {oy['s']}，两张图不可比")
            else:
                rep.add("VERIFIED", item, f"{ox['s']}，数量 base {ox.get('n', '-')} run {oy.get('n', '-')}", True)
        # 太阳直射在、两条投影路径却都观测为不参与：这张图里没有投影。
        for label, row in (("base", x), ("run", y)):
            o = {k: v["s"] for k, v in row.get("obs", {}).items()}
            if o.get("light/sun") == "yes" and o.get("shadow/district") == "no" and o.get("shadow/rt") == "no":
                rep.add("FAIL", f"state/shadow/{view}", f"{label} 有太阳直射，但街区深度和光追两条投影路径都没有参与")
        fx, fy = x.get("in_frustum"), y.get("in_frustum")
        site = "old" if view.startswith("old") else DESTINATION["move" if view.startswith("move") else "rebuild"][0]
        site = site if site in names else next((n for n in ("new",) if n in names), site)
        if fx is None or fy is None or site not in fx.get("main", {}):
            rep.add("UNOBSERVED", f"frustum/{view}", "没有视锥平面，入镜面数未统计")
            continue
        (sx, tx), (sy, ty) = fx["main"][site], fy["main"][site]
        want = delta.get(("main", site), 0)
        if ty - tx != want:
            rep.add("FAIL", f"frustum/{view}", f"{site} 盒内面数变化 {ty - tx:+d}，与内容流的 {want:+d} 不符")
        elif identical or edit == "paint" or want == 0:
            status = "VERIFIED" if (sx, tx) == (sy, ty) else "FAIL"
            rep.add(status, f"frustum/{view}", f"{site} 入镜 base {sx}/{tx} run {sy}/{ty}")
        elif site == "old":
            status = "VERIFIED" if sx > 0 and sy < sx else "FAIL"
            rep.add(status, f"frustum/{view}", f"旧址入镜面数 {sx} → {sy}（入镜不等于可见，暴露面以图为准）")
        else:
            status = "VERIFIED" if sy > sx else "FAIL"
            rep.add(status, f"frustum/{view}", f"{site} 入镜面数 {sx} → {sy}")

    for x in run:
        if x["kind"] == "unavailable":
            rep.add("UNOBSERVED", f"unavailable/{x['ch']}", f"{x['name']}：{x['why']}")
        if x["kind"] == "claimed":
            rep.raw("claimed", x["name"], *x["values"])
            rep.add("INFO", "claimed", f"{x['name']} = {x['values']}（自报，只展示）")
    gpu = lambda rows: {(x["ch"], x["name"], x["what"]): (x["bytes"], x["dims"]) for x in rows if x["kind"] == "gpu"}
    gb, gr = gpu(base), gpu(run)
    for key in sorted(set(gb) | set(gr)):
        rep.raw("gpu", *key, gb.get(key), gr.get(key))
        if gb.get(key) != gr.get(key):
            rep.add("FAIL" if identical else "INFO", f"gpu/{key[0]}", f"{key[1]} {key[2]}：{gb.get(key)} → {gr.get(key)}")
    return rep


def render(rep, tsv=None):
    for status, item, text, required in rep.rows:
        print(f"{status} {item} {text}" + (" [必查]" if required and status == "UNOBSERVED" else ""))
    lines = ["\t".join(("DATA",) + row) for row in rep.data]
    if tsv:
        pathlib.Path(tsv).write_text("\n".join(lines) + "\n", encoding="utf-8")
    else:
        print("\n".join(lines))
    count = lambda s: sum(r[0] == s for r in rep.rows)
    print(f"compare222 verdict={rep.verdict()} verified={count('VERIFIED')} "
          f"unobserved={count('UNOBSERVED')} fail={count('FAIL')} data_rows={len(rep.data)}")
    return {"PASS": 0, "FAIL": 1, "INCOMPLETE": 2}[rep.verdict()]


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return load(f.read(), str(path))


def self_test(folder):
    """用随附样例日志跑正控和负控。manifest.json 写明每份日志应得的结论和应出现的条目。"""
    folder = pathlib.Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    base = read(folder / "base.log")
    for name, case in manifest["cases"].items():
        like = read(folder / case["like"]) if case.get("like") else None
        rep = compare(base, read(folder / name), like)
        got = rep.verdict()
        assert got == case["verdict"], (name, got, [r for r in rep.rows if r[0] in ("FAIL", "UNOBSERVED") and (r[0] == "FAIL" or r[3])])
        for status, needle in case.get("must", []):
            assert rep.has(status, needle), (name, status, needle, rep.rows)
        print(f"{name}: {got}" + "".join(f" [{s} {n}]" for s, n in case.get("must", [])))
    text = (folder / "remove.log").read_text(encoding="utf-8")
    broken = {"截断": text[: text.rindex(PREFIX)], "改动": text.replace('"n":2', '"n":3', 1),
              "拼接": text + (folder / "move.log").read_text(encoding="utf-8")}
    for label, bad in broken.items():
        try:
            load(bad, label)
            raise AssertionError(label)
        except ValueError as e:
            print("refused:", e)
    render(compare(base, read(folder / "rebuild.log")))
    print(f"self-test ok: {len(manifest['cases'])} logs")


def main(argv):
    if len(argv) == 3 and argv[1] == "--self-test":
        return self_test(argv[2])
    if len(argv) < 3 or len(argv) % 2 == 0:
        raise SystemExit(__doc__)
    options = dict(zip(argv[3::2], argv[4::2]))
    unknown = set(options) - {"--like", "--base-images", "--run-images", "--tsv"}
    if unknown:
        raise SystemExit(f"未知参数 {sorted(unknown)}")
    like = read(options["--like"]) if "--like" in options else None
    rep = compare(read(argv[1]), read(argv[2]), like, options.get("--base-images"), options.get("--run-images"))
    sys.exit(render(rep, options.get("--tsv")))


if __name__ == "__main__":
    main(sys.argv)
