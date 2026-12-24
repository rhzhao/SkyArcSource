"""Exercise overlapping and distant cameras plus both directions of replay seek.

Run with IOS_SIM set after check-streaming.py installs the iPhone simulator app.
"""
import argparse
import os
import runpy
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=Path("reports/stream130"))
    args = parser.parse_args()
    check = runpy.run_path(str(Path(__file__).with_name("check-streaming.py")))
    device = check["runtime"](os.getenv("IOS_SIM"))["udid"]
    data = check["sim"]("get_app_container", device, check["BUNDLE"], "data")
    case = check["CASES"]["real_clock"]
    flags = [*case.flags, "--stream-jumps", "--visibility", "0"]
    raw = check["run_case"](device, Path(data) / "Documents", case, flags, timeout=90)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "camera-seek.csv").write_text(raw, encoding="utf-8")
    _, rows = check["parse_csv"](raw)
    assert len(rows) == check["DEFAULT_EXPECTED_FRAMES"]
    if "critical_missing" in rows[0]:
        assert all(r["critical_missing"] == 0 for r in rows)
    assert rows[0]["tick"] == case.seek
    for n, camera in [(20, 78), (40, 79), (60, 82), (80, 1), (100, 1), (115, 1)]:
        previous, frame, resumed = rows[n-1:n+2]
        expected = {100: 815, 115: 123}.get(n, previous["tick"])
        assert frame["camera"] == camera and frame["tick"] == expected, frame
        # Simulation at 120 Hz, 30 Hz display, one tick of rounding tolerance.
        assert 0 <= resumed["tick"] - expected <= 5, (frame, resumed)
        print(f'frame {n} camera {camera} tick {expected} gap {frame["interval_us"]/1000:.1f} ms')


if __name__ == "__main__":
    main()
