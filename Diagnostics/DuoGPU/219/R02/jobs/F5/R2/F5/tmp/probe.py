import verify as v, os, pathlib,sys
b=v.patch.frozen(os.environ['A'])
v.patch.LIBS=['hardware']
a,s=v.variants(b,v.patch.transform)
c=v.compile_cpu
v.compile_cpu=lambda unit,name,fast: c(unit,name,fast) if fast else None
for mode in sys.argv[1:]:
 t=s['hardware']
 for key in mode.split(','):
  if key in ('lake','river'):
   n='f5_'+key
   t=t.replace(v.fn(t,n),v.fn(a['hardware'],n))
  if key in ('falls','prefix','time','clock','drift'):
   body=v.fn(t,'f5_lake')
   old=v.fn(a['hardware'],'f5_lake')
   pre=body[:body.index('    if (paint.w > 0.5)')]
   post=body[len(pre):]
   orig=old[old.index('        if (paint.w > 0.5)'):]
   import re
   if key=='falls':
    post=orig.replace('_e266','flow').replace('shade_lake','shade').replace('p_72','p')
   if key=='prefix':
    pre=old[:old.index('        if (paint.w > 0.5)')]+ 'float flow=_e266; float shade=shade_lake; metal::float3 p=p_72; float t=g.eye.w;'
   if key=='time':
    post=re.sub(r'\bt\b','g.eye.w',post)
   if key=='clock':
    pre=re.sub(r'\bt\b','g.eye.w',pre.replace('float t = g.eye.w;',''))
    post=re.sub(r'\bt\b','g.eye.w',post)
   if key=='drift':
    post=post.replace('float crossflow =','float crossflow =')
   t=t.replace(body,pre+post)
  if key=='swap':
   body=v.fn(t,'f5_lake')
   i=body.index('    float reflectionGain')
   j=body.index('    metal::float3 reflected')
   k=body.index('    metal::float3 lake')
   t=t.replace(body, body[:i]+body[j:k]+body[i:j]+body[k:])
  if key=='order':
   body=v.fn(t,'f5_river')
   i=body.index('    float tintGain')
   j=body.index('    metal::float3 reflected')
   k=body.index('    bool litWater')
   t=t.replace(body, body[:i]+body[j:k]+body[i:j]+body[k:])
 try:v.cpu_material(b,a,{'hardware':t})
 except AssertionError:pass
