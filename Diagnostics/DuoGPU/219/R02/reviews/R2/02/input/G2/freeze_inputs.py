"""Explicit, reproducible import only. Normal assembly never imports sibling code."""
from hashlib import sha256
from pathlib import Path
import difflib
import json
import runpy

EXPECTED = {
    'G3':'512588b4aed75e7462d78adf339f1eb8fa837fb55f8fd3dd43a3f7e14014eee2',
    'M3':'96e544bd2934b63b813849a297841d0a60de433424aec8d008f09b744bfcbf05',
}
NAMES = ('hardware','daylight','clear_dusk','nocturnal','night')


def freeze():
    root=Path(__file__).resolve().parent
    patches={}
    for name,sha in EXPECTED.items():
        f=root.parent/name/'patch.py'
        if sha256(f.read_bytes()).hexdigest()!=sha:
            raise ValueError(f'{name} has changed, refuse implicit update')
        patches[name]=runpy.run_path(str(f))
    g3=patches['G3']
    published=json.loads((root.parent/'G3/g3.json').read_text())
    db={'patches':EXPECTED,'lib':{},'chunks':{}}
    for idx,name in enumerate(NAMES,1):
        base=(root.parents[3]/f'baseline/A1/{name}.metal').read_text()
        key=sha256(base.encode()).hexdigest()
        outputs={k:patches[author]['transform'](base,'on') for k,author in [('G','G3'),('M3','M3')]}
        for arm in ('A','G'):
            for plane,tag in [('E','M5-ID'),('C','G3-MAT')]:
                code=arm+'-'+plane
                outputs[code]=g3['diagnostic'](base,arm,tag)
                if published[code][str(idx)] != sha256(outputs[code].encode()).hexdigest():
                    raise ValueError('G3 diagnostic output drift')
        record=db['lib'][key]={'id':idx,'name':name}
        src=base.splitlines(keepends=True)
        for arm,text in outputs.items():
            dst=text.splitlines(keepends=True)
            edits=[]
            for op,i,j,a,b in difflib.SequenceMatcher(None,src,dst).get_opcodes():
                if op=='equal':continue
                chunk=''.join(dst[a:b])
                ref=sha256(chunk.encode()).hexdigest()
                db['chunks'][ref]=chunk
                edits.append([i,j,ref])
            record[arm]={'edits':edits,'sha':sha256(text.encode()).hexdigest()}
    blob=json.dumps(db,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
    (root/'inputs.json').write_bytes(blob)
    print('inputs.json',len(blob),sha256(blob).hexdigest())


if __name__=='__main__':
    freeze()
