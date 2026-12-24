"""CPU-only negative controls. Perturb only G in memory, require a named rejection."""
from pathlib import Path
import os
import subprocess
import tempfile
import check
import patch


def main():
    a = (check.A1 / "hardware.metal").read_text()
    gs = patch.transform(a, "split")
    g = patch.transform(a)
    fixture = (check.JOB / "fixture.cpp").read_text()
    tmp = check.JOB / "tmp"
    folder = Path(tempfile.mkdtemp(dir=tmp, prefix="negative-"))
    for i, (label, old, new, case) in enumerate((
        ("lost equal-color ID", "city.x, city.y, cityKind",
         "city.x, (city.y == 4.0 && tag == surfaceColors[9].w) ? 9.0 : city.y, cityKind",
         "same-paint-lower-id"),
        ("skip validity", "!(tag < 0.5)", "true", "invalid-nearest-no-retry"),
        ("clamp short terrain", "if ((_e72.y >= 0.0) && (!(water_1)",
         "if ((_e72.y >= 0.0) && (_e72.x < best.d) && (!(water_1)", "expanded-6-to-6.001"),
        ("allow city tie with aircraft", "(city.x < limit_6)", "(city.x <= limit_6)", "air-part-and-city-ties"),
        ("lose background", "return metal::mix(background, _e41.rgb, _e41.weight",
         "return metal::mix(background, _e41.rgb, 1.0", "miss/sky"),
    )):
        pre, block = g.split(patch._MARK)
        assert block.count(old) == 1
        body = check.host_source(a, gs, pre + patch._MARK + block.replace(old, new))
        source = fixture.replace("/* SELECTED MSL */", body)
        target = folder / f"bad-{i}"
        subprocess.run(["clang++", "-std=c++17", "-fno-modules", "-ffp-contract=off",
                        "-O0", "-x", "c++", "-", "-o", str(target)], input=source.encode(),
                       env=dict(os.environ, TMPDIR=str(tmp)), check=True)
        result = subprocess.run([str(target)], text=True, capture_output=True)
        if result.returncode != 1 or not result.stderr.startswith(case + " failed "):
            raise AssertionError((label, result.returncode, result.stderr))
        print("REJECT", label, "=>", result.stderr.strip())


if __name__ == "__main__":
    main()
