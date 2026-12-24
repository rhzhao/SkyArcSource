from filter import *
a=reads(orig,['_e1315','_e1254'])
a=x.patch._guard(c,a,'_e1612','flats != 0.0 && (1.0 - metal::smoothstep(0.6, 2.2, footprint_1)) != 0.0')
block=c._part(a,"    float _e1692 = n_27.y;","\n    metal::float3 _e1699")
a=a.replace(block+"\n","").replace('    metal::float2 _e1605 =',block+'\n    metal::float2 _e1605 =')
a=x.patch._guard(c,a,"_e1619","flats != 0.0 || lotMask != 0.0")
a=x.patch._guard(c,a,"_e1624","(flats != 0.0 && (1.0 - metal::smoothstep(0.18, 0.8, footprint_1)) != 0.0) || lotMask != 0.0")
fold=c._func(on,"crags").replace("(f4FineWeight != 0.0) ? ","").replace(" : 0.0;", ";")
if __name__=='__main__':
 test('safe',a,fold)
 b=c._part(a,"    float _e1289 = noise(","\n    float local_7")
 block="    float canopy = 0.0;\n    if (grove != 0.0) {\n"+x.indent(b.replace('float canopy =','canopy ='),'    ')+'\n    }'
 test('canopy',a.replace(b,block),fold)
 test('leaf',reads(a,['_e1289']),fold)
 test('crowns',reads(a,['_e1293']),fold)
 test('crown_guard',x.patch._guard(c,a,'_e1293','grove != 0.0','0.5'),fold)
 d=fold
 for i in ('_e82','_e110'):
  test(i,a,x.patch._guard(c,d,i,'f4FineWeight != 0.0'))
