import math, struct

def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]

def f32_div(a, b):
    # Python float is IEEE-754 binary64; for exact binary32 division use ctypes or decimal/round-to-even check
    import ctypes
    lib = ctypes.CDLL(None)
    return f32(a / b)

C105 = f32(1.05)
print("1.05f32 exact:", C105.hex(), C105)

for g0 in [float('inf'), 1530.0, 1e-37, 1e-43, 1e-44, struct.unpack('<f', struct.pack('<I', 1))[0], 0.0]:
    g = g0
    for _ in range(48):
        g = f32(g / C105)
    ratio = (g0 / g) if (g != 0.0 and not (math.isinf(g0) and math.isinf(g))) else float('nan')
    print(f"g0={g0!r:>14} -> after 48 steps: {g!r:>14}, g0/g = {ratio!r}")

# Simulate Governor + Fit
class Governor:
    def __init__(self, target, rng=(0.5, 2.0)):
        self.target = target
        self.range = rng
        self.tolerance = min(max(1.0, rng[0]), rng[1])
        self.ease = 1.0
        self.above = False
        self.calm = 0
        self.held = 0.0

    def update(self, triangles):
        off = math.log(max(1, triangles) / self.target)
        if abs(off) > 0.03 and (off > 0.0) != self.above:
            self.above = off > 0.0
            self.ease *= 0.5
            self.calm = 0
        self.calm += 1
        if self.ease >= 0.05:
            if self.calm > 60:
                self.ease = 1.0
        elif self.calm <= 4:
            self.held = off
        elif abs(off - self.held) > 0.05:
            self.ease, self.calm = 1.0, 0
        elif abs(off) > 0.1 and self.calm > 300:
            self.ease, self.calm = 0.25, 0
        step = 0.0 if (abs(off) < 0.03 or self.ease < 0.05) else max(-0.02, min(0.02, off * 0.15)) * self.ease
        self.tolerance = min(max(self.tolerance * math.exp(step), self.range[0]), self.range[1])
        return self.tolerance

def sim_frame(tau, demand_at_1px, cap=5_000_000):
    wanted = int(demand_at_1px * (tau ** -0.9))
    if wanted <= cap:
        return wanted, wanted, tau, 0
    for s in range(1, 49):
        eff = tau * (1.05 ** s)
        drawn = int(demand_at_1px * (eff ** -0.9))
        if drawn <= cap:
            return wanted, drawn, eff, s
    eff = tau * (1.05 ** 48)
    return wanted, min(cap, int(demand_at_1px * (eff ** -0.9))), eff, 48

print("\n--- Regime 1: Governor target=2.5M, capacity=5.0M, pitch from sky (tau=0.5) into city (demand_1px=3.1M => at 0.5px wants 5.78M) ---")
g = Governor(2.5e6, (0.5, 2.0))
g.tolerance = 0.5
for f in range(12):
    tau = g.tolerance
    wanted, drawn, eff, steps = sim_frame(tau, 3.1e6, 5_000_000)
    g.update(drawn)
    print(f"frame {f:2d}: gov_tau={tau:.4f} steps={steps} eff_tau={eff:.4f} wanted={wanted} drawn={drawn}")

print("\n--- Regime 2a: Governor target=5.0M (= capacity 5.0M), demand_1px=5.05M ---")
g = Governor(5.0e6, (0.5, 2.0))
for f in [0, 1, 2, 5, 10, 30, 60, 120]:
    # advance frame by frame
    pass
g = Governor(5.0e6, (0.5, 2.0))
for f in range(121):
    tau = g.tolerance
    wanted, drawn, eff, steps = sim_frame(tau, 5.05e6, 5_000_000)
    g.update(drawn)
    if f in [0, 1, 2, 5, 10, 20, 40, 80, 120]:
        print(f"frame {f:3d}: gov_tau={tau:.4f} steps={steps:2d} eff_tau={eff:.4f} wanted={wanted} drawn={drawn}")

print("\n--- Regime 2b: Governor target=4.95M (just under capacity 5.0M), demand_1px=5.02M ---")
g = Governor(4.95e6, (0.5, 2.0))
for f in range(61):
    tau = g.tolerance
    wanted, drawn, eff, steps = sim_frame(tau, 5.02e6, 5_000_000)
    g.update(drawn)
    if f in [0, 1, 2, 5, 10, 20, 40, 60]:
        print(f"frame {f:3d}: gov_tau={tau:.4f} steps={steps:2d} eff_tau={eff:.4f} wanted={wanted} drawn={drawn}")
