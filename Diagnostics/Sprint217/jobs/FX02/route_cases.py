"""Synthetic receivers on survey and Nora chase sightlines. No camera captures."""
from math import atan2, radians, sin, cos
from collections import Counter
from ast import literal_eval


def sightlines(q):
    survey = (q / "route.rs").read_text()
    for field in ("2910., 580., -1170. - 184. * t", "2930., 195., -340. - 183. * t",
                  "2670., 263., -2530. - 185. * t", "1850., 690., 1390. - dist",
                  "200. * t + 10. * a * a", "Vec3::Z * 36."):
        assert field in survey
    yield "27", 2.5, (2910., 580., -1170. - 184.*2.5), radians(-8), radians(22), 36.
    yield "20", 2., (2930., 195., -340. - 183.*2.), radians(3), radians(19), 36.
    yield "21", 3.6, (2670., 263., -2530. - 185.*3.6), radians(-19), radians(15), 36.
    for t in [7.85] + [i/30. for i in range(234, 274)]:
        distance = 200.*t + 10.*(t-1.)**2
        yield "28", t, (1850., 690., 1390.-distance), radians(4), radians(16), 36.
    nora = (q / "route/nora.rs").read_text()
    knots = literal_eval(nora.split("const PATH: [Knot; 8] = ")[1].split(";")[0])
    pans = literal_eval(nora.split("let pan = ")[1].split(";")[0])
    assert "Vec3::Z * 30.5" in nora
    for label, i in zip(("Nora-01", "Nora-02", "Nora-03", "Nora-04", "E085"), (1, 2, 4, 5, 6)):
        t, origin, v, _, _, pitch = knots[i]
        yaw = atan2(v[0], -v[2]) + radians(pans[i])
        yield label, t, origin, yaw, radians(pitch), 30.5


def cases(q, tri, suns, f32, brute_force, projected, raster, covers):
    # Shift a single slim real face on to each constructed ray. Perturb the
    # new receiver vertically to force misses. These are isolated scenes.
    center = tuple(sum(axis)/3. for axis in zip(*tri))
    summary = {}
    for tag, d in suns.items():
        totals = Counter()
        positions = []
        for label, t, origin, yaw, pitch, distance in sightlines(q):
            r = sin(yaw)*cos(pitch), -sin(pitch), -cos(yaw)*cos(pitch)
            along = (origin[1]-25.)/sin(pitch) if pitch > 0. else 600.
            assert 0 < distance + along < 3250.
            p = tuple(f32(a + along*b) for a, b in zip(origin, r))
            c = Counter()
            for depth in (.581, 31.999, 32., 32.001, 64., 965.95, 966.05, 1100., 1149.95):
                shift = tuple(x + s*depth + (.12 if i == 1 else 0.) - y
                              for i, (x, s, y) in enumerate(zip(p, d, center)))
                test = tuple(tuple(f32(x+delta) for x, delta in zip(v, shift)) for v in tri)
                a, b = projected(raster([test]), d)
                oracle = brute_force([test], d)
                for h in (0., 9., 21., 45.):
                    pt = (p[0], f32(p[1]+h), p[2])
                    hit = oracle(pt) is not None
                    keep_a, keep_b = covers(a, pt), covers(b, pt)
                    assert not keep_b or keep_a
                    assert not hit or keep_b
                    c["queries"] += 1
                    c["hit"] += hit
                    c["new_skip"] += keep_a and not keep_b
                    c["new_false_skip"] += keep_a and not keep_b and hit
            assert c["hit"] > 0
            totals.update(c)
            positions.append({"point": label, "t": t, "receiver": p, **c})
        print(tag, "translated E074", len(positions), "sightlines", dict(totals))
        summary[tag] = positions
    return summary
