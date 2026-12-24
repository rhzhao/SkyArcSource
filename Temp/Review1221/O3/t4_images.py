"""O3 第四步：403 组图按新画质门槛重判。
输入 DuoGPU231/evidence/photo-index.csv、photo-differences.csv 与 originals/*.png（只读）。
每组重算：差点数、峰值、>=8/16/32 级点数、最大连通块（>=8 级、八邻域）、以及模拟人眼模糊后的 CIELAB 色差峰值与超 1 / 2.3 的面积。
内部分辨率 1536 图按 0.6 px、输出分辨率 2853 图按 1.1 px 高斯核（约 30 cm 观看距离、460 ppi，1 弧分约 1.6 个输出像素）。"""
import csv, sys
import numpy as np
from PIL import Image
from concurrent.futures import ProcessPoolExecutor
E = '/Volumes/SkyArcStorage/Deliveries/DuoGPU231/'
P = '/Volumes/SkyArcStorage/Temp/Review1221/O3/'
rd = lambda f: list(csv.DictReader(open(f, encoding='utf-8-sig')))
idx = rd(E + 'evidence/photo-index.csv'); dif = {r['id']: r for r in rd(E + 'evidence/photo-differences.csv')}


def lin(a):
    a = a / 255.0
    return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)


def blur(a, s):
    r = max(1, int(np.ceil(3 * s))); x = np.arange(-r, r + 1); k = np.exp(-x * x / (2 * s * s)); k /= k.sum()
    for ax in (0, 1):
        pad = [(0, 0)] * 3; pad[ax] = (r, r)
        b = np.pad(a, pad, mode='edge'); o = np.zeros_like(a)
        for i, w in enumerate(k):
            sl = [slice(None)] * 3; sl[ax] = slice(i, i + a.shape[ax]); o += w * b[tuple(sl)]
        a = o
    return a


M = np.array([[.4124564, .3575761, .1804375], [.2126729, .7151522, .0721750], [.0193339, .1191920, .9503041]]) / np.array([[.95047], [1.0], [1.08883]])


def lab(a):
    x = a @ M.T; f = np.where(x > .008856, np.cbrt(np.maximum(x, 0)), 7.787 * x + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def comp(mask):
    """最大八邻域连通块"""
    pts = set(map(tuple, np.argwhere(mask))); best = 0
    if len(pts) > 200000: return -1
    while pts:
        st = [pts.pop()]; n = 0
        while st:
            y, x = st.pop(); n += 1
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    q = (y + dy, x + dx)
                    if q in pts: pts.remove(q); st.append(q)
        best = max(best, n)
    return best


def work(r):
    i = r['id']; d = dif[i]
    L, R = [np.asarray(Image.open(E + r[k]).convert('RGB'), dtype=np.int16) for k in ('L_png', 'R_png')]
    D = np.abs(L - R).max(-1); n = int((D > 0).sum())
    out = dict(id=i, source=r['source'], kind=r['kind'], platform=r['platform'], period=r['period'], shot=r['shot'], layer=r['layer'], L=r['L'], R=r['R'], first=d['first_equivalent_pair'], width=L.shape[1], px=D.size, changed=n, peak=int(D.max()), ge4=int((D >= 4).sum()), ge8=int((D >= 8).sum()), ge16=int((D >= 16).sum()), ge32=int((D >= 32).sum()), match_table=(n == int(d['changed']) and int(D.max()) == int(d['peak'])))
    if n:
        ys, xs = np.nonzero(D); m = 12
        y0, y1, x0, x1 = max(0, ys.min() - m), ys.max() + m + 1, max(0, xs.min() - m), xs.max() + m + 1
        s = 1.1 if L.shape[1] > 2000 else .6
        a, b = [lab(blur(lin(v[y0:y1, x0:x1].astype(float)), s)) for v in (L, R)]
        dE = np.sqrt(((a - b) ** 2).sum(-1))
        out.update(dE_max=round(float(dE.max()), 3), dE_gt1=int((dE > 1).sum()), dE_gt23=int((dE > 2.3).sum()), comp8=comp(D >= 8), mean_signed=round(float((R - L).mean()), 6), mse=float(((L - R).astype(float) ** 2).mean()))
        out['psnr'] = round(10 * np.log10(255 ** 2 / out['mse']), 1)
    else:
        out.update(dE_max=0, dE_gt1=0, dE_gt23=0, comp8=0, mean_signed=0, mse=0, psnr='inf')
    return out


if __name__ == '__main__':
    with ProcessPoolExecutor(6) as ex: res = list(ex.map(work, idx, chunksize=8))
    with open(P + 'images.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, res[0].keys()); w.writeheader(); w.writerows(res)
    print(len(res), '组；与 photo-differences.csv 的差点数和峰值一致：', sum(r['match_table'] for r in res), '；有差异', sum(r['changed'] > 0 for r in res))
