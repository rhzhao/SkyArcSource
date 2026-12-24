from pathlib import Path
import hashlib
here=Path(__file__).resolve().parent
def get(name,h):
 s=(here.parent/'norm6'/name).read_bytes()
 assert hashlib.sha256(s).hexdigest()==h
 return s.decode()
def fix(a,b,n=1):
 global t
 assert t.count(a)==n,(a,n,t.count(a))
 t=t.replace(a,b)
t=get('inspect_normals.py','849d6fa0fc30cbe4d8de0b7e27c18bee6a67fd46ebc4b8f8ce0073710e318392')
fix("output=A/('norm6-'","output=A/('n6final-'")
fix("above_1e5","above_1e_minus_5",4)
fix("""out[:h//2*2]=changed.repeat(2,0).repeat(2,1)
 return out""","""out[:h//2*2]=changed.repeat(2,0).repeat(2,1)
 # 3 = pixel is unstamped, regardless of the other three corners.
 out[(k & 0x7fffffff)==0]=3
 return out""")
fix("[[0,0,1,1],[0,0,1,1],[2,2,2,2]]","[[0,0,3,3],[0,0,3,1],[2,2,2,2]]")
fix("def label_code(m,rel):","""def label_code(m,rel,u,v):
 if not (int(u)&0x7fffffff or int(v)&0x7fffffff):
  assert not m
  return 'no-stamp-both'""")
fix("value=label_code(delta[y,x],rel)","value=label_code(delta[y,x],rel,u[0],v[0])")
fix("('all-recorded-equal',1):1","('no-stamp-both',1):1")
fix("('receiver-equal-only',1):1","('no-stamp-both',1):1")
fix("def measure(i,j,group,total,writes,record):","""zones=('inside_diffs','mix_diffs','incomplete_diffs','class_shift_diffs','stamp_shift_diffs')
def zone_ids(a,b):
 # Must be symmetric. Class 3 is reserved for no stamp in group2().
 # A difference with two missing records is invalid. Key loss/gain has precedence.
 z=np.where(a==b,a,3)
 z=np.where((a==3)^(b==3),4,z)
 return np.where((a==3)&(b==3),255,z)
def aggregate(seq,t):
 available={r[t]!='' for r in seq}
 assert len(available)==1
 return (sum(r[t]>0 for r in seq),sum(r[t]for r in seq)) if True in available else ('','')
def measure(i,j,group,total,writes,record):""")
fix("'mix_diffs','inside_diffs','incomplete_diffs',*names","*zones,*names",2)
fix(" if not (changed|m).any():return res",""" if rel=='NN':res.update(dict.fromkeys(zones,0))
 if not (changed|m).any():return res""")
fix("""  for n,t in enumerate(('inside_diffs','mix_diffs','incomplete_diffs')):
   z=(quads[0]==n)&changed""","""  zid=zone_ids(*quads)
  for n,t in enumerate(zones):
   z=(zid==n)&changed""")
fix("sum(res[t] for t in ('inside_diffs','mix_diffs','incomplete_diffs'))","sum(res[t] for t in zones)")
fix("""    available=hint[t]!=''
    summary[t+'_pairs']=sum(r[t]>0 for r in Lk)if available else''
    summary[t+'_sum']=sum(r[t]for r in Lk)if available else''
    summary[t+'_union']=total[t]if available else''""","""    count,sm=aggregate(Lk,t)
    summary[t+'_pairs']=count
    summary[t+'_sum']=sm
    summary[t+'_union']=total[t]if count!='' else''""")
fix(" # no error threshold is a gate to hide data. Record identity and uncertainty, fail on invalid structure.", """ # Structural bounds. Preserve small numerical deviations in the full scan.
 a=z[:,4:7].astype('f8'); b=z[:,7:10].astype('f8')
 fp=np.maximum(.01,np.linalg.norm(np.abs(a)+np.abs(b),axis=1))
 assert np.all(np.abs(z[:,13]-fp)<=fp*.001)
 nl=np.linalg.norm(z[:,10:13].astype('f8'),axis=1)
 # The derived branch has an explicit cross-product floor, so zero length
 # is legitimate for exactly degenerate inputs. Keep those for inspection.
 ctor=(k[valid]>>31)==0
 assert np.all(np.abs(nl[ctor]-1)<=.001)
 assert np.all(nl[~ctor]<=1.001)
 suspect=(~ctor)&(nl<.999)
 if suspect.any():
  norm=np.linalg.norm(np.cross(b[suspect],a[suspect]),axis=1)
  assert np.all(norm<=1.001e-9)""")
fix("   m=raw[(raw[:,0]>>31)==1]", """   if mode=='N':
    g0=raw[(raw[:,0]!=0)&((raw[:,0]>>31)==0)]
    if len(g0):
     f=g0.view('<f4')[:,1:].astype('f8')
     nraw=f[:,9:12];v=f[:,13]
     turn=(v>=float(np.float32(53.9)))&(v<float(np.float32(60.1)))&((f[:,:3]*nraw).sum(axis=1)>0)
     nr=abs(np.linalg.norm(nraw,axis=1)-1)
     fp0=np.maximum(.01,np.linalg.norm(np.abs(f[:,3:6])+np.abs(f[:,6:9]),axis=1))
     fr=abs(f[:,12]-fp0)/fp0
     sums.update(nonderived=len(f),nonderived_flip_model=nz(turn),nonderived_not60=nz(((g0[:,0]>>24)&127)!=60),nonderived_length_above_1e_minus_5=nz(nr>1e-5),nonderived_fp_above_1e_minus_5=nz(fr>1e-5))
     for t,b in [('nonderived_length_err_max',nr),('nonderived_fp_err_max',fr)]:
      maxima[t]=max(maxima[t],float(np.max(b)))
   m=raw[(raw[:,0]>>31)==1]""")
fix("   assert sums['derived_scanned']==nz(derived)", """   assert sums['derived_scanned']==nz(derived)
   assert sums['nonderived']+sums['derived_scanned']==metric['facade']
   for t in ('nonderived','nonderived_not60','nonderived_flip_model','nonderived_length_above_1e_minus_5','nonderived_fp_above_1e_minus_5'):metric[t]=sums[t]
   for t in ('nonderived_length_err_max','nonderived_fp_err_max'):metric[t]=maxima[t]if sums['nonderived']else''""")
fix(" # End-to-end comparison path", """ for bit in (0,1):
  for idx,val in ((13,9999.),(12,100.),(12,0.)):
   z=x.copy()
   if not bit:z[0,0]&=0x7fffffff
   z[0,idx]=np.float32(val).view('u4')
   try:check_chunk(z,'N')
   except AssertionError:passed(True,'bad-length-or-fp-'+str((bit,idx,val)));continue
   raise AssertionError(idx)
 z=x.copy();z[0,1]=0x80000000
 passed(int(code_diff(x,z,'NN')[0])==4,'signed-zero-bytes')
 k0=np.array([0,1,2,1,0,3,1,3]);k1=np.array([0,1,2,0,2,0,3,3])
 passed((zone_ids(k0,k1)==[0,1,2,3,3,4,4,255]).all()and(zone_ids(k0,k1)==zone_ids(k1,k0)).all(),'symmetric-shift')
 for rel in ('NN','CC','CN','NC'):
  passed(label_code(0,rel,0,0)=='no-stamp-both'and label_code(0,rel,7,7)!='no-stamp-both','stamp-status-'+rel)
 # End-to-end comparison path""")
fix("""   for key in keys:index.pop(key)""","""   if rel=='NN':
    # Use precisely the same inputs in both positions, including the colour and raw attachments.
    plane=lambda key,t:images[0][t]
    index[keys[1]]=index[keys[0]].copy()
    eq=measure(*keys,rel,{},dict(events=write,rgba=write),Counter())
    passed(all(eq[t]==0 and aggregate([eq,rr],t)==aggregate([rr,eq],t)==(int(rr[t]>0),rr[t])for t in zones),'both-orders-zero-zones')
    # A change of neighbour changes the class of a still-stamped point.
    for h in images:h['a'][:2,:2,0]=0x20080001
    images[1]['a'][1,1,0]+=1
    images[0]['c'][0,0,2]=7
    index[keys[1]]['a']=(None,1)
    index[keys[1]]['c']=(None,1)
    index[keys[1]]['main']=(None,1)
    plane=lambda key,t:images[key[-1]][t]
    rev=[measure(*order,rel,{},dict(events=write,rgba=write),Counter())for order in (keys,keys[::-1])]
    passed(all(r['class_shift_diffs']==2 for r in rev)and all(rev[0][t]==rev[1][t]for t in zones),'swap-full-flow')
   for key in keys:index.pop(key)""")
(here/'inspect_normals.py').write_text(t)

