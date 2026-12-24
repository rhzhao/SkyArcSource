"""Read-only 127 comparison stage. See README150.md for the offline environment."""
import csv
import json
import math
from pathlib import Path
import struct
from zipfile import ZipFile
import zlib

import numpy as np
from shapely.geometry import box

from mesh import Mesh
from terrain import ROOT, G, P

OUT = Path('/tmp/r150/reference')
DECK = 22.
# Fixed order within each row. Camera tuples are horizontal range, eye height
# above deck, heading and pitch. Heading zero faces -Z in draw_map.
ROWS = [
    (-3400, ['tower-0.28', 'tower-1.16', 'tower-6.50', 'tower-3.31'],
     [(110, 69, 22, -16), (41, 5, 33, 7), (85, 62, 208, -16), (31, 138, 45, -75)]),
    (-3270, ['bay-gable.52', 'bay-flat.58', 'strand-0.66', 'strand-1.56'],
     [(32, 16, 22, -16), (19, 3, 33, 7), (28, 14, 208, -16), (10, 42, 45, -75)]),
    (-3135, ['anchor-industry.0', 'venue-Lagoon hotel.0', 'tower-8.22', 'tower-9.3'],
     [(100, 44, 22, -16), (81, 6, 33, 7), (98, 44, 208, -16), (32, 142, 45, -75)]),
]
NAMES = {name for _, names, _ in ROWS for name in names}


def shells(data, ids):
    raw = zlib.decompress(data)
    _, _, _, count, nv, ni = struct.unpack_from('<6I', raw)
    off = 24 + nv * 28 + ni * 4
    batches = []
    for _ in range(count):
        v, i, n = struct.unpack_from('<3I', raw, off)
        off += 12
        points = np.frombuffer(raw, '<f4', 3*v, off).reshape(-1, 3)
        off += 12*v
        indices = np.frombuffer(raw, '<u4', i, off).reshape(-1, 3)
        off += 4*i
        batches.append((points, indices, off, n))
        off += 52*n
    assert off == len(raw)
    for key in sorted(ids):
        points, indices, start, n = batches[key >> 20]
        j = key & 0xfffff
        assert j < n
        off = start + 52*j
        pose = np.frombuffer(raw, '<f4', 12, off)
        xyz = points @ pose[:9].reshape(3, 3) + pose[9:]
        yield xyz[indices], raw[off+48:off+52]


def facades(data, groups):
    assert data[:8] == b'SKAHD001'
    raw = zlib.decompress(data[20:])
    off = block = 0
    for group, entries in groups.items():
        if group.startswith('house-'):
            continue  # studio_kit.py replaces this entire series
        for ordinal, base, added, panes, hero in entries:
            name = f'{group}.{ordinal}'
            v, i, h, b, p = struct.unpack_from('<5I', raw, off)
            assert (i, h, b, p) == (3*added, hero, base, panes), name
            off += 20
            if name in NAMES:
                points = np.ndarray((v, 3), '<f4', raw, off, (16, 4))
                colors = np.ndarray((v, 4), 'u1', raw, off+12, (16, 1))
                idx = np.frombuffer(raw, '<u4', i, off+16*v).reshape(-1, 3)
                assert np.all(colors[idx] == colors[idx[:, :1]])
                paint = colors[idx[:, 0]].copy()
                assert np.count_nonzero(paint[:, 3] == 32) == panes*2
                if hero:
                    paint[paint[:, 3] == 32, 3] = 37
                # facades.rs uses exponent 2.2, append_city uses 2.
                paint[:, :3] = np.rint(255*(paint[:, :3]/255.)**1.1)
                yield name, (block, base, panes, points[idx], paint)
            off += v*16 + i*4
            block += 1
    assert off == len(raw) and block == struct.unpack_from('<I', data, 16)[0]


def load():
    with ZipFile(ROOT/'maps/01-SkyArc-127.zip') as archive:
        def asset(name):
            return archive.read('graphics/assets/'+name)
        info = json.loads(asset('facades.json'))
        district = asset('district-runtime.bin')
        owners = {k: set(map(int, v.split())) for k, v in
                  csv.reader(asset('day-sites.csv').decode().splitlines())}
        sites = list(csv.reader(archive.read('catalog/sites127.csv').decode().splitlines()))
        bounds = {r[1]: np.array(r[2:], float).reshape(2, 3) for r in sites[1:]}
        profiles = dict(facades(asset('facades-runtime.bin'), info['groups']))
    for group, entries in info['subsets'].items():
        for j, _, parent, i, _ in entries:
            name = f'{parent}.{i}'
            if name in NAMES:
                child = f'{group}.{j}'
                owners[name].update(owners[child])
                bounds[name] = np.stack([np.minimum(bounds[name][0], bounds[child][0]),
                                         np.maximum(bounds[name][1], bounds[child][1])])
    for name in sorted(NAMES):
        block, base, panes, tris, paint = profiles[name]
        parts = list(shells(district, owners[name]))
        body = np.concatenate([t for t, _ in parts])
        actual = np.stack([body.min((0, 1)), body.max((0, 1))])
        assert np.max(abs(actual - bounds[name])) < .006, (name, actual, bounds[name])
        assert len(body) == base - {'venue-Lagoon hotel.0': 36, 'tower-1.16': 24}.get(name, 12)
        assert (tris >= actual[0]-2).all() and (tris <= actual[1]+2).all()
        yield name, (block, base, panes, tris, paint, parts, actual)


def main():
    models = dict(load())
    mesh = Mesh(None)
    views, stages = [], []
    notes = [
        '# Build 127 湖面隔离样本',
        '',
        '来源为 maps/01-SkyArc-127.zip。按 graphics/assets/day-sites.csv 的批次与实例号变换 district-runtime.bin 原壳，'
        '依 facades.json 顺序跳过 house-*，逐块核实 facades-runtime.bin 的原面数、增面数、窗格与地标位。'
        '壳包围盒对 catalog/sites127.csv 误差小于 6 mm。原点取壳水平包围盒中心和壳底。保留朝向和尺寸，只平移。',
        '',
        '按高度与占地分组。01–16 为普通塔楼，17–32 为小型普通楼，33–48 比较工业、酒店和普通中层。'
        '组内四机位依次为低空、近侧、反向、屋顶。水平距离相对原点，高度相对台面。'
        '沿用 review150 的 22°、33°、208°、45° 方位。未逐栋对准正门。'
        'atlas_review 默认日间、1024×640、垂直视场 60°。请结合 pairs.csv 和各组同号原图，核对灯光及邻楼遮挡。',
        '',
        '|镜号|旧档 ID|立面块（从零）|原点 XYZ|台面 XYZ|壳宽×高×深 m|目录原面 / 提取壳面 / 立面三角面|实体窗格|',
        '|---|---|---|---|---|---|---|---|',
    ]
    cameras = ['|镜号|旧档 ID|水平距 / 相对高 m|相机 XYZ|方位 / 俯仰 °|',
               '|---|---|---|---|---|']
    lake = G(P['lake'])
    for z, names, shots in ROWS:
        for x, name in zip((2264, 2396, 2530, 2660), names):
            block, base, panes, tris, paint, parts, bounds = models[name]
            origin = bounds.mean(axis=0, dtype=float)
            origin[1] = bounds[0, 1]
            delta = np.array([x, DECK, z]) - origin
            w, h, d = bounds[1] - bounds[0]
            u, v = w/2 + 4, d/2 + 4
            stage = box(x-u, z-v, x+u, z+v)
            assert lake.contains(stage) and box(2200, -3470, 2720, -3070).covers(stage)
            assert all(stage.disjoint(other) for other in stages)
            stages.append(stage)
            mesh.box(x, z, 18., 2*u, 2*v, DECK-18., '98958e')
            start = mesh.faces
            for body, rgba in parts:
                assert not 24 <= rgba[3] <= 27
                for tri in body + delta:
                    mesh.face(tri, rgba[:3].hex(), rgba[3])
            shell_count = mesh.faces - start
            for tri, rgba in zip(tris + delta, paint):
                assert not 24 <= rgba[3] <= 27
                mesh.face(tri, rgba[:3].tobytes().hex(), int(rgba[3]))
            first = len(views)+1
            for distance, height, yaw, pitch in shots:
                angle = math.radians(yaw)
                pos = (x-distance*math.sin(angle), DECK+height, z+distance*math.cos(angle))
                xyz = ' '.join(f'{c:.3f}' for c in pos)
                number = len(views)+1
                views.append(f'{number:02} {xyz} {yaw} {pitch}')
                cameras.append(f'|{number:02}|{name}|{distance} / {height}|{xyz}|{yaw} / {pitch}|')
            src = ' '.join(f'{c:.3f}' for c in origin)
            notes.append(f'|{first:02}–{len(views):02}|{name}|{block}|{src}|{x} {DECK:g} {z}|'
                         f'{w:.2f}×{h:.2f}×{d:.2f}|{base} / {shell_count} / {len(tris)}|{panes}|')
    notes += [
        '', '## 边界与缺口', '',
        '- 酒店按 subsets 合并 detail-guesthouse.1、.2、.3，包含全部对应立面。'
        'day-sites 不收铺地、水、灯标、车流和树等。酒店比原目录少 36 面，tower-1.16 少 24 面，其余各少 12 面，未猜补。',
        '- 仅新建灰色展示台。未恢复原街道、接路、碰撞代理、旧版动态补件、防撞灯及夜景。'
        '样本 ID 不证明用途、年代或当时实际可见状态。未抽取由独立住宅包替换的 house-*。',
        '- 原壳保留材质码和 RGB。立面按旧 2.2 与新 2.0 指数换算并舍入至 8 位。'
        '每格核对两片玻璃三角形，酒店玻璃按地标规则 32 转 37。普通楼的小数反光标记无法写入整数字段。'
        '所有面使用 LOD 0。世界坐标变化也会影响程序材质。',
        '', '## 机位', '', *cameras,
    ]
    packed = mesh.packed()
    raw = zlib.decompress(packed)
    assert struct.unpack_from('<8s3I', raw) == (b'KOVIK005', mesh.faces, mesh.vertices, mesh.indices)
    assert raw[20:-12] == mesh.records and raw[-12:] == bytes(12)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/'127.z').write_bytes(packed)
    (OUT/'views.txt').write_text('\n'.join(views)+'\n')
    (OUT/'README.md').write_text('\n'.join(notes)+'\n')
    print(len(models), 'models', len(views), 'views', mesh.indices//3, 'triangles',
          sum(model[2] for model in models.values()), 'panes')


if __name__ == '__main__':
    main()
