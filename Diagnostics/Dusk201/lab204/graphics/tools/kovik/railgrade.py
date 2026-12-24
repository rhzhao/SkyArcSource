"""One set of vertical curves for the railway and the terrain underneath it."""
import numpy as np
import shapely as sh
from scipy.interpolate import CubicHermiteSpline
from shapely.geometry import shape


def profile(key, length):
    # Chainage, formation elevation, tangent gradient. The cargo throat and
    # station throat are level; the three southern legs meet at one elevation.
    if key == 'main':
        knots = [(0, 6.38, 0), (64, 7.66, .04), (680, 32.30, .04),
                 (830, 35.30, 0), (1260, 31.85, 0), (5770, 31.85, 0),
                 (length, 39.9, 0)]
    elif key == 'passengerBranch':
        knots = [(0, 22.62, 0), (72, 23.592, .027), (280, 29.208, .027),
                 (410, 31.74, .012), (length, 39.9, 0)]
    elif key == 'southernExit':
        knots = [(0, 39.9, 0), (length, 36.15, 0)]
    else:
        raise ValueError(key)
    return CubicHermiteSpline(*zip(*knots))


def grade(h, x, z, p):
    """Cut only the west approach and the low saddle at the southern turnout."""
    rail = p['railway']
    for key, start, stop, west in [('main', 0, 930, True), ('main', 6370, None, False),
                                   ('passengerBranch', 915, None, False),
                                   ('southernExit', 0, None, False)]:
        line = shape(rail[key]['geometry'])
        stop = stop or line.length
        s = np.linspace(start, stop, int((stop-start)/6)+1)
        centers = sh.get_coordinates(sh.line_interpolate_point(line, s))
        levels = profile(key, line.length)(s)
        if west:
            # A shallow cut opens into the depressed road under the viaduct.
            # Transition the adjoining industrial streets with the same cut.
            levels = np.where(s < 335, 5.8 + 2.8*(s/335)**2, levels-9.9)
        else:
            levels -= .88
        margin, slope, extent = (24, .115, 258) if west else (24, .32, 102)
        lo, hi = centers.min(axis=0)-extent, centers.max(axis=0)+extent
        mask = (h > 0) & (x >= lo[0]) & (x <= hi[0]) & (z >= lo[1]) & (z <= hi[1])
        xx, zz, cut = x[mask], z[mask], h[mask]
        # A minimum across the sloping shoulders also keeps the inside
        # of a curve continuous where the nearest segment changes.
        for (cx, cz), floor in zip(centers, levels):
            bank = np.maximum(0, np.hypot(xx-cx, zz-cz)-margin)
            np.minimum(cut, floor + slope*bank, out=cut)
        h[mask] = cut
