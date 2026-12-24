"""Settings for tools/run.py. Needs a host with MAC_MULTI (host2, --binary native02 or later).
Copy or import as tools/extra.py; config() returns the environment of one arm."""
import json
from pathlib import Path
M = json.loads((Path(__file__).resolve().parent / "manifest.json").read_text())
TAGS = {"R2N": "hog-null", "R2C": "hog", "R2H": "h", "R2O": "o", "R2G": "g", "R2P": "hog-p", "R2W": "hog-w", "W1": "w", "P1": "p",
        "R2K": "hog-key", "R2Kpos": "hog-key-pos", "R2D": "hog-drift", "R2Dpos": "hog-drift-pos", "R2E": "hog-equiv", "R2Eneg": "hog-equiv-neg",
        "W1K": "w-key", "W1Kpos": "w-key-pos", "W1D": "w-drift", "W1Dpos": "w-drift-pos"}
assert set(TAGS.values()) == set(M["arms"])


def config(tag, period, binary):
    assert not binary.startswith("x") and binary != "native01", "this host has no MAC_MULTI"
    return dict(SKYARC_LAB_GATE="P1B", SKYARC_CONTROL="ALT", MAC_MULTI=M["arms"][TAGS[tag]][("daylight", "clear_dusk")[period]])
