"""Six fixed views of independent full-scene reconstructions. No runtime editing claim."""
from phone import *
import secrets
MODES=('base','remove','move','rebuild','paint','undo','redo','reject')
def capture_set(tag,p,q,arm,modes):
 require(p in (0,1) and q in (1,2) and arm in ('A','F'),'unsupported mode')
 require(set(modes)<=set(MODES) and modes and len(set(modes))==len(modes),'invalid or duplicate revisions')
 b=222
 with exclusive():
  gate(320)
  root=D/'frames/b222/dynamic'/slug(tag)
  root.mkdir(parents=True)
  pair,proof,meta=device(b,root/'before.json')
  require(load(D/'work'/('mix-'+proof.parent.name)/'mix.json')['args']['dynamic'],'no dynamic wiring')
  put(root/'plan.json',dict(at=now(),build=b,arm=arm,period=p,quality=q,mode='photos',lock=sha(proof/'valid.json'),modes=modes,script=sha(Path(__file__)),order=['old_front','old_back','move_front','move_back','rebuild_front','rebuild_back']))
  try:
   for i,mode in enumerate(modes,1):
    gate(310)
    dest=root/f'{i:02}-{mode}'
    dest.mkdir()
    label=f'D222-{p}-{q}-{arm}-{mode}-'+secrets.token_hex(7)
    args=['--duo','photos','--quality',str(q),'--dynamic219',mode,'--run',label,'--only-period',str(p),'--experiment219',arm]
    require(pair==confirm(b,dest/'before.json'),'USB mismatch')
    put(dest/'run.json',dict(build=b,start=time.time(),mode='photos',run=label,arm=arm,period=p,quality=q,weather=0,model='Arc07',dynamic219=mode,lock=sha(proof/'valid.json'),args=args,ids=[f'DYN-{n:02}' for n in range(1,7)]))
    print(now(),label,flush=True)
    with launch(pair[0],dest/'launch.log',args,175)as wait:
     log=wait(r'^Duo done rows=\d+ interrupted=(?:true|false)')
     require(re.search(r'^Duo done rows=6 interrupted=false',log,re.M) and 'DYNPHOTO219 {' in log,'capture incomplete')
     export(pair[0],label,dest/'data')
    require(pair==confirm(b,dest/'after.json'),'device changed')
    heat=temperature(rows(dest/'data/flight.csv'),label)
    put(dest/'complete.json',dict(at=now(),run=label,hashes=tree(dest)))
    print('captured',mode,heat,flush=True)
    require(set(v.name for v in (dest/'data').iterdir())=={'flight.csv','route218.csv','dynamic219.json'}|{f'DYN-{n:02}.png'for n in range(1,7)},'file set')
    a=load(dest/'data/dynamic219.json')
    require(a['run']==label and a['mode']==mode and a['q']==q and a['period']==p and len(a['frames'])==6,'wrong revision')
    t=rows(dest/'data/route218.csv')
    require(len(t)==6 and all(v['actual']==v['requested']==v['arm']==arm and v['library_sha256']==source_sha(meta,q,p,arm)for v in t),'wrong active shader')
  finally:park(b,root)
  put(root/'finished.json',dict(at=now(),runs=[sha(r)for r in sorted(root.glob('*/complete.json'))]))
if __name__=='__main__':
 parser=argparse.ArgumentParser()
 parser.add_argument('tag');parser.add_argument('period',type=int);parser.add_argument('quality',type=int);parser.add_argument('arm');parser.add_argument('edits',nargs='+',choices=MODES)
 a=parser.parse_args()
 capture_set(a.tag,a.period,a.quality,a.arm,a.edits)
