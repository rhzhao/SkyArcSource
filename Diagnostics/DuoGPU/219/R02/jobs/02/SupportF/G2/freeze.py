"""Explicit read-only intake from the frozen 221 support brief. Do not load other jobs."""
import csv
import hashlib
import io
import json
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parent
D = ROOT.parents[3]
REV = D/'reviews/R2/F1'
F1 = REV/'input/F1'
M = D/'reviews/measure'
PACKAGE = '844f4640fe1f8c8aa91bfbfe6081225b98e3ccc662a2c36fd8e116057e1cd4b7'
PARENT = 'd5eb7ebd2b49170f8c9e80f64e75ec150ebcf6fa472c2d98ebddde6e3f8ab669'
ASSIST = 'ce985fdb8cd705e00c6f9590fe94fd5436a81be8fd6fd870005acae5bbce0cb1'
NAMES = ('hardware','daylight','clear_dusk','nocturnal','night')
MODES = {'off':'A','split':'FS','on':'F'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path, digest):
    blob = path.read_bytes()
    if sha(blob) != digest or path.resolve()!=path:
        raise ValueError('untrusted file '+str(path))
    return blob.decode()


def save(name, text):
    out = ROOT/name
    if out.exists():
        if out.read_bytes()!=text.encode():
            raise ValueError('refuse replacing frozen '+name)
    else:
        with out.open('xb') as f:
            f.write(text.encode())
    print(name,sha(text.encode()))


def intake():
    manifest = {line[66:]:line[:64] for line in read(REV/'input.sha256',PARENT).splitlines()}
    table = read(M/'assist-221.csv',ASSIST)
    records = list(csv.DictReader(io.StringIO(table)))
    if len(records)!=15 or {(r['mode'],r['library']) for r in records}!={(k,n) for k in MODES for n in NAMES}:
        raise ValueError('incomplete support assignment')
    data = dict(package=PACKAGE, parent=PARENT, assist=ASSIST, libraries={}, edits={})
    for r in records:
        name, mode, arm = r['library'],r['mode'],r['arm']
        loc = f'{mode}/{name}.metal'
        if (r['source']!=str(F1/loc) or arm!=MODES[mode] or
            (r['build'],r['version'],r['package'],r['owner'],r['edition'])!=('221','0.10.32',PACKAGE,'F1','R2') or
            manifest['F1/'+loc]!=r['sha256']):
            raise ValueError('mismatched package, arm or source '+loc)
        target = read(F1/loc,r['sha256'])
        row = data['libraries'].setdefault(name,{})
        row[arm] = r['sha256']
        base = read(D/f'baseline/A1/{name}.metal',manifest[f'F1/off/{name}.metal'])
        if arm=='A':
            if target!=base:
                raise ValueError('off differs from A1')
            continue
        # Retain only the exact insertion. Both the untouched common landscape
        # and the redirected facade call are checked when rebuilding.
        marker = 'struct F1Surface {'
        original = '\nmetal::float4 landscape(\n'
        if target.count(marker)!=1 or target.count(original)!=1:
            raise ValueError('ambiguous F1 boundary')
        added = target[target.index(marker):target.index(original)]
        key = sha(added.encode())
        data['edits'][key] = added
        row[arm+'_insert'] = key
    save('arms.json',json.dumps(data,sort_keys=True,separators=(',',':'))+'\n')
    runs=read(D/'rolls/screen1/runs.csv','c1923ece08ea1028040c66d685044266032bbfccb89afab15821aa2039c889e9')
    hist=Counter()
    for r in csv.DictReader(io.StringIO(runs)):
        if r['build']!='221':
            continue
        lib=NAMES[int(r['library'])-1]
        if (r['lock']!=PACKAGE or r['arm']!=r['origin'] or
                r['lib_sha']!=data['libraries'][lib][r['arm']]):
            raise ValueError('sealed run provenance mismatch')
        hist[r['p'],lib,r['arm']]+=1
    print('screen1 Build 221 only, source checks only',sorted(hist.items()))
    entry=read(D/'rolls/entry1/medians.csv','304070d3091b2a4f971e3c5d833a57f9f6573d0d4219011e2895deea51ee23e1')
    for r in csv.DictReader(io.StringIO(entry)):
        if r['window'] in ('entry','settle','opening','worst','dome'):
            print('entry1 A only',r['window'],r['period'],'uploaded/frames',r['upload_frames'],r['n'])


if __name__=='__main__':
    intake()
