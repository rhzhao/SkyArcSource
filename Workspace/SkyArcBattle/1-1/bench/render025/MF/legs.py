#!/usr/bin/env python3
"""MF · render025 · 14 个机位各自能看到多少 Kovik 窗格立面（P 的输入面）。

只读 D/frozen。移植 graphics/src/apple/route.rs 的 at()/Pose::camera 与
graphics/src/world/kovik.rs append_city 的 KOVIK005 面表，CPU 逐面投影。
给出的是**无遮挡、无裁剪修正的上界**：质心在视锥内、朝向相机的面的投影面积之和，
除以 1536×1081。它只回答"该机位有没有、哪类、大致多少"，不是像素计数。
用法: python3 -B legs.py [--frozen D/frozen] [--out DIR]
"""
import argparse, json, math, pathlib, re, struct, zlib

D = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/Materials211")
W, H, FOV = 1536.0, 1081.0, math.radians(43.0)
TAU = math.tau


def smooth(t):
    u = min(max(t, 0.0), 1.0)
    return u * u * (3 - 2 * u), 6 * u * (1 - u)


def legs(frozen):
    src = (frozen / "graphics/src/apple/route.rs").read_text()
    rows = re.findall(r'leg\("([^"]+)", ([\d.]+), ([\d.]+), (true|false)\)', src)
    assert len(rows) == 14, len(rows)
    # 逐条核对被移植的常量仍在源码里，漂移即报错。
    for needle in ["1700. + 1000. * east", "15. + 165. * rise + 435. * pull - 275. * down", "3300. - 214. * u",
                   "Vec3::new(2930., 195., -340. - 183. * t)", "Vec3::new(2670., 263., -2530. - 185. * t)",
                   "Vec3::new(2310., 212., 6730. - 175. * t)", "Vec3::new(6620., 2620., -5040. - 246. * t)",
                   "Vec3::new(-8110. + 165. * t, 816., 4410.)", "Vec3::new(460. - 205. * t, 1270., -5250.)",
                   "Vec3::new(3300. - 168. * t, 910., -680.)", "Vec3::new(2910., 580., -1170. - 184. * t)",
                   "Vec3::new(1850., 690., 1390. - dist)", "let eye = rot * Vec3::Z * 36.;",
                   "perspective_infinite_reverse_rh(43f32.to_radians(), aspect, 0.55)"]:
        assert needle in src, f"route.rs 漂移: {needle}"
    return [(n, float(s), float(p), c == "true") for n, s, p, c in rows]


def at(leg, t, L):
    """返回 (p, v, yaw_deg, pitch_deg)。与 route.rs::at 同式。"""
    if leg <= 4:
        u = t + sum(l[1] for l in L[:leg])
        rise, dr = smooth((u - 9) / 6)
        pull, dp = smooth((u - 17) / 7)
        east, de = smooth((u - 16) / 13)
        down, dd = smooth((u - 26) / 10)
        p = (1700 + 1000 * east, 15 + 165 * rise + 435 * pull - 275 * down, 3300 - 214 * u)
        v = (1000 * de / 13, 165 * dr / 6 + 435 * dp / 7 - 275 * dd / 10, -214.0)
        yo, pitch = -10 * east, 10 + 9 * pull
    else:
        table = {
            5: ((2930, 195, -340 - 183 * t), (0, 0, -183), 3, 19),
            6: ((2670, 263, -2530 - 185 * t), (0, 0, -185), -19, 15),
            7: ((2310, 212, 6730 - 175 * t), (0, 0, -175), 3, 27),
            8: ((6620, 2620, -5040 - 246 * t), (0, 0, -246), -10, 22),
            9: ((-8110 + 165 * t, 816, 4410), (165, 0, 0), -6, 12),
            10: ((460 - 205 * t, 1270, -5250), (-205, 0, 0), 36, 23),
            11: ((3300 - 168 * t, 910, -680), (-168, 0, 0), 49, 24),
            12: ((2910, 580, -1170 - 184 * t), (0, 0, -184), -8, 22),
        }
        if leg == 13:
            a = min(max(t - 1, 0), 10)
            dist = 200 * t + 10 * a * a + 200 * max(t - 11, 0)
            p, v, yo, pitch = (1850, 690, 1390 - dist), (0, 0, -(200 + 20 * a)), 4, 16
        else:
            p, v, yo, pitch = table[leg]
    heading = math.atan2(v[0], -v[2])
    return p, v, math.degrees(heading) + yo, pitch


def camera(p, yaw, pitch):
    """世界系相机位置与正交基 (right, up, fwd)。eye = Ry(-yaw)·Rx(-pitch)·Z·36，看向机体。"""
    y, q = math.radians(yaw), math.radians(pitch)
    e = (-math.sin(y) * math.cos(q) * 36, math.sin(q) * 36, math.cos(y) * math.cos(q) * 36)
    f = tuple(-c / 36 for c in e)
    r = (f[2] * 0 - f[1] * 0, 0, 0)
    # right = normalize(f × Y)
    r = (-f[2], 0.0, f[0])
    n = math.hypot(r[0], r[2])
    r = (r[0] / n, 0.0, r[2] / n)
    u = (r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0])
    return (p[0] + e[0], p[1] + e[1], p[2] + e[2]), r, u, f


def faces(frozen):
    """生成 (k, detail, [points])。格式见 kovik.rs append_city。"""
    raw = zlib.decompressobj().decompress((frozen / "maps/02-Kovik-v5/city.z").read_bytes())
    assert raw[:8] == b"KOVIK005", raw[:8]
    nf, nv, ni = struct.unpack_from("<3I", raw, 8)
    o, cv = 20, 0
    for _ in range(nf):
        n, detail, k = raw[o], raw[o + 1], raw[o + 2]
        assert 3 <= n <= 4 and detail <= 3
        pts = struct.unpack_from(f"<{3 * n}f", raw, o + 6)
        o += 6 + 12 * n + (12 if 24 <= k <= 27 else 0)
        cv += n
        yield k, detail, pts
    assert cv == nv, (cv, nv)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frozen", type=pathlib.Path, default=D / "frozen")
    ap.add_argument("--out", type=pathlib.Path, default=D / "jobs/MF/out")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    L = legs(a.frozen)
    cams = []
    for i, (name, _, photo, city) in enumerate(L):
        p, v, yaw, pitch = at(i, photo, L)
        cams.append((p, yaw, pitch) + camera(p, yaw, pitch))
    ty = math.tan(FOV / 2)
    tx = ty * W / H
    focal = H / (2 * ty)                                   # 像素 / (米/米)
    KS = list(range(54, 61))
    acc = [{k: [0, 0.0, 0.0, 0.0, 1e9] for k in KS} for _ in L]   # 面数, 像素², 细节像素², 墙面像素², 最近距离
    total = {k: 0 for k in KS}
    for k, detail, pts in faces(a.frozen):
        if k not in total:
            continue
        total[k] += 1
        n = len(pts) // 3
        A, B, C = pts[0:3], pts[3:6], pts[6:9]
        ab = (B[0] - A[0], B[1] - A[1], B[2] - A[2])
        ac = (C[0] - A[0], C[1] - A[1], C[2] - A[2])
        nx, ny, nz = ab[1] * ac[2] - ab[2] * ac[1], ab[2] * ac[0] - ab[0] * ac[2], ab[0] * ac[1] - ab[1] * ac[0]
        area = math.sqrt(nx * nx + ny * ny + nz * nz) * (0.5 if n == 3 else 1.0)
        if area == 0:
            continue
        s = (0.5 if n == 3 else 1.0) / area
        nx, ny, nz = nx * s, ny * s, nz * s
        cx = sum(pts[0::3]) / n
        cy = sum(pts[1::3]) / n
        cz = sum(pts[2::3]) / n
        for i, (p, yaw, pitch, eye, r, u, f) in enumerate(cams):
            dx, dy, dz = cx - eye[0], cy - eye[1], cz - eye[2]
            z = dx * f[0] + dy * f[1] + dz * f[2]
            if z <= 0.55:
                continue
            if abs(dx * r[0] + dz * r[2]) > tx * z or abs(dx * u[0] + dy * u[1] + dz * u[2]) > ty * z:
                continue
            d = math.sqrt(dx * dx + dy * dy + dz * dz)
            cosv = -(nx * dx + ny * dy + nz * dz) / d
            if cosv <= 0:                                   # 背向相机
                continue
            px = area * cosv * focal * focal / (z * z)
            row = acc[i][k]
            row[0] += 1
            row[1] += px
            if d / focal < 0.49:                            # kovik_surface blur 起点, 米/像素
                row[2] += px
            if abs(ny) < 0.67:                              # night_scene 的墙面条件
                row[3] += px
            row[4] = min(row[4], d)
    out, md = [], ["# MF · 各机位 Kovik 窗格立面上界（无遮挡）\n",
                   "k=54–58 白天/黄昏/暮光经 kovik_surface 调 kovik_pane；k=59 走 facade_glass、k=60 走屋面分支，二者不调 kovik_pane。"
                   "夜间 k=54–59 且 |n.y|<0.67 的墙面经 night_scene→kovik_rooms→kovik_pane。\n",
                   f"全图面数: " + " ".join(f"k{k}={total[k]}" for k in KS) + "\n",
                   "| 机位 | 名称 | 图号 白/昏/暮/夜 | 相机 xyz | k54–58 面数 | k54–58 占屏上界 | 其中 <0.49 m/px | 夜间墙面 k54–59 占屏上界 | k59 | k60 | 最近距离 m |",
                   "|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, (name, _, photo, city) in enumerate(L):
        A = acc[i]
        day = sum(A[k][1] for k in range(54, 59)) / (W * H)
        fine = sum(A[k][2] for k in range(54, 59)) / (W * H)
        night = sum(A[k][3] for k in range(54, 60)) / (W * H)
        cnt = sum(A[k][0] for k in range(54, 59))
        near = min(A[k][4] for k in KS)
        eye = cams[i][3]
        rec = {"leg": i + 1, "name": name, "figures": [p * 14 + i + 1 for p in range(4)], "eye": [round(c, 1) for c in eye],
               "faces_54_58": cnt, "screen_54_58": round(day, 4), "screen_fine": round(fine, 4), "screen_night_walls": round(night, 4),
               "screen_59": round(A[59][1] / (W * H), 4), "screen_60": round(A[60][1] / (W * H), 4),
               "nearest_m": None if near > 1e8 else round(near, 1), "by_k": {k: [A[k][0], round(A[k][1] / (W * H), 4)] for k in KS}}
        out.append(rec)
        md.append(f"| {i + 1:02d} | {name} | {'/'.join('%02d' % f for f in rec['figures'])} | {rec['eye'][0]:.0f},{rec['eye'][1]:.0f},{rec['eye'][2]:.0f} | {cnt} | "
                  f"{day:.1%} | {fine:.1%} | {night:.1%} | {rec['screen_59']:.1%} | {rec['screen_60']:.1%} | {rec['nearest_m'] or '—'} |")
    (a.out / "legs.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    (a.out / "legs.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
