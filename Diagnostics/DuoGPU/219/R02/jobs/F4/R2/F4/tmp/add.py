from filter import *
a=reads(orig,['_e1315'])
r2=c._func(on,'f4Slopes')
def suffix(s, ident):
 start="    float "+ident+" = "
 return s[:s.index(start)]+r2[r2.index(start):]
test("field",suffix(a,"flats"))
test("no-plant",suffix(a,"_e1589"))
test("tree",reads(a,['_e1254']))
test("canopy",reads(a,['_e1289','_e1293']))
test("lod",x.patch._guard(c,a,'_e1612','flats != 0.0 && (1.0 - metal::smoothstep(0.6, 2.2, footprint_1)) != 0.0'))
test("rock-fold",crags=c._func(on,"crags").replace("(f4FineWeight != 0.0) ? ","").replace(" : 0.0;", ";"))
