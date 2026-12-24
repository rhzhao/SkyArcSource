"""Duo219 R4 · C01 · 222 诊断照片的投影范围离线检查（JC-R3-02 并行试的离线部分）。

    python3 -I -B frame222.py <dynamic219.json> <含 PUB219 行的日志> [宽 高]
    python3 -I -B frame222.py --self-test

只做一件事：用每张图实际使用的 vp 把各区域盒投到屏幕上，回答“这张图有没有对着它该拍的地方，
占画面多大”。不读图片，不读 GPU，不改任何包。它不判断遮挡，也不判断画面内容对不对。

输入：
  dynamic219.json  C03 写的每图元数据，frames[] 里要有 serial、vp（列主序 16 个数）、origin（3 个数）
  日志             取其中 PUB219 start 行的 regions，以及 shot 行的 in_frustum 做交叉核对
图号 1、2 应对着 old，3、4 对着 near，5、6 对着 far。
结果：VERIFIED 盒子在画面里；FAIL 盒子完全在画面外或在相机后面；UNOBSERVED 缺帧或缺 vp。
退出码：全部 VERIFIED 为 0，有 FAIL 为 1，否则 2。
"""
import json
import math
import sys

PREFIX = "PUB219 "
SITES = ("old", "old", "near", "near", "far", "far")


def project(vp, origin, box):
    """返回 (状态, 画面占比, NDC 包围框)。vp 列主序，裁剪坐标 = vp · (世界 − origin, 1)。"""
    corners = [(x, y, z) for x in (box["lo"][0], box["hi"][0])
               for y in (box["lo"][1], box["hi"][1]) for z in (box["lo"][2], box["hi"][2])]
    pts = []
    for c in corners:
        q = [c[i] - origin[i] for i in range(3)] + [1.0]
        clip = [sum(vp[col * 4 + row] * q[col] for col in range(4)) for row in range(4)]
        if clip[3] > 1e-6:
            pts.append((clip[0] / clip[3], clip[1] / clip[3]))
    if not pts:
        return "behind", 0.0, None
    lo = [min(p[i] for p in pts) for i in (0, 1)]
    hi = [max(p[i] for p in pts) for i in (0, 1)]
    w = max(0.0, min(hi[0], 1.0) - max(lo[0], -1.0))
    h = max(0.0, min(hi[1], 1.0) - max(lo[1], -1.0))
    if w == 0.0 or h == 0.0:
        return "outside", 0.0, (lo, hi)
    whole = len(pts) == 8 and lo[0] >= -1 and hi[0] <= 1 and lo[1] >= -1 and hi[1] <= 1
    return ("inside" if whole else "partial"), w * h / 4.0, (lo, hi)


def check(meta, log_text, size=None):
    rows = [json.loads(l[l.index(PREFIX) + len(PREFIX):]) for l in log_text.splitlines() if PREFIX in l]
    start = next((r for r in rows if r.get("kind") == "start"), None)
    if start is None:
        raise ValueError("日志里没有 PUB219 start 行")
    regions = {g["name"]: g for g in start["regions"]}
    shots = {r["image"]: r for r in rows if r.get("kind") == "shot"}
    frames = {f.get("serial"): f for f in meta.get("frames", [])}
    out = []
    for image, site in enumerate(SITES, 1):
        f, item = frames.get(image), f"frame/DYN-{image:02d}/{site}"
        if f is None or len(f.get("vp", [])) != 16 or len(f.get("origin", [])) != 3 or site not in regions:
            out.append(("UNOBSERVED", item, "缺这一帧、缺 vp 或 origin，或日志里没有这个区域"))
            continue
        state, share, box = project(f["vp"], f["origin"], regions[site])
        text = f"{state}，占画面 {share * 100:.2f}%"
        if box and size:
            px = [((box[0][0] + 1) / 2 * size[0], (1 - (box[1][1] + 1) / 2) * size[1]),
                  ((box[1][0] + 1) / 2 * size[0], (1 - (box[0][1] + 1) / 2) * size[1])]
            text += f"，像素框 {px[0][0]:.0f},{px[0][1]:.0f} – {px[1][0]:.0f},{px[1][1]:.0f}"
        out.append(("VERIFIED" if share > 0 else "FAIL", item, text))
        seen = ((shots.get(image) or {}).get("in_frustum") or {}).get("main", {}).get(site)
        if seen and share > 0 and seen[1] > 0 and seen[0] == 0:
            out.append(("FAIL", item, f"盒子投在画面里，但采集模块数到的入镜面数是 0/{seen[1]}：视锥平面的坐标约定与 vp 不一致"))
        for other, g in regions.items():
            if other != site:
                s2, share2, _ = project(f["vp"], f["origin"], g)
                out.append(("INFO", f"frame/DYN-{image:02d}/{other}", f"{s2}，占画面 {share2 * 100:.2f}%"))
    return out


def render(results):
    for status, item, text in results:
        print(status, item, text)
    fail = sum(r[0] == "FAIL" for r in results)
    missing = sum(r[0] == "UNOBSERVED" for r in results)
    print(f"frame222 verified={sum(r[0] == 'VERIFIED' for r in results)} unobserved={missing} fail={fail}")
    return 1 if fail else 2 if missing else 0


def self_test():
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
        return [sum(proj[c * 4 + r] * view[col * 4 + c] for c in range(4)) for col in range(4) for r in range(4)]

    box = lambda x: {"lo": [x - 10, 0, -10], "hi": [x + 10, 30, 10]}
    regions = [dict(box(0), name="old"), dict(box(60), name="near"), dict(box(400), name="far")]
    origin = [5.0, 2.0, 7.0]
    centre = {"old": [0, 15, 0], "near": [60, 15, 0], "far": [400, 15, 0]}
    frames = []
    for image, site in enumerate(SITES, 1):
        t = [c - o for c, o in zip(centre[site], origin)]
        e = [t[0], t[1] + 20, t[2] + (90 if image % 2 else -90)]
        frames.append({"serial": image, "origin": origin, "vp": look(e, t)})
    shot = lambda i, seen: PREFIX + json.dumps({"kind": "shot", "image": i, "in_frustum": {"main": {SITES[i - 1]: [seen, 9]}}})
    log = PREFIX + json.dumps({"kind": "start", "regions": regions}) + "\n" + "\n".join(shot(i, 9) for i in range(1, 7))
    good = check({"frames": frames}, log, (2853, 2007))
    assert [r[0] for r in good if r[0] != "INFO"] == ["VERIFIED"] * 6, good
    assert all("inside" in r[2] for r in good if r[0] == "VERIFIED"), good
    # 相机背对旧址、缺一帧、视锥约定不一致，三种情况分别是 FAIL、UNOBSERVED、FAIL。
    away = [dict(f) for f in frames]
    t = [c - o for c, o in zip(centre["old"], origin)]
    away[0]["vp"] = look([t[0], t[1], t[2] + 90], [t[0], t[1], t[2] + 500])
    bad = check({"frames": away[:5]}, log.replace(shot(2, 9), shot(2, 0)))
    status = {r[1]: r[0] for r in bad if r[0] != "INFO"}
    assert status["frame/DYN-01/old"] == "FAIL" and status["frame/DYN-06/far"] == "UNOBSERVED", status
    assert any(r[0] == "FAIL" and "坐标约定" in r[2] and "DYN-02" in r[1] for r in bad), bad
    assert render(bad) == 1 and render(good) == 0
    print("self-test ok")


def main(argv):
    if argv[1:] == ["--self-test"]:
        return self_test()
    if len(argv) not in (3, 5):
        raise SystemExit(__doc__)
    with open(argv[1], encoding="utf-8") as f:
        meta = json.load(f)
    with open(argv[2], encoding="utf-8", errors="replace") as f:
        log = f.read()
    sys.exit(render(check(meta, log, (int(argv[3]), int(argv[4])) if len(argv) == 5 else None)))


if __name__ == "__main__":
    main(sys.argv)
