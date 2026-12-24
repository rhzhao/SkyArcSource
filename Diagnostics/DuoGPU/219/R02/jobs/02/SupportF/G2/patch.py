"""No app hooks. source() reconstructs read-only arm fixtures for the offline controls."""
from hashlib import sha256
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
A1 = ROOT.parents[3]/'baseline/A1'
PIN = 'c175381659cf850b71d3f8eee65be3ee968b30de8ad4a9492cf17a174d7c6649'
PASS = {'37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd',
        '799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9'}


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def digest(s):
    return sha256(s.encode()).hexdigest()


def registry():
    blob=(ROOT/'arms.json').read_bytes()
    require(sha256(blob).hexdigest()==PIN,'221 arm registry drift')
    return json.loads(blob)


def once(s,old,new):
    require(s.count(old)==1,'anchor count for '+old[:60])
    return s.replace(old,new)


def apply(root):
    return []


def transform(src,mode='on'):
    require(mode in ('off','split','on'),'invalid mode')
    require(digest(src) in PASS|{x['A'] for x in registry()['libraries'].values()},'untrusted A1')
    return src


def source(base,arm):
    db=registry()
    row=next((v for v in db['libraries'].values() if digest(base)==v['A']),None)
    require(row is not None and arm in ('A','FS','F'),'require pristine frozen RT library and A/FS/F')
    if arm=='A':
        return base
    mode={'F':'on','FS':'split'}[arm]
    marker='\nmetal::float4 landscape(\n'
    header='// language: metal2.4\n'
    s=once(base,marker,'\n'+db['edits'][row[arm+'_insert']]+marker)
    entry=s.index('\nfragment facade_fsOutput facade_fs(\n')
    end=s.index('\n}',entry)
    s=s[:entry]+once(s[entry:end],'= landscape(', '= f1_landscape(')+s[end:]
    s=once(s,header,header+'// duo219 F1 '+mode+'\n')
    require(digest(s)==row[arm],'arm reconstruction mismatch')
    return s
