"""Immutable receipt corpus. No use of live jobs, device data, recorded paths or timestamps."""
from hashlib import sha256
import json
from pathlib import Path
from verify import check, unique

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
PINS = {
    "R4": "99def3efaea9e160dc2c31e55b4c4417ce0e74cd1938bd23a7ed95b49f189cfa",
    "R5": "83483c01c7e1b1f8dd4409d85599f10f1ddf064cca118b5366a3d240713dc5f4",
}


def sha(raw):
    return sha256(raw).hexdigest()


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=lambda x: check(False, "non-finite " + x))


R6_PIN = "315356b5c55c78e53ebc2e1b88e8d4a0c9b89df1733c22863b94a20cf234c410"


class Archive:
    def __init__(self, revision):
        self.root = D / "reviews" / revision / "MSL" / "input"
        manifest = self.root.parent / "input.sha256"
        raw = manifest.read_bytes()
        check(not manifest.is_symlink() and sha(raw) == (R6_PIN if revision == "R6" else PINS[revision]), "archive manifest mismatch")
        self.files = unique((name, h) for h, name in
                            (line.split("  ", 1) for line in raw.decode().splitlines()))

    def raw(self, name):
        check(name in self.files, "not in frozen inventory " + name)
        file = self.root / name
        check(file.is_file() and not file.is_symlink() and file.resolve() == file,
              "missing or linked input " + name)
        raw = file.read_bytes()
        check(sha(raw) == self.files[name], "archive bytes mismatch " + name)
        return raw

    def read(self, name):
        return parse(self.raw(name))
