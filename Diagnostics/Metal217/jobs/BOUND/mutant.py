"""Mutation check: weaken margins / skip the slab and confirm mirror.py detects false skips."""
import sys, importlib.util
spec = importlib.util.spec_from_file_location("mirror", sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
F = m.F
def run(name, patch):
    importlib.reload  # noqa
    saved = {k: getattr(m, k) for k in patch}
    for k, v in patch.items(): setattr(m, k, v)
    rng = m.Rng(3); P = m.city(rng); t = m.wrap(m.table(P)); T = m.np.asarray(P, m.np.float64).reshape(-1, 3, 3)
    found = None
    for i in range(1500):
        kind = i % 3
        o, d, cap = m.facade_ray(P, rng) if kind == 0 else (m.aimed_ray(P, rng) if kind == 1 else m.random_ray(i, rng))
        o = [float(F(x)) for x in o]; d = [float(F(x)) for x in d]; cap = float(F(cap))
        if m.city_empty(t, o, d, cap) and m.may_hit(T, o, d, cap): found = i; break
    for k, v in saved.items(): setattr(m, k, v)
    print(name, "first false skip at ray", found)
run("neg_margins", {"CPU_MARGIN": -0.08, "M_ABS": F(-0.08)})
run("no_pad", {"PAD": 0.0, "G_FRACTION": F(0.0)})
orig = m.overlap
run("y_only_slab_off", {"overlap": lambda va, vb, lo, hi, mm: (orig(va, vb, lo, hi, mm) if lo < 1e30 and hi > -1e30 and abs(hi - lo) > 0 else False)})
