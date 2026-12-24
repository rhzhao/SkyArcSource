"""Read-only checks for the 0.10.20 offline reference set. Python 3 stdlib."""
import hashlib
import json
from pathlib import Path
import struct
import sys

folder = Path(sys.argv[1])
meta = json.loads((folder/'manifest.json').read_text())
ids = ['TW01','TW02','TW03','TW04','TW05','TW06','TW07','29','35','38']
assert meta['order'] == ids == list(json.loads((folder/'cameras.json').read_text()))
assert meta['device'] == 'CPU'
assert hashlib.sha256(Path(__file__).with_name('twilight.py').read_bytes()).hexdigest() == meta['script_sha256']
for name, digest in meta['files'].items():
    assert hashlib.sha256((folder/name).read_bytes()).hexdigest() == digest, name
for name in ids:
    png = (folder/(name+'.png')).read_bytes()
    assert png[:8] == b'\x89PNG\r\n\x1a\n' and struct.unpack('>II', png[16:24]) == tuple(meta['size'])
    assert png[24] == 16
    with (folder/(name+'.exr')).open('rb') as file:
        header = file.read(10000)
    assert header[:4] == b'\x76\x2f\x31\x01'
    assert b'Camera\0string\0' + struct.pack('<I',len(name)) + name.encode() in header
    for layer in ('Combined','Diffuse Direct','Diffuse Indirect','Diffuse Color','Glossy Direct',
                  'Glossy Indirect','Glossy Color','Volume Direct','Volume Indirect','Emission','Environment','Noisy Image'):
        for ch in 'RGB':
            assert ('ViewLayer.'+layer+'.'+ch+'\0').encode() in header, (name, layer, ch)
    print(name, 'OK')
clouds = json.loads((folder/'clouds.json').read_text())['clouds']
assert len({c['id'] for c in clouds}) == len(clouds)
sky = json.loads((folder/'sky.json').read_text())
assert not sky['sun_disk'] and sky['sun_lights'] == 0
assert abs(sky['azimuth_deg']-sky['red_peak_azimuth_deg']) < 2.
print('Verified', len(meta['files']), 'hashes and', len(clouds), 'cloud IDs')
