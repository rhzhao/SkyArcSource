"""Summarise raw same-view differences inside pre-registered K06 regions.
Does not attempt image alignment or generate a modified reference image.
"""
from projection222 import *
from quality import rgb,peak
from dyn_take import MODES
PLAN=D/'rolls/proj222A'
def predictions():
 cfg=load(PLAN/'plan.json')
 require(all(sha(Path(k))==s for k,s in cfg['inputs'].items()) and sha(K/'projection222.py')==cfg['reader'] and sha(PLAN/'expected.csv')==cfg['table'],'prediction identity')
 ps=rows(PLAN/'expected.csv')
 require(len(ps)==6,'views')
 for i,r in enumerate(ps):
  m=masks(i)
  require({k:str(v)for k,v in row(i,m).items()}==r,'nominal projection drift')
  yield i,m
def entered(mode,i):
 if mode in ('base','undo','reject','paint'):return i//2==0
 if mode=='rebuild':return i//2==2
 return mode in ('move','redo')and i//2==1
def zones(i,m,p):
 tri,pts,mask,core,pcore,sh=m
 all_paint=np.zeros_like(mask)
 for z in pts[extract()[1]]:
  for v,a,b,t in samples(*z):all_paint[v]|=t
 return {'core':core,'body':mask,'paint_full':all_paint,'paint_core':pcore,
         'ground_proxy':sh[p],'off_both':~(mask|sh[p])}
def locate(d,tag):
 # Independent of whether the higher-level tools returned success. No upgrade of their grade.
 pred=load(PLAN/'plan.json')
 key=load(d/'checked.json')
 require(d.parent==D/'images/b222' and sha(d/'pixels.csv')==key['files']['pixels.csv'],'unknown pixels table')
 data=rows(d/'pixels.csv')
 require(data,'incomplete pixels')
 frames={}
 for edit in MODES:
  p=d/(edit+'.json')
  if not p.exists():continue
  require(sha(p)==key['files'][p.name],'receipt changed')
  rec=load(p)
  require(rec['mode']==edit and rec['build']==222 and rec['complete_checked'] and len(rec['frames'])==6,'partial capture')
  frames[edit]=rec
 out=D/'images/b222'/slug(tag);out.mkdir(exist_ok=False)
 results=[];summary=[];blocked=[]
 for i,m in predictions():
  name=f'DYN-{i+1:02}';p=frames['base']['period'];sel=zones(i,m,p)
  for z in data:
   if z['id']!=name:continue
   ta,tb=z['source_edit'],z['edit']
   capture=frames[tb];frame=capture['frames'][i]
   require(capture['period']==p and capture['run']==z['b_run'] and frame['file']==name+'.png' and z['pose_sha']==frame['pose_sha256'] and
           frame['label']==z['view']==NAMES[i] and frame['sha256']==sha(Path(z['b_path'])),'row mismatch')
   require(int(z['period'])==p and z['arm']==capture['arm'] and z['q']=='1','configuration')
   a=Path(z['a_path']);b=Path(z['b_path'])
   for fp,run in [(a,z['a_run']),(b,z['b_run'])]:
    c=load(fp.parent.parent/'complete.json')
    require(fp.name==name+'.png' and c['run']==run and c['hashes']['data/'+fp.name]==sha(fp),'raw signature')
   error=float(np.max(np.abs(logged(m[0],frame)-m[1])))
   require(math.isfinite(error) and error<2,'disagreement on projection')
   diff=np.abs(rgb(a).astype('i2')-rgb(b).astype('i2'))
   n,hi,where=peak(diff);by_pixel=diff.max(axis=2)
   require((n,hi,where)==(int(z['changed']),int(z['peak']),z['where']),'nonreproducible difference')
   before=entered(ta,i);after=entered(tb,i)
   topic='restored' if z['purpose']!='intentional_edit' else ('leave'if before and not after else 'arrive'if after and not before else 'recolor' if tb=='paint'else 'secondary')
   h=dict(period=p,arm=z['arm'],source=z['source_arm'],mode=tb,view=z['view'],image=name,reference=ta,topic=topic,pose_sha=frame['pose_sha256'],error_px=round(error,5),a_path=str(a),b_path=str(b))
   item=dict(**h,pixels_changed=n,peak=hi,where=where)
   for place,bits in sel.items():
    vals=by_pixel[bits];nb=int(np.count_nonzero(vals));ng=int((vals>8).sum())
    results.append(dict(**h,zone=place,area=len(vals),changed=nb,over8=ng,max_diff=int(vals.max(initial=0)),absolute_sum=int(vals.sum())))
    item[place]=nb;item[place+'_over8']=ng
   if topic=='restored' and n:blocked.append((tb,name,'same-input mismatch'))
   if topic in ('arrive','leave') and item['core']==0:blocked.append((tb,name,'missing change on edited site'))
   summary.append(item)
 require(len(summary)==len(data),'photo numbering')
 output(out/'areas.csv',results);output(out/'locations.csv',summary)
 put(out/'summary.json',dict(reader=sha(Path(__file__)),prediction=pred['table'],data=sha(d/'pixels.csv'),checks=len(data),blocked=blocked,scope='localization only, not certification',files=tree(out)))
 print(tag,len(summary),'alerts',blocked[:12])
 if blocked:raise SystemExit(1)
def test():
 p=runpy.run_path(str(D/'jobs/01/R4dynB/I2/duo-dynamic.py'))
 results=[]
 for i,m in predictions():
  e,t,axes=camera(i)
  fr=dict(origin=list(ORIGIN),vp=p['projection']((e-ORIGIN).astype('f4').astype(float).tolist(),(t-ORIGIN).astype('f4').astype(float).tolist()))
  err=np.max(np.abs(logged(m[0],fr)-m[1]))
  require(err<2,'ideal calibration')
  f2=dict(origin=list(ORIGIN),vp=fr['vp'].copy());f2['vp'][12]+=.3
  require(np.max(np.abs(logged(m[0],f2)-m[1]))>2,'injected pose drift')
  for period in [0,1]:
   z=zones(i,m,period)
   require(not np.any(z['ground_proxy']&z['body']) and not np.any(z['core']&~z['body']) and not np.any(z['paint_core']&~z['core']),'zone overlap')
   require(sum(counts(z[k]) for k in ('body','ground_proxy','off_both'))==W*H,'not a partition')
   require(entered('base',i)==entered('undo',i)==entered('reject',i)==(i<2) and not entered('remove',i) and entered('redo',i)==entered('move',i)==(2<=i<4) and entered('rebuild',i)==(4<=i),'mode')
   results.append(dict(view=NAMES[i],period=period,projection_err=round(float(err),6),**{k:counts(v) for k,v in z.items()}))
 output(D/'rolls/proj222A/controls.csv',results)
 print('projections',len(results),'max',max(x['projection_err']for x in results))
if __name__=='__main__':
 if sys.argv[1:] == ['self-test']:test()
 else:locate(D/'images/b222'/slug(sys.argv[1]),sys.argv[2])
