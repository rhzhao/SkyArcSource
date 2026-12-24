"""Read frozen fixtures. Write isolated synthetic examples only, never an existing receipt."""
from pathlib import Path
import csv,hashlib,json,re,runpy,shutil,zlib

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
V7,V8,V9=(HERE.parent/v for v in ('v7','v8','v9'))
S7=V7/'samples/v7'
S9=V9/'samples'
NE=ROOT/'review/e1-v9-neon'
E2=ROOT/'jobs/E2/final'
ARCHIVE=ROOT.parents[1]/'228/F406'
SEALS={V7:'0ff7db081170d2c5fc169447995eb0c20ea05a5cfb5d300c1957b99ff2ae8065',
       V8:'b63816be34209b85245ce4a66977aa79e499f832cb4900835804c0ca0545f21b',
       V9:'6e05a21b4cf466f17edd8ca2d1966a57b83c4bc7633db11e0f4e889d4442dc3c',
       E2:'6ed9622abe7fff15cc029cac13a1e5507283ddef1582467f663eceef26811a5c'}
NE_PINS={'report.md':'bd613225b697d62615b09bfceec5c823631adaf42d4776ae3cf03b67f34251c6',
         'verify_v9_results.json':'b5f884be141f803248534144bf2e09055ba7b48e88e3de19cdbde2e909e3e888',
         'verify_v9_extra_results.json':'89601ede96ee4aecd1846a6c8180707a4323749209292352e301e54daef9253c',
         'verify_v9_neon.py':'671c50b03de7ca47ec319ca08e2073ecf42de055f12fc7278d547bacb534d958',
         'verify_v9_extra.py':'69a4d591d7b039252b260bbe7fa9e98c01819488374f85d574167e2b6ed504d3'}
SCOPE_SHA='bae1a4eba2f53f64a0d24f1b67c31e4d51e7a7f307a37d73bb6f23dec2e0a2a2'
HISTORY_SHA='efdd857e1ef868fb1a4ad3a08995912100ae682fde519665641c516d8a76d656'
def need(value,msg):
    if not value:raise ValueError(msg)
def sha(p):
    need(p.resolve()==p and p.is_file() and p.stat().st_nlink==1,'Invalid file '+str(p))
    return hashlib.sha256(p.read_bytes()).hexdigest()
def match(path,digest):
    need(sha(path)==digest,'Input changed '+str(path))
    return path
def listing(path,digest):
    pairs=[x.split('  ',1) for x in match(path,digest).read_text().splitlines()]
    data={k:v for v,k in pairs}
    need(len(data)==len(pairs) and data,'Incomplete manifest')
    return data
PINS={p:listing(p/'handoff.sha256',d) for p,d in SEALS.items()}
def pinned(p):
    root=next(root for root in PINS if root in p.parents)
    return match(p,PINS[root][p.relative_to(root).as_posix()])
for k,d in NE_PINS.items():match(NE/k,d)
for k in ('report.md','v9.py','v9.json'):pinned(E2/k)
for k in ('compare232.py','collect232.py','chronology232.py','uniforms232.py','route230.json'):pinned(V9/k)
pinned(S7/'duo-nora.py');pinned(S7/'SYNTHETIC-ONLY-BUNDLE.json')
M=runpy.run_path(str(V9/'compare232.py'))
C=M['COLLECT']
K=C['CLOCK']
N=C['pinned'](S7/'duo-nora.py',C['VALIDATOR_SHA'],'FN')
def read(p):return N['strict232'](p.read_text())
def read_lines(p):return [N['strict232'](x) for x in p.read_text().splitlines()]
def table(p):
    with p.open() as stream:return list(csv.DictReader(stream,strict=True))
def walls(p):return K['bounds'](*(read(p/(s+'.json')) for s in ('before','spec','ended','after')))
SCOPE=read(match(HERE/'fixture-scope.json',SCOPE_SHA))
DAY=SCOPE['groups']['day']
DUSK=SCOPE['groups']['dusk']
TIMING='TEST-TIMING-OFF'
BUNDLE=read(pinned(S7/'SYNTHETIC-ONLY-BUNDLE.json'))
need(SCOPE['synthetic'] is True and K['seal'](BUNDLE)==C['TEST_BUNDLE_SHA'] and
     (K['SIMILAR_TICKS'],K['REPEAT_PERCENT'],K['SPEC_LAG_US'],K['COOLDOWN'])==(10000,90,1000000,180000000),
     'Unexpected v9 profile')
def inputs():
    return dict(prior_manifests={str(p.relative_to(ROOT)):d for p,d in SEALS.items()},
                neon=NE_PINS,fixture_scope_sha256=SCOPE_SHA,history_table_sha256=HISTORY_SHA,
                validator_sha256=C['VALIDATOR_SHA'],v9_collector_sha256=M['COLLECT_SHA'],
                modules={k:PINS[V9][k] for k in ('compare232.py','collect232.py','chronology232.py','uniforms232.py','route230.json')})
def historical_inputs():
    need(M['HISTORY_ROOT']==ARCHIVE,'Unexpected history path')
    path=ARCHIVE/'results/r5-day-F_r5-day-FT.json'
    data=read(match(path,HISTORY_SHA))['shots']
    archived=listing(V8/'photos228-230.sha256',PINS[V8]['photos228-230.sha256'])
    check={}
    for name in ('r4-day-F','r5-day-F','r5-day-FT'):
        run=ARCHIVE/'runs'/name
        record=match(run/'record.json',archived[name+'/record.json'])
        elements=read(record)['hashes']
        files=['flight.csv','nora.csv'] if name=='r4-day-F' else [row[0] for row in data]
        for key in files:match(run/'data'/key,elements['data/'+key])
        check[name]=dict(record_sha256=sha(record),payload={k:elements['data/'+k] for k in files})
    for name,f,ft,count in data:
        need(f==check['r5-day-F']['payload'][name] and ft==check['r5-day-FT']['payload'][name],'History differs')
    return check

def source(name):
    need(name in [*DAY,*DUSK,TIMING,'TEST-DAY-ONE-PIXEL-F','TEST-DAY-ONE-PIXEL-FN'],'Unsupported synthetic source')
    folder=(S9 if name in [*DUSK,TIMING] else S7)/name
    doc=read(pinned(folder/'record.json'))
    need(doc['synthetic'] is True and C['hashes'](folder)==doc['hashes'] and
         read(folder/'spec.json')['synthetic'] is True,'Not the frozen synthetic folder')
    return folder
def options(ledger):
    return dict(bundle=BUNDLE,approved_bundle_sha256=C['TEST_BUNDLE_SHA'],validator=S7/'duo-nora.py',
                validator_sha256=C['VALIDATOR_SHA'],expected_pin='0'*64,debits=ledger,ledger_sha256=K['seal'](ledger))
def blocked(r):
    need(r.get('synthetic') is True and r.get('assessment')=='indeterminate' and
         all(r.get(k) is False for k in ('grant_timing','identity_verified','source_authenticated',
                 'device_repeat_authenticated','install_permitted')),'Unexpected status')
    if 'pairs' in r:need(r['repeat_F_checked'] is False,'Unexpected repeat assertion')
def metadata(folder,ordinal):
    spec=read(folder/'spec.json');end=read(folder/'ended.json')
    need(spec.get('synthetic') is True and end.get('synthetic') is True,'Only test data may form an example')
    return dict(name=folder.name,ordinal=ordinal,spec=sha(folder/'spec.json'),at=spec['at'],
                ended={k:end[k] for k in ('at','epoch')},outcome='exported',snapshot_sha256=K['seal'](C['hashes'](folder)))
def ledger_for(folders):return [metadata(p,i) for i,p in enumerate(folders,1)]

class Output:
    """Confine every creation to one new, private subdirectory of close/."""
    def __init__(self,name):
        need(re.fullmatch(r'day|chain|tmp/[a-z][a-z0-9_-]{0,45}',name),'New test folder required')
        self.root=HERE/name
        need(self.root.resolve()==self.root,'Linked output')
        self.root.mkdir()
    def owned(self,path):
        need(self.root in path.parents and path.resolve()==path,'Output escaped private directory')
        if path.exists():need(path.is_file() and path.stat().st_nlink==1,'Unexpected output type')
        return path
    def put(self,p,doc):
        self.owned(p).write_text(json.dumps(doc,sort_keys=True,indent=2,allow_nan=False)+'\n')
    def lines(self,p,items):
        self.owned(p).write_text(''.join(json.dumps(x,separators=(',',':'),allow_nan=False)+'\n' for x in items))
    def csv(self,p,rows):
        with self.owned(p).open('w',newline='') as stream:
            w=csv.DictWriter(stream,rows[0],lineterminator='\n')
            w.writeheader();w.writerows(rows)
    def change(self,p,**fields):
        doc=read(p);doc.update(fields);self.put(p,doc)
    def copy(self,tag,name,original=None,renamed=None):
        folder=source(name) if original is None else original
        if original is not None:need(self.root in folder.parents and folder.resolve()==folder,'Foreign sample')
        new=self.owned(self.root/tag/(renamed or name))
        shutil.copytree(folder,new,ignore=shutil.ignore_patterns('record.json'))
        need(read(new/'spec.json').get('synthetic') is True,'Unexpected source')
        return new
    def inner(self,f):
        data=f/'data';p=data/'nora219.json';doc=read(p)
        need(doc.get('synthetic') is True and '-TEST-' in doc['run'] and
             read(f/'spec.json').get('synthetic') is True,'Synthetic copies only')
        for key in doc['files_crc32']:
            path=self.owned(data/key)
            doc['files_crc32'][key]=f'{zlib.crc32(path.read_bytes()):08x}'
            if 'files_sha256' in doc:doc['files_sha256'][key]=sha(path)
        self.put(p,doc)
        if doc['mode']=='nora-photos':
            log=self.owned(f/'launch.log')
            lines=log.read_text().splitlines()
            need(lines[0].startswith('SYNTHETIC OFFLINE FIXTURE.') and
                 sum(v.startswith('Duo232 manifest ') for v in lines)==1,'Not an isolated copy')
            updated='Duo232 manifest run='+doc['run']+' sha256='+sha(p)
            log.write_text('\n'.join(updated if x.startswith('Duo232 manifest ') else x for x in lines)+'\n')
    def receipt(self,f,ledger):
        need(self.root in f.parents and not (f/'record.json').exists(),'Do not replace a receipt')
        result=C['check'](f,**options(ledger))
        blocked(result)
        self.put(f/'record.json',dict(result,hashes=C['hashes'](f)))
        return result
    def comparison(self,folders,ledger):
        need(all(self.root in f.parents for f in folders),'Use private samples only')
        result=M['compare'](folders,**options(ledger))
        blocked(result)
        return result
