"""Build one local HTML file. Payloads contain all pairs of original float64s."""
import base64
import gzip
import json
from pathlib import Path


def pack(pair):
    # Byte-plane transpose to keep constant exponents and low mantissa bits cheap.
    planes = bytearray()
    for data in pair:
        for i in range(768):
            planes.extend(data[28+i::772])
    return base64.b64encode(gzip.compress(planes, compresslevel=4, mtime=0)).decode('ascii')


def build(summary, traces, dest):
    template = Path(__file__).with_name('dashboard.html').read_text()
    data = {name: pack(pair) for name, pair in traces.items()}
    def js(obj):
        return json.dumps(obj, separators=(',', ':'), allow_nan=False).replace('<', r'\u003c')
    dest.write_text(template.replace('/*SUMMARY*/', js(summary)).replace('/*DATA*/', js(data)),
                    encoding='utf-8')
