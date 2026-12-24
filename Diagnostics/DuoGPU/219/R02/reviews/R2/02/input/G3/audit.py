"""Optional M1 static cross-check. Never emits the analysis-only control."""
from collections import Counter
from pathlib import Path
import sys
import check
import patch


def specialize_shadow_false(a, gs):
    # Analyze only the GS clone with the dead shadow branch removed.
    # The original water path, public shaders and the shipping inputs stay intact.
    assert "limit_3, false, g, nativeScene" in check.fn(a, "city_ray")
    q = check.fn(a, "city_query")
    start, end = q.index("    if (shadow)"), q.index("    metal::float2 _e39 = reflectedHit(")
    assert q[start:end].count("nativeAny(") == q[start:end].count("nativeHit(") == 1
    q = (q[:start] + q[end:]).replace("city_query(", "analysis_city_false(")
    q = q.replace("    bool shadow,\n", "")
    original = check.fn(gs, "g3_glass_ray")
    assert original.count("city_ray(") == 1
    return gs.replace(original, q + "\n\n" + original.replace("city_ray(", "analysis_city_false("))


def main():
    tool = check.D / "jobs/MSL/R2/M1/msl219.py"
    sys.path.insert(0, str(tool.parent))
    import msl219 as m
    print("M1 sha256", check.HASH(tool.read_text()))
    for name in m.LIBS:
        a = m.read(check.A1 / (name + ".metal"))
        gs, g = patch.transform(a, "split"), patch.transform(a, "on")
        assert m.check(a, patch.transform(a, "off"), "off", name) == []
        arms = {"GS":gs, "G":g, "GT":patch.retain_tint(a,"on"), "R1-G":patch.r1_transform(a)}
        arms.update({arm+"-"+key:patch.diagnostic(a, arm, plane)
                     for arm in ("A","G") for key,plane in (("E","M5-ID"),("C","G3-MAT"))})
        for label, variant in arms.items():
            mode = "split" if label == "GS" else "on"
            results = m.check(a, variant, mode, name)
            counts = Counter(x["level"] for x in results)
            print(name, label, "FAIL", counts["FAIL"], "WARN", counts["WARN"], "INFO", counts["INFO"])
            for x in results:
                if x["level"] != "INFO":
                    print(x["level"], x["where"], x["msg"])
            assert not counts["FAIL"]
            warn = [x for x in results if x["level"] == "WARN"]
            obs = {"city_reflection","district_paving","facade_glass","kovik_surface","landscape"}
            signatures = [x for x in warn if "非入口函数签名变化" in x["msg"]]
            assert {x["where"] for x in signatures} == (obs if label[-2:] in ("-E", "-C") else set())
            rays = [x for x in warn if x not in signatures]
            assert all(x["cat"] == "求交" and "tracer.intersect" in x["msg"]
                       and "38 → 28" in x["msg"] for x in rays)
            assert len(rays) == (0 if label in ("GS", "A-E", "A-C") else 5)
        # With that one constant propagated, all entry profiles must agree.
        ref = m.Analysis(specialize_shadow_false(a, gs))
        on = m.Analysis(g)
        entries = ref.unit.entries()
        assert entries.keys() == on.unit.entries().keys()
        for entry in entries:
            assert ref.profile(entry) == on.profile(entry), (name, entry)
        print("PASS shadow=false analysis only, all", len(entries), "entry profiles match")


if __name__ == "__main__":
    main()
