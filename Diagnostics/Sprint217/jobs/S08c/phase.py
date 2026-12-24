"""CPU rounding witnesses only. No prediction of Metal compiler contraction."""
from math import sqrt, floor
from struct import pack, unpack

def f(x):
    return unpack('>f', pack('>f', x))[0]

def bits(x):
    return pack('>f', x).hex()

def test(x, z, tick):
    t = f(tick / 120)
    print('synthetic world x,z,tick,time', x, z, tick, t)
    for lane, (kx, kz, phase, ref) in enumerate(zip(
            [.198, .276, .236, .406], [-.144, -.118, -.279, .082],
            [3.24, 1.36, 4.91, .77], [1.5497574, 1.7159938, 1.8933675, 2.0157585])):
        kx, kz, phase = map(f, (kx, kz, phase))
        def omega(k2):
            return f(sqrt(f(f(9.81) * f(sqrt(k2)))))
        # These binary32 products and additions fit binary64 before the explicit round.
        a = f(f(kx * kx) + f(kz * kz))
        b = f(kx * kx + f(kz * kz))
        pa = f(f(kx * x) + f(kz * z))
        pb = f(kx * x + f(kz * z))
        ha = f(pa - f(omega(a) * t))
        hb = f(pb - omega(b) * t)
        ta = f(ha + phase)
        tb = f(hb + phase)
        print(lane, 'k2,omega,plane,travel,theta', *(bits(u)+'/'+bits(v)
              for u,v in [(a,b),(omega(a),omega(b)),(pa,pb),(ha,hb),(ta,tb)]),
              'M02wave', bits(ref), 'thetaB-A', tb-ta)

if __name__ == '__main__':
    test(-7936., 4912., 482)
    test(3276., -4989., 1250)
    for frame in [64,65,251,252,253]:
        tick = 242 + 4 * frame
        t = f(tick/120)
        u = f(t*f(.24))
        phase = f(u-floor(u))
        phase2 = f(phase+f(.5))
        print('pose', frame, frame/30, tick, t, 'phase,next,weight',
              phase, phase2-floor(phase2), abs(2*phase-1))
