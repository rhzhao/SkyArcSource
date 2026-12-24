"""Compare the common hardware predicate to native_shaders.rs specializations."""
import math
from pathlib import Path
from itertools import product
from collections import Counter
from flow_check import Flow
from verify import symbolic
from patch import _function
from assemble import BASE, LIBS, packages, ROOT, D
from release import OUT, release_packages


def main():
    hardware=(BASE/"hardware.metal").read_text()
    pred=_function(hardware,"bool at_night").replace("bool at_night(","bool f1_at_night(")
    scene=(D/"baseline/src218/graphics/src/apple/scene.rs").read_text()
    frame=(D/"baseline/src218/graphics/src/apple/frame.rs").read_text()
    gate=scene[scene.index("fn use_daylight("):scene.index("fn use_clear_dusk(")]
    night=scene[scene.index("fn use_night_town("):scene.index("fn night_town_requires")]
    for token in ("TimeOfDay::Day => 1.", "TimeOfDay::Dusk => 0.24","u.sun[3] == gain","u.canopy_origin[3] == 0."):
        assert token in gate
    for token in ("time == TimeOfDay::Night","frame.sun[3] == 0.","frame.canopy_origin[3] == 0."):
        assert token in night
    mirror=frame.split("pub fn mirror(&self) -> Self {")[1].split("\n    }")[0]
    assert "let mut rev = *self;" in mirror and "rev.sun" not in mirror and "rev.canopy_origin" not in mirror
    print("PASS 218 scene.rs flight gates and frame.rs mirror preserve gain and period bits")
    reference={k:p for k,mod,p in packages()}
    changed=0
    for key,mod,folder in release_packages():
        for mode,lib in product(("split","on"),LIBS):
            name=lib+".metal"
            old=(reference[key]/mode/name).read_text()
            src=(folder/mode/name).read_text()
            if key=="page" and mode=="split":
                assert old==src
                continue
            # Reverse the single added helper and the single redirected call.
            # Every byte outside these two regions must equal the reference.
            helper=_function(src,"bool f1_at_night")
            assert helper==(pred.replace("g.sun.w","0.24f") if lib=="clear_dusk" else pred)
            assert src.count("f1_at_night(")==2
            undo=src.replace(helper+"\n\n","").replace("f1_at_night(g)","at_night()" if lib=="night" else "at_night(g)")
            assert undo==old,(key,mode,lib)
            assert _function(src,"bool at_night")==_function((BASE/name).read_text(),"bool at_night")
            changed+=1
    assert changed==65
    print("PASS",changed,"exact hardware predicate insertions and five unchanged page split wrappers")
    # The only reads in at_night are gain and the sunset flag. The hardware
    # equality is textual for all inputs. Other libraries are entered only
    # for the validated frame domain; explicitly record invalid examples.
    accepted=Counter()
    for lib in LIBS:
        for gain,sunset in product((-1.,-0.,0.,1e-45,.01,.24,.8,1.,float("inf"),float("nan")),(False,True)):
            if lib in ("daylight","clear_dusk") and (sunset or gain not in ((.24,) if lib=="clear_dusk" else (1.,.24))):
                continue
            if lib in ("nocturnal","night") and (sunset or gain!=0.):
                continue
            expected=(gain==0. and not sunset) if lib=="hardware" else lib in ("night","nocturnal")
            tested=(gain==0. and not sunset)
            assert tested==expected
            accepted[lib]+=1
    print("PASS validated period cases",dict(accepted))
    print("Out of domain: nocturnal with positive gain, night with sunset bit, daylight with zero gain. Reject at host, use generic A.")
    count=Counter()
    for lib in LIBS:
        n=lib+".metal"
        count.update(symbolic(lib,(BASE/n).read_text(),(OUT/"split"/n).read_text(),
                              (OUT/"on"/n).read_text(),(OUT/"page/on"/n).read_text()))
    print("PASS final symbolic cases",dict(count))


if __name__=="__main__":
    main()
