"""Rebuild the 177 lab tree from frozen 175 inputs without reading production files."""
import hashlib
from pathlib import Path
from shutil import copyfile, copytree
import subprocess
import sys

def prepare(previous, work):
    lab = Path(__file__).resolve().parent
    area = Path("/Volumes/SkyArcStorage/Diagnostics")
    if not all(area in p.parents for p in (previous, work)) or previous in work.parents:
        raise ValueError("Source and destination must be separate archives in Diagnostics")
    if (previous / ".git").exists() or work.name != "src177" or work.exists():
        raise ValueError("Expected an archived source and a new src177 directory")
    for line in (lab / "175.sha256").read_text().splitlines():
        expected, name = line.split("  ", 1)
        if hashlib.sha256((previous / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Changed input in the 175 snapshot: {name}")
    copytree(previous, work)
    subprocess.run(["patch", "-p1", "-F", "0", "-i", str(lab / "177.patch")],
                   check=True, cwd=work, stdin=subprocess.DEVNULL)
    for source in ("urban.rs", "frustum.rs"):
        copyfile(lab / source, work / "graphics/src/apple" / source)

if __name__ == "__main__":
    prepare(*(Path(arg).resolve() for arg in sys.argv[1:]))
