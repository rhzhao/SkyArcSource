"""Read-only proof of the actual assembled 219 host and embedded variant sources."""
import argparse
import json
from pathlib import Path
from hashlib import sha256
import patch


def check(root):
    host = patch.host_sources(root)
    for name, marker in (("gp219.rs","MTLPixelFormat::RG32Float"),("gp219.rs","GP219v1 "),
                         ("scene.rs","u.direction[3] = 219."),("scene.rs","!mixed_night"),
                         ("scene.rs","self.experiment218.library=4;")):
        if marker not in host[name]:
            raise ValueError("missing 219 marker "+marker)
    proof = json.loads((root.parent/"embedded.json").read_bytes())
    valid = json.loads((root.parent/"valid.json").read_bytes())
    if not proof["ok"] or proof["errors"] or valid["build"] != 219 or valid["tag"] != "lab01":
        raise ValueError("invalid lab01 receipt")
    rows = patch.frozen("sources.json")["variants"]
    a = patch.frozen("fingerprints.json")
    observed = {}
    for arm in ("G","GS","F","FS","F2","GP"):
        for n,lib in enumerate(patch.LIBS,1):
            key = arm+"/"+lib
            data = (root/"graphics/src/apple/bench219"/(key+".metal")).read_bytes()
            h = sha256(data).hexdigest()
            if arm == "GP":
                ok = h == a[str(n)]["G1"]
            else:
                ok = h in rows and (rows[h]["arm"],rows[h]["library"]) == (arm,n)
            if not ok or proof["variants"][key] != dict(state="accept",embedded=True,sha_const=True):
                raise ValueError("variant source drift "+key)
            observed[key] = h
    return dict(root=str(root),source=valid["source"],host=patch.frozen("sources.json")["host"],
                variants=observed)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root",type=Path)
    print(json.dumps(check(ap.parse_args().root),indent=2))
