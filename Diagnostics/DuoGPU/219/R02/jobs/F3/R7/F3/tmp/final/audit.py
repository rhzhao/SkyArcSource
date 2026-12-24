"""Run M1 in-memory static checks; optional, separate from the five-library patch."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys
import patch
import probe
import payload


def main():
    sys.path.insert(0, str(probe.D/"jobs/MSL/R1/M1"))
    import msl219
    base = {key:(probe.D/"baseline/A1"/(key+".metal")).read_text() for key in msl219.LIBS}
    print("M1", sha256(Path(msl219.__file__).read_bytes()).hexdigest())
    failures = 0
    for gp in ("ordinary", "hardware", "load"):
        for mode in (patch.MODES if gp=="ordinary" else patch.GP_MODES):
            if gp!="ordinary":
                builder = probe.diagnostic if gp=="hardware" else payload.source
                outputs = {k:builder(s, mode) for k,s in base.items()}
                allowed = ("reflectedHit", "airHit", "reliefHit")
                case = "on"
            else:
                outputs = {k:patch.transform(s, mode) for k,s in base.items()}
                allowed = ()
                case = mode if mode in ("off", "on", "split") else "on"
            notes = msl219.check_texts(base, outputs, case, allowed)
            print(gp, mode, Counter(n["level"] for n in notes))
            for n in notes:
                if n["level"] == "FAIL":
                    failures += 1
                    print(n)
            for cat in sorted({n["cat"] for n in notes if n["level"] == "WARN"}):
                print("example", next(n for n in notes if n["level"] == "WARN" and n["cat"] == cat))
            print("warnings", Counter(n["cat"] for n in notes if n["level"] == "WARN"))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
