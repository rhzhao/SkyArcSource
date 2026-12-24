"""Read an uncompressed 24/32-bit BMP (as written by macOS sips) into HxWx3 int32 RGB."""
import struct
import numpy as np

def read(path):
    b = open(path, 'rb').read()
    off = struct.unpack('<I', b[10:14])[0]
    w, h = struct.unpack('<ii', b[18:26])
    bpp = struct.unpack('<H', b[28:30])[0]
    comp = struct.unpack('<I', b[30:34])[0]
    assert bpp in (24, 32) and comp in (0, 3)
    bytespp = bpp // 8
    stride = (w * bytespp + 3) & ~3
    a = np.frombuffer(b, np.uint8, count=stride * abs(h), offset=off).reshape(abs(h), stride)
    a = a[:, :w * bytespp].reshape(abs(h), w, bytespp)
    if h > 0:
        a = a[::-1]
    return a[..., [2, 1, 0]].astype(np.int32)
