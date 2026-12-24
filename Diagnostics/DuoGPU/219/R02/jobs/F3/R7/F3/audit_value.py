"""Emit source fingerprints and raw M1 interface findings, never compile or install."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

import patch
import probe
import payload
import witness


def main():
    sys.path.insert(0,str(probe.D/"jobs/MSL/R1/M1"))
    import msl219
    base = {k:(probe.D/"baseline/A1"/(k+".metal")).read_text() for k in msl219.LIBS}
    print("M1",sha256(Path(msl219.__file__).read_bytes()).hexdigest(),file=sys.stderr)
    results = []
    for seed in (None,123):
        for arm in patch.GP_MODES:
            for fault in (None,)+payload.FAULTS.get(arm,()):
                output = {k:witness.source(src,arm,fault,seed) for k,src in base.items()}
                day = output["daylight"]
                assert day.replace("g.sun.w","0.24f").replace("g.climate.x","0.0f").replace(
                    "g.atmosphere.x","0.0f")==output["clear_dusk"]
                for lib,(name,text) in enumerate(output.items(),1):
                    assert text.index("typedef metal::uint4 F3Rows[1];")<text.index("device F3Rows")
                    assert text.count("fragment F3ValueOutput ")==11
                    assert text.count("return f3_output(gp, g.direction.w, g.origin.w);")==24
                    assert text.count("gp.code = 0x07000000u;")==2
                    assert text.count("f3_fail(gp, 7u, 10u);")==1+(arm!="off")
                    assert "gp.firstValue = record.value;" in text and "gp.lastValue = record.value;" in text
                    assert "f3_restore(record.value, f3_decode_key(gp.raw, record.source, point))" in text
                    assert "F3_FAULT" not in text and "F3_KEYED" not in text
                    if arm in payload.FAULTS:
                        n = 2 if arm=="late_rgb" else 1
                        assert text.count("if (gp.n != 1u || gp.first != gp.city)")==1
                        assert text.count(f"if (gp.n != {n}u || gp.last != gp.city)")==1
                        assert text.count("gp.cityFlags |= 16u;")==text.count("gp.cityFlags |= 32u;")==1
                    if arm=="simd_coalesce":
                        shared = 13 if fault=="forced_share" else 4
                        assert text.count(f"f3_fail(gp, 8u, {shared}u);")==1
                    if fault=="forced_share":
                        assert "if (uniformID && cityID == firstID)" not in text
                        assert "simd_broadcast_first(leader), source}, 13u)" in text
                    elif fault is not None:
                        assert text.count("== 37u ? 63u")== (3 if fault=="late" else 1)
                    results.append(dict(lib=lib,library=name,target_arm=arm,fault=fault,
                        example_seed=seed,offline_only=True,library_sha256=sha256(text.encode()).hexdigest()))
                # Explicitly expose ordinary ABI rejections for both positive MRT variants.
                if fault is None:
                    findings = msl219.check_texts(base,output,"on",("airHit","reflectedHit","reliefHit"))
                    print(arm,"seed",seed,Counter((e["level"],e["cat"]) for e in findings),file=sys.stderr)
                    for k in ("FAIL","WARN"):
                        for cat in sorted({e["cat"] for e in findings if e["level"]==k}):
                            sample = next(e for e in findings if e["level"]==k and e["cat"]==cat)
                            print("example",sample,file=sys.stderr)
    assert len({r["library_sha256"] for r in results})==len(results)==130
    print(json.dumps(results,indent=2))


if __name__=="__main__":
    main()
