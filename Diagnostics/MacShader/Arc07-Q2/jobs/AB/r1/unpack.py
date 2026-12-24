"""Feed the eight layers selected by world/kovik.rs directly to the Rust reader."""
from pathlib import Path
import struct, sys, zlib
W=Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/lab5-fc/graphics")
def packs():
    return [W/f"assets/atlas{atlas}/{i:02d}.z" for i,atlas in enumerate([150,150,152,152,150,152,150,154],1)]
if __name__=="__main__":
    for p in packs():
        data=zlib.decompress(p.read_bytes())
        sys.stdout.buffer.write(struct.pack("<Q",len(data)))
        sys.stdout.buffer.write(data)
