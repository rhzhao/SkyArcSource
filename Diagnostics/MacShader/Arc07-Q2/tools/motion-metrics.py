"""Exact nonzero temporal residual vs. F. It is not a human flicker detector."""
from audit import *
def lanes(series):
 b=batch(series,1);assert all(d['seq'] and d['read'] for d in b)
 assert b[0]['tag']==b[-1]['tag'] in ('F','XF')
 out=[];sums=[]
 for d in b[1:]:
  prior=prev=None;acc=[];priorhash=None;repeated=0
  for x in d['formal']:
   sn=int(x['serial']);assert prev is None or sn==prev+1
   ref=read(frame(b[0],x)).astype(np.int16);last=read(frame(b[-1],x)).astype(np.int16)
   actual=read(frame(d,x)).astype(np.int16)
   h=sha(frame(d,x));repeated+=int(h==priorhash);priorhash=h
   residual=actual-ref
   changed=np.any(residual,axis=2)
   extra=(actual-np.clip(actual,np.minimum(ref,last),np.maximum(ref,last)))
   rec=dict(batch=series,run=d['name'],tag=d['tag'],frame=sn,changed=int(changed.sum()),outside=int(np.any(extra,axis=2).sum()),max_delta=int(np.max(np.abs(residual))),delta_steps=None,peak_step=None,steps_ge8=None,steps_ge32=None,persist=None,sign_flip=None)
   if prior is not None:
    step=np.max(np.abs(residual-prior),axis=2)
    rec.update(delta_steps=int(np.count_nonzero(step)),peak_step=int(step.max()),steps_ge8=int((step>=8).sum()),steps_ge32=int((step>=32).sum()),persist=int((changed&np.any(prior,axis=2)).sum()),sign_flip=int(np.any(((prior<0)&(residual>0))|((prior>0)&(residual<0)),axis=2).sum()))
   prior=residual;prev=sn;acc.append(rec);out.append(rec)
  sm=lambda k:sum(r[k] or 0 for r in acc)
  sums.append(dict(batch=series,run=d['name'],tag=d['tag'],frames=len(acc),different=sum(r['changed']>0 for r in acc),repeated=repeated,pixels=sm('changed'),outside=sm('outside'),max_frame=max(r['changed'] for r in acc),peak=max(r['max_delta'] for r in acc),transitions=len(acc)-1,changed_steps=sm('delta_steps'),peak_step=max(r['peak_step'] or 0 for r in acc),steps_ge8=sm('steps_ge8'),steps_ge32=sm('steps_ge32'),persistent=sm('persist'),sign_flip=sm('sign_flip')))
 outcsv(A/(series+'-steps.csv'),out);outcsv(A/(series+'-motion.csv'),sums)
 print(series,len(sums),'motion series analyzed')
if __name__=='__main__':
 for n in sys.argv[1:]:lanes(n)
