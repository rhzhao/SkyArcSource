"""Side-note census only (not a C04 R3 change): R3 DEFAULT runs if the wet line
were raised to F4's intertidal top, max(shore(), 2.48). Same code path as the
R3 census (kovik_segments.main) with WET_LINE overridden.
Usage: python3 -I -B seam_census.py SRC218 OUT.json"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kovik_segments as k

k.WET_LINE = lambda x, z: max(k.shore(x, z), 2.48)
k.main()
