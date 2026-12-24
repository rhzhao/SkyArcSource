"""Duo219 R8 · C01 · 222 诊断照片的投影范围离线检查。入口和参数与 R4、R5 相同。

R8：退出码 1 冲突；2 缺帧或缺证；3 六帧都核到、只剩 origin 未绑定（证据阶段一致，不是验收）。不返回 0。

R6：每张图要与同一次启动的发布内容绑定（凭据的 pub 等于日志封口的 pub，元数据的 row 等于凭据的 serial）；
图号和帧号不得重复；vp 不得退化；入镜面数必须是 0<=seen<=total 的两个整数。
origin 不在凭据里，像素框的位置无法与启动绑定，单列一条 UNOBSERVED，因此退出码最好也是 2。

    python3 -I -B frame222.py <dynamic219.json> <含 PUB219 行的日志> [宽 高]
    python3 -I -B frame222.py --self-test

用每张图实际使用的 vp 把各区域盒投到屏幕上，回答“这张图有没有对着它该拍的地方，占画面多大”。
不读图片，不读 GPU，不改任何包。不判断遮挡，也不判断画面内容对不对。

相对 R4：
  盒子先在齐次裁剪空间里按 Metal 的六个面裁剪（-w<=x<=w，-w<=y<=w，0<=z<=w），再投影。
  近裁面前面的盒子、跨过相机平面的盒子、只是包围框扫过画面的盒子，都按真实可见部分算。
  vp、origin、eye 必须是 16、3、3 个有限数，空值和非数直接判未观测，不会抛异常。
  日志必须是单段、封口完好的 PUB219（用同目录 compare222.load 校验）。
  元数据的 mode、build 必须与日志的 edit、build 一致。
  每张图的 vp 加 eye 重算摘要，必须等于日志里该图凭据的 pose。
  盒子整个在画面里时，采集模块数到的入镜面数必须等于盒内总面数；缺入镜面数判未观测。
图号 1、2 应对着 old，3、4 对着 near，5、6 对着 far。
结果：VERIFIED、FAIL、UNOBSERVED。退出码：全部 VERIFIED 为 0，有 FAIL 为 1，否则 2。
"""
import importlib.util
import json
import math
import pathlib
import struct
import sys

SITES = ("old", "old", "near", "near", "far", "far")
M64 = (1 << 64) - 1
# 盒子的六个面，角点编号 = x*4 + y*2 + z。
FACES = ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))
# 六个裁剪面，均写成 f(clip) >= 0。
PLANES = (lambda c: c[3] + c[0], lambda c: c[3] - c[0], lambda c: c[3] + c[1],
          lambda c: c[3] - c[1], lambda c: c[2], lambda c: c[3] - c[2])


def compare222():
    spec = importlib.util.spec_from_file_location("compare222", pathlib.Path(__file__).resolve().parent / "compare222.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def finite(values, count):
    return (isinstance(values, list) and len(values) == count
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
                    and abs(v) <= 3.4028234663852886e38 for v in values))


def det4(m):
    """4x4 行列式（列主序与行主序的行列式相同）。"""
    def minor(rows, cols):
        if len(rows) == 1:
            return m[rows[0] * 4 + cols[0]]
        return sum((-1) ** i * m[rows[0] * 4 + c] * minor(rows[1:], cols[:i] + cols[i + 1:]) for i, c in enumerate(cols))
    return minor([0, 1, 2, 3], [0, 1, 2, 3])


def pose_digest(floats):
    """与采集模块 Collector::shot 对 pose 的摘要相同：逐个 f32 的小端位模式。"""
    seed, ordered, total = 0xCBF29CE484222325, 0, 0
    for n, f in enumerate(floats):
        own = seed
        for byte in struct.pack("<f", f):
            own = ((own ^ byte) * 0x100000001B3) & M64
        ordered = seed if n == 0 else ordered
        for byte in own.to_bytes(8, "little"):
            ordered = ((ordered ^ byte) * 0x100000001B3) & M64
        x = own ^ 0x9E3779B97F4A7C15
        x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & M64
        x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & M64
        total = (total + (x ^ (x >> 31))) & M64
    return {"n": len(floats), "h": f"{ordered:016x}", "m": f"{total:016x}"}


def clip(polygon):
    """Sutherland–Hodgman：把齐次坐标多边形裁到六个面以内。"""
    for plane in PLANES:
        out = []
        for i, a in enumerate(polygon):
            b = polygon[(i + 1) % len(polygon)]
            fa, fb = plane(a), plane(b)
            if fa >= 0:
                out.append(a)
            if (fa >= 0) != (fb >= 0):
                t = fa / (fa - fb)
                out.append([a[k] + t * (b[k] - a[k]) for k in range(4)])
        polygon = out
        if not polygon:
            break
    return polygon


def project(vp, origin, box):
    """返回 (状态, 可见部分的屏幕占比, NDC 包围框)。vp 列主序，裁剪坐标 = vp · (世界 − origin, 1)。
    占比是裁剪后可见多边形的并集包围框面积，仍是上界，但只由真正在视锥里的部分决定。"""
    corners = []
    for x in (box["lo"][0], box["hi"][0]):
        for y in (box["lo"][1], box["hi"][1]):
            for z in (box["lo"][2], box["hi"][2]):
                q = [x - origin[0], y - origin[1], z - origin[2], 1.0]
                corners.append([sum(vp[col * 4 + row] * q[col] for col in range(4)) for row in range(4)])
    inside = all(all(plane(c) >= 0 for plane in PLANES) for c in corners)
    points = []
    for face in FACES:
        for c in clip([corners[i] for i in face]):
            if c[3] > 1e-9:
                points.append((c[0] / c[3], c[1] / c[3]))
    if not points:
        behind = all(c[3] <= 0 for c in corners)
        near = all(PLANES[5](c) < 0 for c in corners)
        return ("behind" if behind else "nearer than the near plane" if near else "outside"), 0.0, None
    lo = [max(-1.0, min(p[i] for p in points)) for i in (0, 1)]
    hi = [min(1.0, max(p[i] for p in points)) for i in (0, 1)]
    share = max(0.0, hi[0] - lo[0]) * max(0.0, hi[1] - lo[1]) / 4.0
    return ("inside" if inside else "partial"), share, (lo, hi)


def check(meta, log_text, size=None):
    rows = compare222().load(log_text, "log")           # 单段、封口完好，否则 ValueError
    start = rows[0]
    regions = {g["name"]: g for g in start.get("regions", [])}
    shot_rows = [r for r in rows if r["kind"] == "shot"]
    shots = {r.get("image"): r for r in shot_rows}
    out = []
    if len(shots) != len(shot_rows):
        out.append(("FAIL", "log", "日志里同一个图号有不止一张图"))
    final = rows[-1].get("pub")
    if not isinstance(meta, dict) or not isinstance(meta.get("frames"), list):
        return [("FAIL", "meta", "dynamic219.json 没有 frames 数组")]
    for key, want in (("mode", start["edit"]), ("build", start["build"])):
        if meta.get(key) != want:
            out.append(("FAIL", "meta", f"元数据的 {key} 是 {meta.get(key)!r}，日志是 {want!r}：两者不是同一次启动"))
    frames = {f.get("serial"): f for f in meta["frames"] if isinstance(f, dict)}
    if len(frames) != len(meta["frames"]):
        out.append(("FAIL", "meta", "frames 里有重复的 serial，或有不是对象的项"))
    out.append(("UNOBSERVED", "frame/origin", "origin 只在元数据里，凭据的 pose 摘要不含它：像素框的位置没有与这次启动绑定，"
                "只有“盒子整个入镜时入镜面数等于盒内面数”这一条间接约束"))
    for image, site in enumerate(SITES, 1):
        f, item = frames.get(image), f"frame/DYN-{image:02d}/{site}"
        if f is None or site not in regions:
            out.append(("UNOBSERVED", item, "缺这一帧，或日志里没有这个区域"))
            continue
        if not (finite(f.get("vp"), 16) and finite(f.get("origin"), 3) and finite(f.get("eye"), 3)):
            out.append(("UNOBSERVED", item, "vp、origin 或 eye 不是 16、3、3 个有限数（含空值或非数）"))
            continue
        shot = shots.get(image)
        if shot is None:
            out.append(("UNOBSERVED", item, "日志里没有这张图的凭据"))
            continue
        if shot["pose"] != pose_digest(f["vp"] + f["eye"]):
            out.append(("FAIL", item, "元数据的 vp 加 eye 与日志里这张图的 pose 摘要不符：不是同一帧，或数值被改过"))
            continue
        if abs(det4(f["vp"])) < 1e-30:
            out.append(("FAIL", item, "vp 是退化矩阵（行列式为 0，例如近裁面为 0）：深度裁剪没有意义"))
            continue
        if final is None or "pub" not in shot or "serial" not in shot or "row" not in f:
            out.append(("UNOBSERVED", item, "旧格式：缺日志内容封口、凭据的 pub 或 serial、元数据的 row，这张图没有与发布内容绑定"))
            continue
        if shot["pub"] != final:
            out.append(("FAIL", item, "这张图凭据里的发布内容封口与日志结尾不同：拍图前后发布内容变过"))
            continue
        if shot["serial"] != f["row"]:
            out.append(("FAIL", item, f"元数据的 row 是 {f['row']!r}，凭据的 serial 是 {shot['serial']!r}：不是同一帧"))
            continue
        state, share, box = project(f["vp"], f["origin"], regions[site])
        text = f"{state}，可见部分占画面至多 {share * 100:.2f}%"
        if box and size:
            px = [((box[0][0] + 1) / 2 * size[0], (1 - (box[1][1] + 1) / 2) * size[1]),
                  ((box[1][0] + 1) / 2 * size[0], (1 - (box[0][1] + 1) / 2) * size[1])]
            text += f"，像素框 {px[0][0]:.0f},{px[0][1]:.0f} – {px[1][0]:.0f},{px[1][1]:.0f}"
        if share <= 0:
            out.append(("FAIL", item, text + "：这张图没有对着该区域"))
            continue
        seen = ((shot.get("in_frustum") or {}).get("main") or {}).get(site)
        if seen is None:
            out.append(("UNOBSERVED", item, text + "；日志里没有入镜面数，无法交叉核对"))
        elif not (isinstance(seen, list) and len(seen) == 2 and all(type(v) is int for v in seen) and 0 <= seen[0] <= seen[1]):
            out.append(("FAIL", item, text + f"；入镜面数 {seen!r} 不是 0<=seen<=total 的两个整数"))
        elif seen[1] > 0 and seen[0] == 0:
            out.append(("FAIL", item, text + f"；但采集模块数到的入镜面数是 0/{seen[1]}：视锥平面的坐标约定与 vp 不一致"))
        elif state == "inside" and seen[0] != seen[1]:
            out.append(("FAIL", item, text + f"；盒子整个在画面里，入镜面数却是 {seen[0]}/{seen[1]}"))
        else:
            out.append(("VERIFIED", item, text + f"；入镜面数 {seen[0]}/{seen[1]}"))
        for other, g in regions.items():
            if other != site:
                s2, share2, _ = project(f["vp"], f["origin"], g)
                out.append(("INFO", f"frame/DYN-{image:02d}/{other}", f"{s2}，至多 {share2 * 100:.2f}%"))
    return out


def render(results):
    for status, item, text in results:
        print(status, item, text)
    fail = sum(r[0] == "FAIL" for r in results)
    missing = sum(r[0] == "UNOBSERVED" for r in results)
    verified = sum(r[0] == "VERIFIED" for r in results)
    only_origin = verified == len(SITES) and all(r[1] == "frame/origin" for r in results if r[0] == "UNOBSERVED")
    # 冻结格式下 origin 永远未绑定，所以没有 0。万一没有任何未观测项，也按 3 报：投影框不是验收证据。
    code = 1 if fail else 3 if only_origin else 2
    print(f"frame222 verified={verified} unobserved={missing} fail={fail} exit={code}")
    return code


def self_test():
    cmp = compare222()

    def look(eye, target, fov=43.0, aspect=1.42, near=0.55):
        norm = lambda v: [x / math.sqrt(sum(y * y for y in v)) for x in v]
        cross = lambda a, b: [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
        dot = lambda a, b: sum(x * y for x, y in zip(a, b))
        f = norm([t - e for t, e in zip(target, eye)])
        s = norm(cross(f, [0, 1, 0]))
        u = cross(s, f)
        view = [s[0], u[0], -f[0], 0, s[1], u[1], -f[1], 0, s[2], u[2], -f[2], 0, -dot(s, eye), -dot(u, eye), dot(f, eye), 1]
        k = 1 / math.tan(math.radians(fov) / 2)
        proj = [k / aspect, 0, 0, 0, 0, k, 0, 0, 0, 0, 0, -1, 0, 0, near, 0]
        m = [sum(proj[c * 4 + r] * view[col * 4 + c] for c in range(4)) for col in range(4) for r in range(4)]
        return [struct.unpack("<f", struct.pack("<f", v))[0] for v in m]   # 元数据里是 f32

    f32 = lambda vs: [struct.unpack("<f", struct.pack("<f", v))[0] for v in vs]
    box = lambda x: {"lo": [x - 10, 0, -10], "hi": [x + 10, 30, 10]}
    regions = [dict(box(0), name="old"), dict(box(60), name="near"), dict(box(400), name="far")]
    origin = [5.0, 2.0, 7.0]
    centre = {"old": [0, 15, 0], "near": [60, 15, 0], "far": [400, 15, 0]}

    def launch(edits=None, frames_edit=None, seen=9):
        content = {"kind": "content", "ch": "main", "name": "district/0", "what": "triangles",
                   "all": {"n": 9, "h": "0" * 16, "m": "0" * 16}}
        head = [{"kind": "start", "schema": 2, "regions": regions}, content]
        pub = cmp.seal([cmp.PREFIX + json.dumps(dict(content, seq=1, edit="remove", build=222))])
        frames, lines = [], head
        for image, site in enumerate(SITES, 1):
            t = [c - o for c, o in zip(centre[site], origin)]
            e = f32([t[0], t[1] + 20, t[2] + (90 if image % 2 else -90)])
            frame = {"serial": image, "row": 100 + image, "origin": origin, "eye": e, "vp": look(e, t)}
            (frames_edit or (lambda i, f: None))(image, frame)
            frames.append(frame)
            shot = {"kind": "shot", "image": image, "view": f"DYN-{image:02d}", "pose": pose_digest(frame["vp"] + frame["eye"]),
                    "in_frustum": {"main": {site: [seen, 9]}}, "pub": pub, "serial": 100 + image}
            (edits or (lambda i, s: None))(image, shot)
            lines.append(shot)
        raw = [cmp.PREFIX + json.dumps(dict(l, seq=n, edit="remove", build=222)) for n, l in enumerate(lines)]
        raw.append(cmp.PREFIX + json.dumps({"seq": len(raw), "edit": "remove", "build": 222, "kind": "end",
                                            "lines": len(raw), "all": cmp.seal(raw), "pub": pub}))
        return {"mode": "remove", "build": 222, "frames": frames}, "noise\n" + "\n".join(raw) + "\n"

    def statuses(results):
        return {r[1]: r[0] for r in results if r[0] != "INFO" and r[1] != "frame/origin"}

    meta, log = launch()
    good = check(meta, log, (2853, 2007))
    assert list(statuses(good).values()) == ["VERIFIED"] * 6, good
    assert render(good) == 3 and ("UNOBSERVED", "frame/origin") in [r[:2] for r in good]   # 六帧齐、只剩 origin：3
    short_meta, short_log = launch()
    short_meta["frames"].pop()                                                             # 缺一帧：2
    assert render(check(short_meta, short_log)) == 2
    assert render(check(*launch(edits=lambda i, s: s.pop("in_frustum")))) == 2             # 缺入镜面数：2
    assert render(check(*launch(seen=10))) == 1                                            # 冲突：1

    def retarget(image, frame, eye, target):
        if image == 1:
            frame["eye"], frame["vp"] = f32(eye), look(f32(eye), target)

    t = [c - o for c, o in zip(centre["old"], origin)]
    cases = {
        # 相机背对旧址
        "away": (launch(frames_edit=lambda i, f: retarget(i, f, [t[0], t[1], t[2] + 90], [t[0], t[1], t[2] + 500])), "FAIL", "没有对着"),
        # 相机在盒子里贴着一面墙往外看：整个盒子都在近裁面与相机之间或身后
        "near": (launch(frames_edit=lambda i, f: retarget(i, f, [t[0], t[1], t[2] + 10.2], [t[0], t[1], t[2] + 500])), "FAIL", "没有对着"),
        # 入镜面数为 0，说明视锥平面约定不一致
        "convention": (launch(edits=lambda i, s: s["in_frustum"]["main"].update({SITES[i - 1]: [0, 9]}) if i == 2 else None), "FAIL", "坐标约定"),
        # 盒子整个在画面里，却只数到 1 个面
        "partial-count": (launch(seen=1), "FAIL", "整个在画面里"),
        # 没有入镜面数
        "no-frustum": (launch(edits=lambda i, s: s.pop("in_frustum")), "UNOBSERVED", "没有入镜面数"),
        # 元数据里的 vp 含空值
        "null": (launch(), "UNOBSERVED", "有限数"),
    }
    for name, ((m, l), want, needle) in cases.items():
        if name == "null":      # 空值是事后写进元数据的，凭据仍是原来的
            m2, l = launch()
            m2["frames"][0]["vp"][3] = None
            m = m2
        results = check(m, l)
        first = next(r for r in results if r[1] == ("frame/DYN-02/old" if name == "convention" else "frame/DYN-01/old"))
        assert first[0] == want and needle in first[2], (name, first)
        print(f"{name}: {first[0]} {first[2][:60]}")
    # R6 负控：发布内容封口不符、帧号不符、旧格式、近裁面为 0、入镜面数畸形、重复图号、超出 f32 的数
    def one(results, image=1):
        return next(r for r in results if r[1].startswith(f"frame/DYN-{image:02d}/") and r[0] != "INFO")
    for name, kw, want, needle in (
            ("pub-differs", dict(edits=lambda i, s: s.update(pub=dict(s["pub"], h="f" * 16)) if i == 1 else None), "FAIL", "发布内容封口"),
            ("row-differs", dict(frames_edit=lambda i, f: f.update(row=7) if i == 1 else None), "FAIL", "不是同一帧"),
            ("old-format", dict(edits=lambda i, s: s.pop("pub")), "UNOBSERVED", "旧格式"),
            ("seen-over", dict(seen=10), "FAIL", "0<=seen<=total"),
            ("seen-short", dict(edits=lambda i, s: s["in_frustum"]["main"].update({SITES[i - 1]: [9]})), "FAIL", "0<=seen<=total")):
        got = one(check(*launch(**kw)))
        assert got[0] == want and needle in got[2], (name, got)
        print(f"{name}: {got[0]} {got[2][:50]}")
    m0, l0 = launch()
    # 近裁面为 0 的帧，凭据也按它生成，只留矩阵退化这一处问题
    m1, l1 = launch(frames_edit=lambda i, f: f.update(vp=look(f["eye"], [c - o for c, o in zip(centre["old"], origin)], near=0.0)) if i == 1 else None)
    got = one(check(m1, l1))
    assert got[0] == "FAIL" and "退化" in got[2], got
    print("near-zero:", got[0], got[2][:40])
    dup = json.loads(json.dumps(m0))
    dup["frames"].append(dict(dup["frames"][0]))
    assert any(r[0] == "FAIL" and "重复" in r[2] for r in check(dup, l0))
    huge = json.loads(json.dumps(m0))
    huge["frames"][0]["vp"][0] = 1e39
    assert one(check(huge, l0))[0] == "UNOBSERVED"
    for broken in ({"frames": None}, {"mode": "remove", "build": 222, "frames": [None, 3, "x"]}, []):
        assert any(r[0] in ("FAIL", "UNOBSERVED") for r in check(broken, l0))
    # 元数据与日志不是同一次启动、vp 被改过、日志被截断或是两段
    other = dict(meta, mode="base")
    assert any(r[0] == "FAIL" and "同一次启动" in r[2] for r in check(other, log))
    edited = json.loads(json.dumps(meta))
    edited["frames"][2]["vp"][0] += 0.5
    assert statuses(check(edited, log))["frame/DYN-03/near"] == "FAIL"
    for bad in (log[: log.rindex(cmp.PREFIX)], log + log):
        try:
            check(meta, bad)
            raise AssertionError("broken log accepted")
        except ValueError as e:
            print("refused:", e)
    # 包围框扫过画面但盒子其实在视锥一角之外：裁剪后没有可见部分
    wide = look([0.0, 0.0, 0.0], [0.0, 0.0, -1.0])
    corner = {"lo": [9.0, 9.0, -6.0], "hi": [11.0, 11.0, -4.0]}
    assert project(wide, [0, 0, 0], corner)[1] == 0.0
    assert project(wide, [0, 0, 0], {"lo": [-1.0, -1.0, -6.0], "hi": [1.0, 1.0, -4.0]})[0] == "inside"
    assert project(wide, [0, 0, 0], {"lo": [-1.0, -1.0, -0.4], "hi": [1.0, 1.0, -0.1]})[1] == 0.0
    assert project(wide, [0, 0, 0], {"lo": [-1.0, -1.0, -6.0], "hi": [1.0, 1.0, 6.0]})[0] == "partial"
    print("self-test ok")


def main(argv):
    if argv[1:] == ["--self-test"]:
        return self_test()
    if len(argv) not in (3, 5):
        raise SystemExit(__doc__)
    try:
        with open(argv[1], encoding="utf-8") as f:
            meta = json.load(f)
        with open(argv[2], encoding="utf-8", errors="replace") as f:
            log = f.read()
        results = check(meta, log, (int(argv[3]), int(argv[4])) if len(argv) == 5 else None)
    except (ValueError, KeyError, TypeError, OSError, OverflowError, AttributeError, IndexError) as e:
        print(f"frame222 refused={type(e).__name__}: {e}")
        sys.exit(1)
    sys.exit(render(results))


if __name__ == "__main__":
    main(sys.argv)
