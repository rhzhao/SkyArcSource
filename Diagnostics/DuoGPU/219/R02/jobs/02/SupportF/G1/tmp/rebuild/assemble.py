"""One-time offline export. Reads sealed inputs only. Outputs next to this file."""
from pathlib import Path
from hashlib import sha256
from difflib import unified_diff
import csv
import json

from patch import F, PACKAGE, PARENT, transform, restore

HOME = Path(__file__).resolve().parent
ASSIST = 'ce985fdb8cd705e00c6f9590fe94fd5436a81be8fd6fd870005acae5bbce0cb1'
MODES = {'off':'A','split':'FS','on':'F'}


def check(ok, what):
    if not ok:
        raise ValueError(what)


def digest(data):
    return sha256(data).hexdigest()


def seal(root):
    review = root/'reviews/R2/F1'
    parent = review/'input/F1'
    manifest = review/'input.sha256'
    check(digest(manifest.read_bytes())==PARENT==json.loads((review/'intake.json').read_bytes())['manifest'],
          'wrong R2 freeze')
    indexed = {name:ref for ref,name in (line.split('  ',1) for line in manifest.read_text().splitlines())}
    assist = root/'reviews/measure/assist-221.csv'
    check(digest(assist.read_bytes())==ASSIST,'changed assignment')
    with assist.open() as stream:
        records = list(csv.DictReader(stream))
    check(len(records)==15 and {(r['mode'],r['library']) for r in records}==
          {(mode,key) for mode in MODES for key in F},'incomplete set')
    sources = {}
    for r in records:
        mode,key = r['mode'],r['library']
        file = parent/mode/(key+'.metal')
        check((r['owner'],r['edition'],r['arm'],r['build'],r['version'],r['package'])==
              ('F1','R2',MODES[mode],'221','0.10.32',PACKAGE), 'package provenance')
        check(Path(r['source']).parts[-6:]==file.parts[-6:],'source attribution')
        raw = file.read_bytes()
        check(digest(raw)==r['sha256']==indexed[str(file.relative_to(review/'input'))],'source '+key)
        if mode=='on':
            check(r['sha256']==F[key],key)
            sources[key]=raw.decode()
    inventory = parent/'evidence/face_inventory.csv'
    check(digest(inventory.read_bytes())==indexed['F1/evidence/face_inventory.csv'],'inventory')
    return sources,records,inventory


def counts(inventory):
    with inventory.open() as stream:
        faces=list(csv.DictReader(stream))
    rows=[]
    for code in (24,25,26,27,28,46,48,31,32,37,63):
        hit=[r for r in faces if int(r['k'])==code]
        rows.append([code, *[sum(int(r[k]) for r in hit) for k in ('faces','triangles','gate_count','dome_count')],
                     '|'.join(Path(r['source']).name+'#'+r['dome_witness_0'] for r in hit if r['dome_witness_0'])])
    rows.append(['TOTAL_ALL_K',*[sum(int(r[k]) for r in faces) for k in ('faces','triangles','gate_count','dome_count')],''])
    return rows


def write_new(file,text):
    with file.open('x') as f:
        f.write(text)


def diff(s,t,name):
    return ''.join(unified_diff(s.splitlines(True),t.splitlines(True),fromfile='a/'+name,tofile='b/'+name))


def export(root):
    sources,records,inventory=seal(root)
    variants={}
    changes=[]
    delta=[]
    hashes=[]
    for key,src in sources.items():
        name=key+'.metal'
        data={mode:transform(src,mode) for mode in MODES}
        check(transform(src)==src and all(restore(s)==src for s in data.values()), 'inverse '+key)
        for mode,output in data.items():
            rel=mode+'/'+name
            variants[rel]=output
            hashes.append(digest(output.encode())+'  '+rel+'\n')
        changes.append(diff(src,data['on'],name))
        delta.append(diff(data['split'],data['on'],name))
    for mode in MODES:
        (HOME/mode).mkdir()
    for rel,output in variants.items():
        write_new(HOME/rel,output)
    write_new(HOME/'variants.sha256',''.join(hashes))
    write_new(HOME/'minimal.patch',''.join(changes))
    write_new(HOME/'split-to-on.patch',''.join(delta))
    write_new(HOME/'parent.json',json.dumps(dict(freeze=PARENT,assignment=ASSIST,
              inventory=digest(inventory.read_bytes()),libraries=records),indent=2)+'\n')
    with (HOME/'faces.csv').open('x',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['k','faces','triangles','gate','dome','dome_first_face'])
        w.writerows(counts(inventory))


if __name__=='__main__':
    export(Path.cwd())
