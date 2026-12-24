"""Regenerate the civil dry-air reference matrix using Python JSBSim 1.3.3."""
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from importlib.metadata import version
import csv

import jsbsim

# c172x supplies the JSBSim initial-condition and sensor context only.
# No aircraft integration or airframe coefficients are used.
def sample(height, mach, delta):
    with TemporaryDirectory() as wd, chdir(wd):
        fd = jsbsim.FGFDMExec(None)
        fd.set_debug_level(0)
        assert fd.load_model("c172x")
        fd["atmosphere/delta-T"] = 1.8 * delta
        fd["ic/h-sl-ft"] = height / .3048
        fd["ic/mach"] = mach
        assert fd.run_ic()
        return [
            fd["atmosphere/T-R"] / 1.8,
            fd["atmosphere/P-psf"] * 47.88025898,
            fd["atmosphere/rho-slugs_ft3"] * 515.378818,
            fd["atmosphere/a-fps"] * .3048,
            fd["velocities/vc-fps"] * .3048,
        ]


if __name__ == "__main__":
    assert version("jsbsim") == "1.3.3"
    rows = []
    points = [(0, .0001), (0, .4), (0, .999), (0, 1.), (0, 1.001), (0, 1.3),
              (0, 1.8), (5000, .45), (10000, 1.8), (17000, .9),
              (25000, 1.3), (35000, .6), (45000, .58)]
    for delta in (-10, 0, 15):
        for height, mach in points:
            data = sample(height, mach, delta)
            rows.append([height, mach, delta, *(f"{v:.10g}" for v in data)])
    with Path(__file__).with_name("jsbsim.csv").open("w", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow("h_m,mach,delta_K,T_K,p_Pa,rho_kg_m3,a_m_s,CAS_m_s".split(","))
        writer.writerows(rows)
