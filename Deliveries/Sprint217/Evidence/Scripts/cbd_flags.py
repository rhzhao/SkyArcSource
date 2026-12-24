"""Keep the complement intersection, bound discordant channels, don't infer exact ties."""
from cbd_read import *
def flags_report():
 cases=[]
 for pfx in ['MixCBD2','MixCBD3']:
  paths=[D/'nora'/f'{pfx}{tag}-1-1-strip-mask' for tag in ('','R')]
  validate(paths)
  def decode(image):
   a=image.astype('i2');d=(a-22+7)//14;g,k,f=np.moveaxis(d,2,0)
   valid=(np.abs(a-(d*14+22))<=2).all(axis=2)&(g>0)&(g<=(11 if pfx=='MixCBD2' else 12))&(k>=0)&((k<=4)|((k>=7)&(k<=9)))&(f>=0)&(f<=15)&((k!=0)|(f==0))
   return valid,g,k,f
  for name in sorted(p.name for p in paths[0].glob('frame-*.png')):
   a,b=[read(p/name) for p in paths]
   changed=np.any(a!=b,axis=2)
   x,g,k,f=decode(a);y,h,l,o=decode(255-b)
   both=changed&x&y
   label=both&(g==h)&(k==l)
   agree=label&(f==o)
   def count(x):return int(np.count_nonzero(x))
   fno=int(name[6:10])
   record=dict(series=pfx,frame=fno,changed=count(changed),strict=count(agree),flag_only=count(label&(f!=o)),flip_id_bit_only=count(label&((f^o)==2)),winner_or_weight=count(both&(g==h)&(k!=l)),group_change=count(both&(g!=h)),one_or_neither=count(changed&~both),lake_city_strict=count(agree&(g==1)&(k%5==3)),lake_city_same_label=count(label&(g==1)&(k%5==3)),id_bit_a=count(label&((f&2)>0)),id_bit_b=count(label&((o&2)>0)))
   assert record['changed']==sum(record[key] for key in ['strict','flag_only','winner_or_weight','group_change','one_or_neither'])
   if pfx=='MixCBD2' and fno==264:
    assert label[377,921] and (f^o)[377,921]==2
   cases.append(record)
  sel=[c for c in cases if c['series']==pfx]
  assert len(sel)==81
  print(pfx,{k:sum(r[k] for r in sel) for k in sel[0] if k not in ['frame','series']},flush=True)
 save('cbd-flags.csv',cases)
if __name__=='__main__':flags_report()
