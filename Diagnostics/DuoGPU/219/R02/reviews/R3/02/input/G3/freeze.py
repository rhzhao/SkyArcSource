"""Generate byte-locked sources and minimal A1 edits. Never replace drift."""
from pathlib import Path
from hashlib import sha256
from difflib import unified_diff, SequenceMatcher
import json
import sys
import patch

JOB = Path(__file__).resolve().parent
D = JOB.parents[3]
A1 = D / 'baseline/A1'
PLANES = ('A-E', 'G-E', 'A-C', 'G-C')
MODES = (('off','A'), ('split','GCS3'), ('on','GC3'))


def digest(data):
    return sha256(data.encode() if isinstance(data,str) else data).hexdigest()


def save(name, text):
    path = JOB / name
    if JOB not in path.resolve().parents or path.resolve()!=path:
        raise ValueError("redirected review output")
    path.parent.mkdir(parents=True,exist_ok=True)
    data = text.encode()
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError("frozen output changed: " + str(path))
    else:
        with path.open('xb') as f:
            f.write(data)


def diff(a, b, left, right):
    return ''.join(unified_diff(a.splitlines(True), b.splitlines(True), left, right, n=3))


def registry(name, data):
    text = json.dumps(data,indent=1 if 'deltas' in name else 2) + '\n'
    save(name,text)
    print(name,digest(text))


def production():
    sha = digest((JOB/'patch.py').read_bytes())
    print('patch.py',sha)
    prod = {tag:{} for mode,tag in MODES}
    for i,name in enumerate(patch._RT,1):
        a = (A1/name).read_bytes().decode()
        for mode,tag in MODES:
            s = patch.transform(a,mode)
            prod[tag][str(i)] = digest(s)
            if s != a:
                save('full/'+tag+'/'+name,s)
                save('diff/'+tag+'/'+name+'.diff', diff(a,s,'A/'+name,tag+'/'+name))
        save('diff/GC3-from-GCS3/'+name+'.diff',
             diff(patch.transform(a,'split'),s,'GCS3/'+name,'GC3/'+name))
    registry('gc3_production.json',{'patch':sha,'production':prod})


def planes():
    import probe
    sha = digest((JOB/'probe.py').read_bytes())
    print('probe.py',sha)
    data = {'adapter_sha256':sha, 'lines':{}, 'edits':{}}
    hashes = {k:{} for k in PLANES}
    for i,name in enumerate(patch._RT,1):
        a = (A1/name).read_bytes().decode()
        for plane, dest in hashes.items():
            s = probe.diagnostic(a,plane[0],'M5-ID' if plane[-1]=='E' else 'G3-MAT')
            dest[str(i)] = digest(s)
            save('diagnostic/GC3/'+plane+'/'+name, s)
            lines, output, ops = a.splitlines(True), s.splitlines(True), []
            for op,l,r,u,v in SequenceMatcher(None,lines,output).get_opcodes():
                if op == 'equal':
                    continue
                part = ''.join(output[u:v])
                code = digest(part)
                data['lines'][code] = part
                ops.append([l,r,code])
            for l,r,code in reversed(ops):
                lines[l:r] = [data['lines'][code]]
            if ''.join(lines) != s:
                raise ValueError('plane delta mismatch')
            data['edits'].setdefault(plane,{})[str(i)] = ops
    registry('gc3_deltas.json',data)
    registry('gc3.json',hashes)


if __name__ == '__main__':
    production()
    if sys.argv[1:] == ['--planes']:
        planes()
