"""Reproduce local pins from the frozen proof and received originals. Stdout only."""
from hashlib import sha256
from pathlib import Path
import json, re

def sha(path):
    return sha256(path.read_bytes()).hexdigest()

def load(path):
    return json.loads(path.read_bytes())

def make(root):
    apple = root/'packages/dev221c/proof/src/graphics/src/apple'
    gp = apple/'gp219.rs'
    tables = {}
    for key, n, ref, body in re.findall(rb'\("([AG]-[EC])",(\d),"([a-f0-9]{64})",r###"(.*?)"###\)',gp.read_bytes(),re.S):
        if sha256(body).hexdigest()!=ref.decode():
            raise ValueError('embedded source changed')
        tables.setdefault(key.decode(),{})[int(n)] = ref.decode()
    if len(tables)!=4 or any(set(v)!=set(range(1,6)) for v in tables.values()):
        raise ValueError('incomplete proof')
    paths = ['images/b221/splitG.csv','images/b221/splitDiff1/maps.csv','images/b220/gi01.csv']
    pins = {'tables':tables,'proof':sha(gp),'sources':{p:sha(root/p) for p in paths}}
    a = root/'frames/b221/images/nora01b/02-A-d0q1'
    pins['device'] = load(a/'before.json')['devicePin']
    pins['A'] = {i['id']:i['sha256'] for i in load(a/'data/nora219.json')['lab']['libs'].values()}
    pins['GS'] = {n:sha(apple/'bench219/GS'/f'{lib}.metal')
                  for n,lib in enumerate(('hardware','daylight','clear_dusk','nocturnal','night'),1)}
    pins['old']={}
    for key in tables:
        a = root/'frames/b220/images'/('ep'+key.replace('-',''))/'01-GP-d1q1'
        pins['old'][key]={i['id']:i['sha256'] for i in load(a/'data/nora219.json')['lab']['libs'].values()}
    return pins

if __name__=='__main__':
    print(json.dumps(make(Path.cwd()),sort_keys=True,indent=2))
