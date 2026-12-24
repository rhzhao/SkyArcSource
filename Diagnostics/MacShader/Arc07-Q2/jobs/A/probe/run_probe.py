#!/usr/bin/env python3
"""tools/run3.py unchanged, plus the ap_* tags of this folder. Main thread only: uses the GPU.
   python3 -B run_probe.py q2p1 F ap_FF ap_CC ap_FC ap_CF ap_GAP ap_GAPneg F --binary native03 --period 1 --read --pts 211,325,558,575
"""
import runpy, sys
from pathlib import Path
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent; TOOLS = HERE.parents[2] / "tools"
sys.path.insert(0, str(TOOLS))
import extra
base = extra.config


def config(tag, period, binary):
    if not tag.startswith("ap_"): return base(tag, period, binary)
    assert period == 1, "probe libraries are clear_dusk only"
    assert binary == "native03", "probe is bound to the host of q2a1"
    p = HERE / f"slots/clear_dusk-{tag[3:]}.tsv"; assert p.is_file(), tag
    return dict(SKYARC_LAB_GATE="P1B", SKYARC_CONTROL="ALT", MAC_MULTI=str(p))


extra.config = config
if __name__ == "__main__": runpy.run_path(str(TOOLS / "run3.py"), run_name="__main__")
