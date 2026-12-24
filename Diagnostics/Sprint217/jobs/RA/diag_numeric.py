"""反例复现（b1 = out/b1 生成物，竖梃节距为字面量时 spirv-opt 折成乘倒数）。定位 FP32 仿真差异来源：分别关闭 gloss（nds）与以 fma 版 dot 重算原式。"""
import sys; sys.path.insert(0, '/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/RA')
import numpy as np, selftest as st
F = np.float32
for label, fmadot, force_nds in (('baseline', False, None), ('nds_on(gloss=0)', False, True), ('fma_dot', True, None), ('fma_dot+nds', True, True)):
    if fmadot:
        st.dot = lambda a, b: st.fma(a.z, b.z, st.fma(a.x, b.x, F(a.y * b.y)))
    gen_tail, _ = st.translate_generated('/Volumes/SkyArcStorage/Diagnostics/Sprint217/jobs/RA/out/b1/fglass_probe.macos.metal')
    rng = np.random.default_rng(217); worst = (0, None); diff = 0
    for i in range(2000):
        def unit():
            v = rng.normal(size=3); v /= np.linalg.norm(v); return st.V(v.astype(np.float32))
        eye, n, sun = unit(), unit(), unit()
        dn = F(st.dot(eye, n)); ray = st.V((eye.v - F(2.0) * dn * n.v).astype(np.float32))
        p = st.V(rng.uniform(-4000, 4000, 3).astype(np.float32)); p.v[1] = F(rng.uniform(0, 600))
        if i % 7 == 0: p.v[0] = F(np.round(p.v[0] / 2.55) * 2.55 + rng.normal() * 0.02)
        tint = st.V(rng.uniform(0, 0.2, 3).astype(np.float32))
        a = [eye, n, ray, p, tint, F(rng.uniform(0, 1.5)), F(10 ** rng.uniform(-3, 1)), bool(i % 3 == 0), F(rng.uniform(0, 1.2)),
             st.V(rng.uniform(0, 2, 3).astype(np.float32)), bool(i % 11 == 0), sun, F(rng.uniform(0, 1)), F(rng.choice([0.0, 1.0])),
             F(rng.uniform(0, 1)), st.V(rng.uniform(0, 1.2, 3).astype(np.float32)), sun, F(rng.uniform(0, 1)), F(rng.uniform(0, 1))]
        if force_nds is not None: a[10] = force_nds
        d = float(np.abs(st.original_tail(*a).v.astype(np.float64) - gen_tail(*a).v).max())
        diff += d > 0
        if d > worst[0]: worst = (d, dict(framed=a[7], fp=float(a[6]), nds=a[10]))
    print(label, 'differing', diff, '/2000 max_abs', worst)
