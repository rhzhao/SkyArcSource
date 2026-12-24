"""CPU check: Build 210 swell() vs M02 swell() (constant omega), FP32-rounded
per operation, on the 4096 probe points of graphics/assets/web-waves.f32."""
import math, struct, sys
F = lambda x: struct.unpack('f', struct.pack('f', x))[0]
def v(*a): return [F(x) for x in a]
def packet(p, t, A, kx, kz, ph, omega=None):
    h = dx = dz = 0.0
    for i in range(4):
        w = omega[i] if omega else F(math.sqrt(F(F(9.81) * F(math.sqrt(F(F(kx[i]*kx[i]) + F(kz[i]*kz[i])))))))
        th = F(F(F(F(kx[i]*p[0]) + F(kz[i]*p[1])) - F(w*t)) + ph[i])
        s = F(math.sin(th)); c = F(math.cos(th))
        d = F(F(A[i]*c) * F(1 + F(.44*s)))
        h = F(h + F(A[i] * F(s + F(.22 * F(F(s*s) - .5)))))
        dx = F(dx + F(d*kx[i])); dz = F(dz + F(d*kz[i]))
    return (h, dx, dz)
W1 = v(.868937016,.998598993,1.16809106,1.44184256); W2 = v(1.20323086,1.54602063,1.45248771,1.42820609)
def swell(xz, t, const):
    u = F(F(F(xz[0]*F(.009)) + F(xz[1]*F(-.018))) + F(F(.114)*t))
    vv = F(F(F(xz[0]*F(.029)) + F(xz[1]*F(.013))) - F(F(.193)*t))
    su, cu, sv, cv = (F(f(x)) for f, x in ((math.sin,u),(math.cos,u),(math.sin,vv),(math.cos,vv)))
    p = (F(xz[0] + F(F(7.2*su) + F(2.3*cv))), F(xz[1] + F(F(4.8*sv) - F(5.3*cu))))
    a1 = packet(p, t, v(.382,.222,.153,.091), v(.070,.098,.137,.178), v(.032,.027,-.024,.115), v(0.,1.36,3.41,5.235), W1 if const else None)
    a2 = packet(p, t, v(.041,.037,.026,.018), v(-.066,.240,.169,.045), v(.132,.042,-.133,.203), v(4.68,1.1,2.65,3.92), W2 if const else None)
    h = [F(x+y) for x, y in zip(a1, a2)]
    a = F(F(F(7.2*h[1])*cu) + F(F(5.3*h[2])*su)); b = F(F(F(4.8*h[2])*cv) - F(F(2.3*h[1])*sv))
    g = F(2.49/1.11)
    return (F(h[0]*g), F(F(h[1] + F(.009*a) + F(.029*b))*g), F(F(h[2] - F(.018*a) + F(.013*b))*g))
data = open(sys.argv[1], 'rb').read()
peak_eq = [0.0]*3; peak_ref_old = [0.0]*3; peak_ref_new = [0.0]*3; bitsame = 0; n = 0; tmax = 0
for off in range(0, len(data), 32):
    x = struct.unpack('8f', data[off:off+32]); n += 1; tmax = max(tmax, abs(x[2]))
    o = swell((x[0], x[1]), x[2], False); m = swell((x[0], x[1]), x[2], True)
    bitsame += o == m
    for k in range(3):
        peak_eq[k] = max(peak_eq[k], abs(o[k]-m[k]))
        peak_ref_old[k] = max(peak_ref_old[k], abs(o[k]-x[4+k])); peak_ref_new[k] = max(peak_ref_new[k], abs(m[k]-x[4+k]))
print(f"probes={n} max|t|={tmax:.1f} bit-identical old/new={bitsame}/{n}")
print("max |old-new| [h,dx,dz] =", ["%.3g" % e for e in peak_eq])
print("max |old-web| =", ["%.3g" % e for e in peak_ref_old], " max |new-web| =", ["%.3g" % e for e in peak_ref_new])
